from __future__ import annotations
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Generator, List, Optional

import duckdb
import streamlit as st

import db


class GateTimeout(Exception):
    pass


class ReadersWriterGate:

    def __init__(self) -> None:
        self.__cond = threading.Condition()
        self.__readers = 0
        self.__writer_active = False
        self.__writers_waiting = 0

    @contextmanager
    def reading(self, timeout: Optional[float] = None) -> Generator[None]:
        self._acquire_read(timeout)
        try:
            yield
        finally:
            self._release_read()
 
    @contextmanager
    def writing(self, timeout: Optional[float] = None) -> Generator[None]:
        self._acquire_write(timeout)
        try:
            yield
        finally:
            self._release_write()


    def _acquire_read(self, timeout: Optional[float]) -> None:
        deadline = None if timeout is None else time.monotonic() + timeout

        with self.__cond:
            while self.__writer_active or self.__writers_waiting > 0:
                if not self._wait(deadline):
                    raise GateTimeout("timed out waiting to read (data update in progress)")
            self.__readers += 1

    def _release_read(self) -> None:
        with self.__cond:
            self.__readers -= 1
            if self.__readers == 0:
                self.__cond.notify_all()

    def _acquire_write(self, timeout: Optional[float]) -> None:
        deadline = None if timeout is None else time.monotonic() + timeout

        with self.__cond:
            self.__writers_waiting += 1
            try:
                while self.__writer_active or self.__readers > 0:
                    if not self._wait(deadline):
                        raise GateTimeout("timed out waiting for running queries to finish")
                self.__writer_active = True
            finally:
                self.__writers_waiting -= 1
                # release readers that were held when giving up
                self.__cond.notify_all()

    def _release_write(self) -> None:
        with self.__cond:
            self.__writer_active = False
            self.__cond.notify_all()

    def _wait(self, deadline: Optional[float]) -> bool:
        if deadline is None:
            self.__cond.wait()
            return True
        
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return False
        
        self.__cond.wait(remaining)
        return True


READ_WAIT_SECONDS = 10.0
WRITE_WAIT_SECONDS = 60.0

class ReadHandle:

    def __init__(self, con: duckdb.DuckDBPyConnection) -> None:
        self.__con = con
        self.__cursors: List[duckdb.DuckDBPyConnection] = []

    def cursor(self) -> duckdb.DuckDBPyConnection:
        cursor = self.__con.cursor()
        self.__cursors.append(cursor)
        return cursor

    def close_cursors(self) -> None:
        for cursor in self.__cursors:
            try:
                cursor.close()
            except Exception:
                st.error("failed to close cursor")

        self.__cursors.clear()


class GatedDatabase:

    def __init__(self, db_path: str = db.DB_PATH, data_dir: Path = db.DATA_DIR) -> None:
        self.__db_path = db_path
        self.__data_dir = data_dir
        self.__gate = ReadersWriterGate()
        self.__con: Optional[duckdb.DuckDBPyConnection] = None
        self.__corpora: List[str] = []

    def start(self) -> List[str]:
        return self._ingest_and_reopen()

    def reload(self, write_wait_seconds: float = WRITE_WAIT_SECONDS) -> List[str]:
        with self.__gate.writing(timeout=write_wait_seconds):
            if self.__con is not None:
                self.__con.close()
                self.__con = None

            return self._ingest_and_reopen()

    def _ingest_and_reopen(self) -> List[str]:
        sync_log: List[str] = []

        try:
            rw_con = db.get_connection(self.__db_path)

            try:
                rw_con.execute("BEGIN TRANSACTION")

                try:
                    sync_log = db.sync(rw_con, self.__data_dir)
                    rw_con.execute("COMMIT")
                except Exception:
                    rw_con.execute("ROLLBACK")
                    raise
            finally:
                rw_con.close()
        finally:
            self.__con = self._open_read_only()
            self.__corpora = db.detect_corpora(self.__con)

        return sync_log

    def _open_read_only(self) -> duckdb.DuckDBPyConnection:
        con = duckdb.connect(self.__db_path, read_only=True)

        con.execute(f"SET memory_limit = '{db.MEMORY_LIMIT}'")
        con.execute(f"SET threads = {db.THREADS}")

        return con

    @contextmanager
    def reading(self, wait_seconds: float = READ_WAIT_SECONDS) -> Generator[ReadHandle]:
        with self.__gate.reading(timeout=wait_seconds):
            if self.__con is not None:
                handle = ReadHandle(self.__con)

                try:
                    yield handle
                finally:
                    handle.close_cursors()

    @property
    def corpora(self) -> List[str]:
        return self.__corpora