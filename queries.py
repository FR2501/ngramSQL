from __future__ import annotations
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import duckdb

import db


@dataclass
class NgramSeries:
    ngram_text: str
    years: List[int]
    freq: List[int]
    rel_freq: List[float]

    def clip(self, year_start: int, year_end: int) -> NgramSeries:
        years: List[int] = []
        freq: List[int] = []
        rel_freq: List[float] = []

        for y, f, r in zip(self.years, self.freq, self.rel_freq):
            if year_start <= y <= year_end:
                years.append(y)
                freq.append(f)
                rel_freq.append(r)

        return NgramSeries(self.ngram_text, years, freq, rel_freq)


def get_total_counts(con: duckdb.DuckDBPyConnection, corpus: str) -> Dict[int, int]:
    totals_table = db.quote_identifier(db.totals_table_name(corpus))

    try:
        row = con.execute(f"SELECT * FROM {totals_table} LIMIT 1").fetchone()
    except duckdb.CatalogException:
        return {}
    if row is None:
        return {}
    
    return row[0]


def get_series_year_bounds(series_list: List[NgramSeries]) -> Tuple[int, int]:
    all_years = [y for s in series_list for y in s.years]
    return min(all_years), max(all_years)


def get_ngram_series(
    con: duckdb.DuckDBPyConnection,
    corpus: str,
    ngram_texts: List[str],
) -> Tuple[List[NgramSeries], List[str]]:
    query_tokens = [_split_ngram(t) for t in ngram_texts]

    corpus_table = db.quote_identifier(corpus)
    rows = con.execute(
        f"""
        WITH input_ngrams AS (
            SELECT unnest($ngram_texts) AS ngram_text,
                   unnest($query_tokens) AS query_tokens
        )
        SELECT i.ngram_text, g.frequency
        FROM input_ngrams i
        LEFT JOIN {corpus_table} g ON g.tokens = i.query_tokens
        """,
        {"ngram_texts": ngram_texts, "query_tokens": query_tokens},
    ).fetchall()

    totals = get_total_counts(con, corpus)

    series: List[NgramSeries] = []
    not_found: List[str] = []

    for ngram_text, frequency in rows:
        if frequency is None:
            not_found.append(ngram_text)
            continue

        years: List[int] = []
        freq: List[int] = []
        rel_freq: List[float] = []

        for year in sorted(frequency):
            count = frequency[year]
            total = totals.get(year)
            years.append(year)
            freq.append(count)
            rel_freq.append(count / total)

        series.append(NgramSeries(ngram_text, years, freq, rel_freq))

    return series, not_found


def _split_ngram(text: str) -> List[str]:
    return text.split()