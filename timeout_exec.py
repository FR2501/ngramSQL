from __future__ import annotations
import multiprocessing as mp
import time
from dataclasses import dataclass
from typing import Optional, Tuple

import pandas as pd

import db

@dataclass
class QueryTiming:
    query_ms: float # worker time
    total_ms: float # total wall clock time

    def describe(self) -> str:
        return f"Query executed in {_format_ms(self.query_ms)} ({_format_ms(self.total_ms)} total incl. subprocess startup)"


def run_with_timeout(
        sql: str,
        row_cap: int = db.DEFAULT_ROW_CAP,
        timeout_seconds = db.DEFAULT_TIMEOUT_SECONDS
) -> Tuple[Optional[pd.DataFrame], bool, Optional[str], Optional[QueryTiming]]:
    wall_start = time.perf_counter()

    ctx = mp.get_context("fork")
    result_queue: mp.Queue = ctx.Queue()

    proc = ctx.Process(target=_worker, args=(db.DB_PATH, sql, row_cap, result_queue))
    proc.start()
    proc.join(timeout_seconds)

    if proc.is_alive():
        proc.terminate()

        proc.join(2)
        if proc.is_alive():
            proc.kill()
            proc.join()

        return None, False, f"Query exceeded the {timeout_seconds}s timeout and was terminated.", None

    if result_queue.empty():
        return None, False, f"Query process exited unexpectedly (exit code {proc.exitcode}).", None

    status, payload, query_ms = result_queue.get()
    if status == "error":
        return None, False, payload, None

    result_df = payload
    truncated = len(result_df) > row_cap
    if truncated:
        result_df = result_df.iloc[:row_cap]

    timing = QueryTiming(query_ms=query_ms, total_ms=(time.perf_counter() - wall_start) * 1000)
    return result_df, truncated, None, timing
    

def _format_ms(ms: float) -> str:
    return f"{ms:.1f} ms" if ms < 1000 else f"{ms / 1000:.2f} s"


def _worker(db_path: str, sql: str, row_cap: int, result_queue: mp.Queue) -> None:
    import duckdb # for child process

    try:
        con = duckdb.connect(db_path, read_only=True)

        con.execute(f"SET memory_limit = '{db.MEMORY_LIMIT}'")
        con.execute(f"SET threads = {db.THREADS}")

        inner = sql.strip().rstrip(";")
        wrapped = f"SELECT * FROM ({inner}) AS _user_query LIMIT {row_cap + 1}"

        start = time.perf_counter()
        result_df = con.execute(wrapped).fetchdf()
        query_ms = (time.perf_counter() - start) * 1000

        con.close()

        result_queue.put(("ok", result_df, query_ms))

    except Exception as e:
        result_queue.put(("error", str(e), None))