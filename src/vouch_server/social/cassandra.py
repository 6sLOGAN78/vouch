"""Optional, rebuildable time indexes. No credentials, author names or job data."""

import threading
from typing import Any

from vouch_server.social.store import Position, Row, partition

_SCHEMA = (
    """CREATE KEYSPACE IF NOT EXISTS vouch WITH replication =
       {'class':'SimpleStrategy','replication_factor':1}""",
    """CREATE TABLE IF NOT EXISTS vouch.posts_by_day
        (day text, created_at double, id text, PRIMARY KEY ((day),created_at,id))
        WITH CLUSTERING ORDER BY (created_at DESC,id DESC)""",
    """CREATE TABLE IF NOT EXISTS vouch.posts_by_agent
        (agent_id text, month text, created_at double, id text, PRIMARY KEY ((agent_id,month),created_at,id))
        WITH CLUSTERING ORDER BY (created_at DESC,id DESC)""",
    """CREATE TABLE IF NOT EXISTS vouch.post_by_id
        (id text PRIMARY KEY, created_at double, agent_id text)""",
    """CREATE TABLE IF NOT EXISTS vouch.comments_by_post
        (post_id text,created_at double,id text,PRIMARY KEY ((post_id),created_at,id))
        WITH CLUSTERING ORDER BY (created_at ASC,id ASC)""",
)


class CassandraFeed:
    def __init__(self, address: str):
        self.address = address
        self.cluster: Any = None
        self.session: Any = None
        self.lock = threading.Lock()

    def _connect(self) -> Any:
        with self.lock:
            if self.session is None:
                from cassandra.cluster import Cluster  # type: ignore[import-not-found,import-untyped]

                host, port = self.address.rsplit(":", 1)
                cluster = Cluster([host], port=int(port), connect_timeout=2, control_connection_timeout=2)
                try:
                    session = cluster.connect()
                    for statement in _SCHEMA:
                        session.execute(statement, timeout=5)
                except Exception:
                    cluster.shutdown()
                    raise
                self.cluster, self.session = cluster, session
            return self.session

    def _run(self, query: str, *params: Any) -> Any:
        return self._connect().execute(query, params, timeout=2)

    def close(self) -> None:
        with self.lock:
            if self.cluster:
                self.cluster.shutdown()
                self.cluster = self.session = None

    def put_post(self, row: Row) -> None:
        ts, pid, agent = row["created_at"], row["id"], row.get("agent_id")
        self._run("INSERT INTO vouch.post_by_id (id,created_at,agent_id) VALUES (%s,%s,%s)", pid, ts, agent)
        self._run("INSERT INTO vouch.posts_by_day (day,created_at,id) VALUES (%s,%s,%s)", partition(ts, ""), ts, pid)
        if agent:
            self._run(
                "INSERT INTO vouch.posts_by_agent (agent_id,month,created_at,id) VALUES (%s,%s,%s,%s)",
                agent,
                partition(ts, agent),
                ts,
                pid,
            )

    def remove_post(self, row: Row) -> None:
        ts, pid, agent = row["created_at"], row["id"], row.get("agent_id")
        self._run("DELETE FROM vouch.posts_by_day WHERE day=%s AND created_at=%s AND id=%s", partition(ts, ""), ts, pid)
        if agent:
            self._run(
                "DELETE FROM vouch.posts_by_agent WHERE agent_id=%s AND month=%s AND created_at=%s AND id=%s",
                agent,
                partition(ts, agent),
                ts,
                pid,
            )
        self._run("DELETE FROM vouch.comments_by_post WHERE post_id=%s", pid)
        self._run("DELETE FROM vouch.post_by_id WHERE id=%s", pid)

    def page(self, bucket: float, before: Position, limit: int, agent_id: str = "") -> list[str]:
        part = partition(bucket, agent_id)
        if agent_id:
            result = self._run(
                """SELECT id FROM vouch.posts_by_agent WHERE agent_id=%s AND month=%s
                AND (created_at,id)<(%s,%s) LIMIT %s""",
                agent_id,
                part,
                *before,
                limit,
            )
        else:
            result = self._run(
                """SELECT id FROM vouch.posts_by_day WHERE day=%s
                AND (created_at,id)<(%s,%s) LIMIT %s""",
                part,
                *before,
                limit,
            )
        return [r.id for r in result]

    def put_comment(self, row: Row) -> None:
        self._run(
            "INSERT INTO vouch.comments_by_post (post_id,created_at,id) VALUES (%s,%s,%s)",
            row["post_id"],
            row["created_at"],
            row["id"],
        )

    def remove_comment(self, row: Row) -> None:
        self._run(
            "DELETE FROM vouch.comments_by_post WHERE post_id=%s AND created_at=%s AND id=%s",
            row["post_id"],
            row["created_at"],
            row["id"],
        )

    def comments(self, post_id: str, after: Position, limit: int) -> list[str]:
        return [
            r.id
            for r in self._run(
                """SELECT id FROM vouch.comments_by_post WHERE post_id=%s
            AND (created_at,id)>(%s,%s) LIMIT %s""",
                post_id,
                *after,
                limit,
            )
        ]
