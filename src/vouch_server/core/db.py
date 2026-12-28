"""SQLite, one connection, one lock. Every change happens inside `with db.tx() as c`."""

from __future__ import annotations

import json
import os
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path
from typing import Any

from vouch_server.core.migrations import migrate
from vouch_server.core.settings import SESSION_IDLE_SECONDS, BadSetup

BATCH = 100


class Database:
    def __init__(self, path: str) -> None:
        self._lock = threading.RLock()
        self._depth = 0
        self._c = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._c.row_factory = sqlite3.Row
        self._closed = False
        try:
            for pragma in ("busy_timeout=15000", "journal_mode=WAL", "synchronous=NORMAL"):
                self._c.execute(f"PRAGMA {pragma}")
            migrate(self._c)
        except BaseException:
            self._c.close()
            raise

    @contextmanager
    def tx(self) -> Iterator[sqlite3.Connection]:
        """All or nothing. A nested call joins the outer transaction."""
        with self._lock:
            outermost = self._depth == 0
            if outermost:
                self._c.execute("BEGIN IMMEDIATE")
            self._depth += 1
            try:
                yield self._c
                if outermost:
                    self._c.commit()
            except BaseException:
                if outermost:
                    self._c.rollback()
                raise
            finally:
                self._depth -= 1

    def close(self) -> None:
        with self._lock:
            if not self._closed:
                try:
                    self._c.execute("PRAGMA optimize")
                finally:
                    self._c.close()
                    self._closed = True


def prune(c: sqlite3.Connection, now: float) -> None:
    """Bound each pass so clearing a backlog does not block new work."""
    cutoff = now - 30 * 86400
    c.execute(
        "DELETE FROM google_flows WHERE rowid IN (SELECT rowid FROM google_flows WHERE expires_at<=? LIMIT ?)",
        (now, BATCH),
    )
    c.execute(
        """DELETE FROM sessions WHERE rowid IN (
            SELECT rowid FROM sessions WHERE expires_at<=? OR last_seen<=? LIMIT ?)""",
        (now, now - SESSION_IDLE_SECONDS, BATCH),
    )
    c.execute(
        """DELETE FROM approvals WHERE rowid IN (
            SELECT rowid FROM approvals WHERE expires_at<? AND status NOT IN ('used','denied')
            AND result IS NULL AND used_at IS NULL LIMIT ?)""",
        (cutoff, BATCH),
    )
    c.execute(
        "DELETE FROM notifications WHERE rowid IN (SELECT rowid FROM notifications WHERE read_at<? LIMIT ?)",
        (cutoff, BATCH),
    )


def backup(source: Path, destination: Path) -> None:
    """Include committed WAL pages without migrating or creating the source database."""
    with closing(sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)) as original:
        os.close(os.open(destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
        try:
            with closing(sqlite3.connect(destination)) as copy:
                original.backup(copy, pages=256)
                if copy.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                    raise BadSetup("The backup failed its integrity check.")
        except BaseException:
            destination.unlink(missing_ok=True)
            raise


def dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def one(c: sqlite3.Connection, sql: str, *args: Any) -> dict[str, Any] | None:
    row = c.execute(sql, args).fetchone()
    return dict(row) if row else None


def rows(c: sqlite3.Connection, sql: str, *args: Any) -> list[dict[str, Any]]:
    return [dict(r) for r in c.execute(sql, args).fetchall()]


def insert(c: sqlite3.Connection, table: str, **values: Any) -> None:
    """Column names come from our own code, never from a request. Values are always parameters."""
    names = ",".join(values)
    marks = ",".join("?" * len(values))
    c.execute(f"INSERT INTO {table} ({names}) VALUES ({marks})", tuple(values.values()))  # noqa: S608
