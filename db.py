from __future__ import annotations
from dataclasses import dataclass
from typing import Dict, List

import duckdb
from pathlib import Path
from datetime import datetime, timezone

DB_PATH = "gbnc.duckdb"
DATA_DIR = Path("data")

TNC_SCHEMA = {"tokens": "VARCHAR[]", "frequency": "MAP(INTEGER, BIGINT)"}

DEFAULT_TIMEOUT_SECONDS = 30
MEMORY_LIMIT = "4GiB"
THREADS = 2
DEFAULT_ROW_CAP = 1000


def get_connection(db_path: str = DB_PATH) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(db_path)
    _ensure_manifest_table(con)

    return con


def quote_identifier(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def totals_table_name(corpus: str) -> str:
    # Naming convention: the totals for corpus "gbnc_english" live in "total_counts_gbnc_english".
    return f"total_counts_{corpus}"


def detect_corpora(con: duckdb.DuckDBPyConnection) -> List[str]:
    rows = con.execute("""
        SELECT t.table_name,
               list(c.column_name ORDER BY c.column_index),
               list(c.data_type   ORDER BY c.column_index)
        FROM duckdb_tables() t
        JOIN duckdb_columns() c USING (database_name, schema_name, table_name)
        WHERE t.schema_name = 'main' AND NOT t.internal
        GROUP BY t.table_name
        ORDER BY t.table_name
    """).fetchall()

    corpora = []
    for table_name, column_names, column_types in rows:
        schema = {name.lower(): dtype for name, dtype in zip(column_names, column_types)}

        if schema == TNC_SCHEMA:
            corpora.append(table_name)

    return corpora


def _ensure_manifest_table(con: duckdb.DuckDBPyConnection) -> None:
    con.execute("""
        CREATE TABLE IF NOT EXISTS _ingest_manifest (
            file_name   VARCHAR PRIMARY KEY,
            table_name  VARCHAR,
            file_mtime  TIMESTAMP,
            imported_at TIMESTAMP
        )
    """)


def _file_mtime(path: Path) -> datetime:
    return datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc).replace(tzinfo=None)


def _drop_corpus_views(con: duckdb.DuckDBPyConnection, corpus: str) -> None:
    con.execute(f"DROP VIEW IF EXISTS {quote_identifier(corpus + '_abs')}")
    con.execute(f"DROP VIEW IF EXISTS {quote_identifier(corpus + '_rel')}")


def _rebuild_corpus_views(con: duckdb.DuckDBPyConnection, log: List[str]) -> None:
    for corpus in detect_corpora(con):
        abs_view = quote_identifier(f"{corpus}_abs")
        rel_view = quote_identifier(f"{corpus}_rel")
        corpus_table = quote_identifier(corpus)
        _drop_corpus_views(con, corpus)

        con.execute(f"""
            CREATE VIEW {abs_view} AS
            SELECT Tokens AS tokens, UNNEST(map_keys(Frequency)) AS year, UNNEST(map_values(Frequency)) AS value
            FROM {corpus_table} GROUP BY Frequency, Tokens
        """)
        log.append(f"created view {corpus}_abs")

        #TODO: Fallback to sums
        totals_name = totals_table_name(corpus)
        totals_columns = [row[0] for row in con.execute(
            "SELECT column_name FROM duckdb_columns() WHERE schema_name = 'main' AND table_name = ?",
            [totals_name],
        ).fetchall()]
        if len(totals_columns) != 1:
            log.append(f"WARNING: no usable totals table {totals_name!r} (need exactly one column); "
                       f"skipped view {corpus}_rel")
            continue
        else:
            totals_table = quote_identifier(totals_name)
            totals_column = quote_identifier(totals_columns[0])
            con.execute(f"""
                CREATE VIEW {rel_view} AS
                SELECT Tokens AS tokens, ngrams.year, (ngrams.value / total.value) AS value
                FROM (SELECT Tokens AS tokens, UNNEST(map_keys(Frequency)) AS year, UNNEST(map_values(Frequency)) AS value
                    FROM {corpus_table} GROUP BY Frequency, Tokens) AS ngrams
                INNER JOIN (SELECT UNNEST(map_keys({totals_column})) AS year, UNNEST(map_values({totals_column})) AS value
                            FROM {totals_table}) AS total
                ON ngrams.year = total.year
                ORDER BY ngrams.year
            """)
            log.append(f"created view {corpus}_rel")

