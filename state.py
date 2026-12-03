from __future__ import annotations
import duckdb
import streamlit as st
from typing import List, Optional

import db

@st.cache_resource
def get_db_connection() -> duckdb.DuckDBPyConnection:
    rw_con = db.get_connection()
    db.sync(rw_con)
    rw_con.close()

    con = duckdb.connect(db.DB_PATH, read_only=True)
    con.execute(f"SET memory_limit = '{db.MEMORY_LIMIT}'")
    con.execute(f"SET threads = {db.THREADS}")
    return con


def get_cursor() -> duckdb.DuckDBPyConnection:
    return get_db_connection().cursor()


@st.cache_resource
def get_corpora() -> List[str]:
    return db.detect_corpora(get_cursor())


def get_selected_corpus() -> Optional[str]:
    return st.session_state.get("corpus")
