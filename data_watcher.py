from __future__ import annotations
import logging
import threading
from pathlib import Path
from typing import Dict, List, Optional, Tuple
 
import db
from sync import GateTimeout, GatedDatabase

POLL_SECONDS = 5.0
Snapshot = Dict[str, Tuple[int, int]]

class Watchdog:

    def __init__(self, database: GatedDatabase, data_dir: Path = db.DATA_DIR, poll_seconds: float = POLL_SECONDS) -> None:
        self.__database = database
        self.__data_dir = data_dir
        self.__poll_seconds = poll_seconds

        self.__previous_snapshot: Optional[Snapshot] = None
        self.__failed_snapshot: Optional[Snapshot] = None
        self.__stop = threading.Event()
        self.__thread = threading.Thread(target=self._run, name="data-watchdog", daemon=True)

    def start(self) -> None:
        self.__thread.start()

    def stop(self) -> None:
        self.__stop.set()

    def _run(self) -> None:
        while not self.__stop.wait(self.__poll_seconds):
            try:
                self.poll_once()
            except Exception:
                raise

    def poll_once(self) -> Optional[List[str]]:
        snapshot = self._take_snapshot()
        stable = (snapshot == self.__previous_snapshot)
        self.__previous_snapshot = snapshot

        if not stable:
            return None

        if snapshot == self.__failed_snapshot:
            return None

        try:
            with self.__database.reading(wait_seconds=1.0) as read:
                changes = db.pending_changes(read.cursor(), self.__data_dir)
        except GateTimeout:
            return None
        if changes.has_no_changes():
            return None

        try:
            sync_log = self.__database.reload()
        except GateTimeout:
            return None
        except Exception:
            self.__failed_snapshot = snapshot
            return None

        self.__failed_snapshot = None

        return sync_log

    def _take_snapshot(self) -> Snapshot:
        snapshot: Snapshot = {}

        for pattern in ("*.parquet", "*.up.sql", "*.down.sql"):
            for path in self.__data_dir.glob(pattern):
                try:
                    stat = path.stat()
                except FileNotFoundError:
                    continue

                snapshot[path.name] = (stat.st_mtime_ns, stat.st_size)

        return snapshot

        