def sync(con: duckdb.DuckDBPyConnection, data_dir: Path = DATA_DIR) -> List[str]:
    log: List[str] = []
    parquet_files = sorted(data_dir.glob("*.parquet"))
    parquet_names = {p.name for p in parquet_files}

    manifest_rows = con.execute(
        "SELECT file_name, table_name, file_mtime FROM _ingest_manifest"
    ).fetchall()
    manifest_by_name = {row[0]: (row[1], row[2]) for row in manifest_rows}

    for parquet_file in parquet_files:
        file_name = parquet_file.name
        table_name = parquet_file.stem
        mtime = _file_mtime(parquet_file)

        already_known = file_name in manifest_by_name
        if already_known:
            _, old_mtime = manifest_by_name[file_name]

            if old_mtime is not None and mtime <= old_mtime:
                # File is unchanged since last import.
                continue

        up_sql_path = parquet_file.with_suffix(".up.sql")
        down_sql_path = parquet_file.with_suffix(".down.sql")

        if already_known and down_sql_path.exists():
            con.execute(down_sql_path.read_text())
            log.append(f"ran {down_sql_path.name} (pre-reingest teardown)")

        con.execute(f"CREATE OR REPLACE TABLE {table_name} AS SELECT * FROM read_parquet('{parquet_file}')")
        log.append(f"{'re' if already_known else ''}ingested {file_name} -> table {table_name!r}")

        if up_sql_path.exists():
            con.execute(up_sql_path.read_text())
            log.append(f"ran {up_sql_path.name}")

        con.execute(
            """
            INSERT OR REPLACE INTO _ingest_manifest (file_name, table_name, file_mtime, imported_at)
            VALUES (?, ?, ?, ?)
            """,
            [file_name, table_name, mtime, datetime.now(timezone.utc).replace(tzinfo=None)],
        )

    for file_name, (table_name, _) in manifest_by_name.items():
        if file_name in parquet_names:
            continue
        
        down_sql_path = data_dir / file_name.replace(".parquet", ".down.sql")

        if down_sql_path.exists():
            con.execute(down_sql_path.read_text())
            log.append(f"ran {down_sql_path.name} (teardown)")

        _drop_corpus_views(con, table_name)
        con.execute(f"DROP TABLE IF EXISTS {table_name}")
        con.execute("DELETE FROM _ingest_manifest WHERE file_name = ?", [file_name])
        log.append(f"dropped table {table_name!r} (source file removed: {file_name})")

    # Recreate views if anything changed
    if log:
        _rebuild_corpus_views(con, log)

    return log


@dataclass
class ChangeSet:
    new: List[str]
    changed: List[str]
    removed: List[str]

    def has_no_changes(self) -> bool:
        return not self.new and not self.changed and not self.removed


def pending_changes(con: duckdb.DuckDBPyConnection, data_dir: Path = DATA_DIR) -> ChangeSet:
    manifest = dict(con.execute("SELECT file_name, file_mtime FROM _ingest_manifest").fetchall())

    new: List[str] = []
    changed: List[str] = []
    present = set()

    for parquet_file in sorted(data_dir.glob("*.parquet")):
        present.add(parquet_file.name)

        if parquet_file.name not in manifest:
            new.append(parquet_file.name)
        else:
            old_mtime = manifest[parquet_file.name]

            if old_mtime is None or _file_mtime(parquet_file) > old_mtime:
                changed.append(parquet_file.name)

    removed = sorted(name for name in manifest if name not in present)
    return ChangeSet(new, changed, removed)