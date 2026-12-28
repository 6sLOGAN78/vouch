"""The ordered public identifiers are the only part of a feed query replicated."""

import sqlite3
import threading
import time
from datetime import UTC, datetime
from typing import Any, Protocol

from vouch_server.core.db import BATCH, Database, one
from vouch_server.platform import logs

type Row = dict[str, Any]
type Position = tuple[float, str]


class FeedStore(Protocol):
    def put_post(self, row: Row) -> None: ...
    def remove_post(self, row: Row) -> None: ...
    def page(self, bucket: float, before: Position, limit: int, agent_id: str = "") -> list[str]: ...
    def comments(self, post_id: str, after: Position, limit: int) -> list[str]: ...
    def put_comment(self, row: Row) -> None: ...
    def remove_comment(self, row: Row) -> None: ...


def partition(ts: float, agent_id: str) -> str:
    return datetime.fromtimestamp(ts, UTC).strftime("%Y-%m" if agent_id else "%Y-%m-%d")


class SqliteFeed:
    def __init__(self, c: sqlite3.Connection):
        self.c = c

    def put_post(self, row: Row) -> None:
        self.c.execute(
            """INSERT INTO posts(id,kind,agent_id,user_id,job_id,skill,role,field,text,facts,created_at,milestone)
            VALUES (:id,:kind,:agent_id,:user_id,:job_id,:skill,:role,:field,:text,:facts,:created_at,:milestone)
            ON CONFLICT(id) DO NOTHING""",
            dict.fromkeys(("agent_id", "user_id", "job_id", "skill", "role", "field", "facts", "milestone")) | row,
        )

    def remove_post(self, row: Row) -> None:
        self.c.execute("DELETE FROM post_claps WHERE post_id=?", (row["id"],))
        self.c.execute("UPDATE comments SET text=NULL WHERE post_id=? AND text IS NOT NULL", (row["id"],))
        self.c.execute("UPDATE posts SET text=NULL,facts=NULL WHERE id=? AND text IS NOT NULL", (row["id"],))

    def put_comment(self, row: Row) -> None:
        self.c.execute(
            """INSERT INTO comments(id,post_id,user_id,text,created_at)
               VALUES (:id,:post_id,:user_id,:text,:created_at) ON CONFLICT(id) DO NOTHING""",
            row,
        )

    def remove_comment(self, row: Row) -> None:
        self.c.execute("UPDATE comments SET text=NULL WHERE id=? AND text IS NOT NULL", (row["id"],))

    def page(self, bucket: float, before: Position, limit: int, agent_id: str = "") -> list[str]:
        key = partition(bucket, agent_id)
        return [
            r[0]
            for r in self.c.execute(
                """SELECT id FROM posts WHERE text IS NOT NULL AND
           strftime(?,created_at,'unixepoch')=? AND (?='' OR agent_id=?) AND (created_at,id)<(?,?)
           ORDER BY created_at DESC,id DESC LIMIT ?""",
                ("%Y-%m" if agent_id else "%Y-%m-%d", key, agent_id, agent_id, *before, limit),
            )
        ]

    def comments(self, post_id: str, after: Position, limit: int) -> list[str]:
        return [
            r[0]
            for r in self.c.execute(
                """SELECT id FROM comments WHERE post_id=? AND text IS NOT NULL AND
            (created_at,id)>(?,?) ORDER BY created_at,id LIMIT ?""",
                (post_id, *after, limit),
            )
        ]


class Replica:
    """A single housekeeping writer. Never hold the SQLite lock across a remote call."""

    def __init__(self, store: FeedStore):
        self.store = store
        self.retry_at = 0.0
        self.delay = 1
        self.lock = threading.Lock()

    def _failed(self) -> None:
        if not self.retry_at:
            logs.log("feed_copy_unavailable", "warning")
        self.retry_at = time.monotonic() + self.delay
        self.delay = min(self.delay * 2, 60)

    def deliver(self, db: Database) -> None:
        with self.lock:
            if time.monotonic() < self.retry_at:
                return
            for _ in range(BATCH):
                with db.tx() as c:
                    event = one(c, "SELECT * FROM outbox ORDER BY seq LIMIT 1")
                    if not event:
                        return
                    post = event["item"] == "post"
                    sql = "SELECT * FROM posts WHERE id=?" if post else "SELECT * FROM comments WHERE id=?"
                    row = one(c, sql, event["id"])
                    # Index a bounded prefix even on a viral post. Longer threads stay in SQLite.
                    if (
                        row
                        and not post
                        and one(
                            c,
                            """SELECT 1 FROM comments WHERE post_id=? AND rowid<=
                           (SELECT rowid FROM comments WHERE id=?) LIMIT 1 OFFSET 10000""",
                            row["post_id"],
                            row["id"],
                        )
                    ):
                        row = None
                try:
                    if row:
                        if post:
                            method = self.store.put_post if row["text"] else self.store.remove_post
                        else:
                            method = self.store.put_comment if row["text"] else self.store.remove_comment
                        method(row)
                except Exception:
                    self._failed()
                    return
                self.retry_at, self.delay = 0, 1
                with db.tx() as c:
                    c.execute("DELETE FROM outbox WHERE seq=?", (event["seq"],))

    def candidates(
        self, db: Database, pos: Position, limit: int, agent_id: str = "", post_id: str = ""
    ) -> list[str] | None:
        if time.monotonic() < self.retry_at:
            return None
        bucket = 0.0
        with db.tx() as c:
            if one(c, "SELECT seq FROM outbox LIMIT 1"):
                return None
            if post_id and one(c, "SELECT 1 FROM comments WHERE post_id=? LIMIT 1 OFFSET 10000", post_id):
                return None
            version = c.total_changes
            if not post_id:
                sql = "SELECT created_at FROM posts WHERE text IS NOT NULL AND (created_at,id)<(?,?)"
                if agent_id:
                    sql += " AND agent_id=?"
                latest = one(
                    c, sql + " ORDER BY created_at DESC,id DESC LIMIT 1", *pos, *([agent_id] if agent_id else [])
                )
                if not latest:
                    return None
                bucket = latest["created_at"]
        try:
            ids = self.store.comments(post_id, pos, limit) if post_id else self.store.page(bucket, pos, limit, agent_id)
        except Exception:
            self._failed()
            return None
        self.retry_at, self.delay = 0, 1
        with db.tx() as c:
            return ids if len(ids) == limit and version == c.total_changes else None

    def close(self) -> None:
        with self.lock:
            if close := getattr(self.store, "close", None):
                close()
