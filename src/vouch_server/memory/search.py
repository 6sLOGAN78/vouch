"""SQLite full-text search, with a field and preference fallback for sparse matches."""

from __future__ import annotations

import sqlite3

from vouch_network.memory import fts5_query
from vouch_server.core.db import Database, rows

from .types import Row, SearchHit, SearchQuery


def _scope(user_id: str | None) -> tuple[str, tuple[str, ...]]:
    if user_id is not None:
        return "(m.scope='agent' OR (m.scope='person' AND m.user_id=?))", (user_id,)
    return "m.scope='agent'", ()


def _keyword_matches(c: sqlite3.Connection, query: SearchQuery, match_expr: str) -> list[Row]:
    scope_sql, scope_params = _scope(query.user_id)
    return rows(
        c,
        f"""SELECT m.id, m.scope, m.field, m.role, m.code, m.summary, m.source_job_id,
                               m.evidence_count, m.updated_at, -bm25(memory_items_fts) AS bm25_score
                        FROM memory_items m
                        JOIN memory_items_fts ON memory_items_fts.rowid = m.rowid
                        WHERE memory_items_fts MATCH ?
                          AND m.agent_id = ?
                          AND m.retired_at IS NULL
                          AND (m.role = '' OR m.role = ?)
                          AND {scope_sql}
                        ORDER BY bm25_score DESC, m.updated_at DESC
                        LIMIT ?""",  # noqa: S608
        match_expr,
        query.agent_id,
        query.role,
        *scope_params,
        query.limit * 2,
    )


def _fallback_matches(c: sqlite3.Connection, query: SearchQuery) -> list[Row]:
    scope_sql, scope_params = _scope(query.user_id)
    return rows(
        c,
        f"""SELECT m.id, m.scope, m.field, m.role, m.code, m.summary, m.source_job_id, m.updated_at
                        FROM memory_items m
                        WHERE m.agent_id = ?
                          AND m.retired_at IS NULL
                          AND (m.role = '' OR m.role = ?)
                          AND (m.field = ? OR m.scope = 'person')
                          AND {scope_sql}
                        ORDER BY (m.field = ?) DESC, m.updated_at DESC
                        LIMIT ?""",  # noqa: S608
        query.agent_id,
        query.role,
        query.field,
        *scope_params,
        query.field,
        query.limit * 2,
    )


def _keyword_score(row: Row, query: SearchQuery) -> tuple[float, str]:
    score = max(0.05, float(row["bm25_score"]))
    reasons = ["SQLite FTS5 keyword match"]
    if row["field"] == query.field:
        score += 1.5
        reasons.append(f"field={query.field}")
    if row["code"] and row["code"] in query.codes:
        score += 2.0
        reasons.append(f"issue={row['code']}")
    if row["scope"] == "person":
        score += 0.5
        reasons.append("person preference")
    return score, "; ".join(reasons)


def _fallback_score(row: Row, query: SearchQuery) -> tuple[float, str]:
    score = 0.8 if row["field"] == query.field else 0.4
    if row["code"] and row["code"] in query.codes:
        score += 1.5
    return score, f"Matched agent memory for {row['field']} / {query.role}"


class SqliteFtsSearch:
    """Source-of-truth semantic search backed by SQLite FTS5. Requires no extra packages."""

    name = "sqlite_fts5"

    def __init__(self, db: Database) -> None:
        self.db = db

    def index(self, item: Row) -> None:
        # Maintained atomically by SQLite triggers on memory_items.
        return

    def remove(self, memory_id: str, item: Row | None = None) -> None:
        # Maintained atomically by SQLite triggers on memory_items.
        return

    def _hit(self, row: Row, score: float, reason: str) -> SearchHit:
        return SearchHit(
            memory_id=row["id"],
            score=score,
            backend=self.name,
            reason=reason,
            scope=row["scope"],
            summary=row["summary"],
            source_job_id=row["source_job_id"],
        )

    def search(self, query: SearchQuery) -> list[SearchHit]:
        match_expr = fts5_query(query.keywords)
        hits: list[SearchHit] = []
        seen: set[str] = set()
        with self.db.tx() as c:
            if match_expr:
                for row in _keyword_matches(c, query, match_expr):
                    hits.append(self._hit(row, *_keyword_score(row, query)))
                    seen.add(row["id"])

            if len(hits) < query.limit:
                for row in _fallback_matches(c, query):
                    if row["id"] not in seen:
                        hits.append(self._hit(row, *_fallback_score(row, query)))
                        seen.add(row["id"])
        hits.sort(key=lambda h: h.score, reverse=True)
        return hits[: query.limit]

    def close(self) -> None:
        return
