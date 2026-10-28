"""Reference data snapshots for the API, refreshed when the reference build changes.

Loading a snapshot (rules, price lists, surcharges, costs, history of one price date)
takes a few hundred milliseconds, so the API keeps them in memory (decision 99):
  key      (price date, today, reference build id)
  build id ref.build_info.build_id, written by the pipeline after a successful dbt build
           (and by the business rule loader); read at most every build_check_seconds
  change   a new build id empties the cache: the next request loads fresh data
  size     at most max_entries snapshots; the least recently used goes first
Thread-safe: sync endpoints run in a thread pool, several at the same time.
"""

from __future__ import annotations

import threading
import time
from collections import OrderedDict
from datetime import date

import psycopg

from pricing_engine.engine import SnapshotCache, load_snapshot
from pricing_engine.reference import ReferenceSnapshot


class BuildAwareSnapshotCache(SnapshotCache):
    def __init__(self, max_entries: int = 32, build_check_seconds: float = 5) -> None:
        super().__init__()
        self.max_entries = max_entries
        self.build_check_seconds = build_check_seconds
        self.build_id: str | None = None
        self._checked_at = 0.0
        self._lru: OrderedDict[tuple[date, date, str | None], ReferenceSnapshot] = OrderedDict()
        self._lock = threading.RLock()
        self.loads = 0
        self.hits = 0

    def current_build(self, conn: psycopg.Connection, force: bool = False) -> str | None:
        """The build id, re-read from the database at most every build_check_seconds."""
        now = time.monotonic()
        with self._lock:
            if not force and now - self._checked_at < self.build_check_seconds:
                return self.build_id
        row = conn.execute("SELECT build_id FROM ref.build_info").fetchone()
        build = row[0] if row else None
        with self._lock:
            self._checked_at = now
            if build != self.build_id:
                self._lru.clear()
                self.build_id = build
        return build

    def get(self, conn: psycopg.Connection, price_date: date, today: date) -> ReferenceSnapshot:
        build = self.current_build(conn)
        key = (price_date, today, build)
        with self._lock:
            snap = self._lru.get(key)
            if snap is not None:
                self._lru.move_to_end(key)
                self.hits += 1
                return snap
        snap = load_snapshot(conn, price_date, today)
        with self._lock:
            self.loads += 1
            self._lru[key] = snap
            self._lru.move_to_end(key)
            while len(self._lru) > self.max_entries:
                self._lru.popitem(last=False)
        return snap

    def clear(self) -> None:
        with self._lock:
            self._lru.clear()
            self._checked_at = 0.0

    def stats(self) -> dict:
        with self._lock:
            return {
                "build_id": self.build_id,
                "entries": len(self._lru),
                "max_entries": self.max_entries,
                "loads": self.loads,
                "hits": self.hits,
            }
