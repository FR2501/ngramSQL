from __future__ import annotations
import streamlit as st
from typing import List, Optional

import db
import timeout_exec
from sync import GateTimeout, GatedDatabase
from data_watcher import Watchdog

UPDATING_MESSAGE = "The data is being updated. Please try again in a moment."

@st.cache_resource
def get_database() -> GatedDatabase:
    database = GatedDatabase()
    database.start()

    Watchdog(database).start()

    return database


def get_selected_corpus() -> Optional[str]:
    return st.session_state.get("corpus")


def run_query(sql: str, row_cap: int = db.DEFAULT_ROW_CAP):
    try:
        with get_database().reading():
            return timeout_exec.run_with_timeout(sql, row_cap=row_cap)
    except GateTimeout:
        return None, False, UPDATING_MESSAGE, None
