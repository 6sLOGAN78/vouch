"""Build the memory lists, counts and last recall visible to a particular viewer."""

from __future__ import annotations

import json
import sqlite3

from vouch_server.core.db import one, rows

from . import privacy
from .types import Row


def _scope(viewer_id: str) -> tuple[str, tuple[str, ...]]:
    if viewer_id:
        return "(scope = 'agent' OR (scope = 'person' AND user_id = ?))", (viewer_id,)
    return "scope = 'agent'", ()


def _status(status: str) -> str:
    if status == "current":
        return "AND retired_at IS NULL"
    if status == "retired":
        return "AND retired_at IS NOT NULL"
    return ""


def _fact(row: Row, viewer_id: str, can_manage: bool) -> Row:
    can_forget = can_manage or (row["scope"] == "person" and row["user_id"] == viewer_id)
    return {
        "id": row["id"],
        "kind": "semantic",
        "scope": row["scope"],
        "fact_key": row["fact_key"],
        "field": row["field"],
        "role": row["role"],
        "code": row["code"],
        "outcome": row["outcome"],
        "summary": row["summary"],
        "confidence": row["confidence"],
        "evidence_count": row["evidence_count"],
        "status": "retired" if row["retired_at"] is not None else "current",
        "source_job_id": row["source_job_id"],
        "source_episode_id": row["source_episode_id"],
        "source_step": row["source_step"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "retired_at": row["retired_at"],
        "retire_reason": row["retire_reason"],
        "superseded_by": row["superseded_by"],
        "can_forget": bool(can_forget),
    }


def semantic(
    c: sqlite3.Connection, agent_id: str, viewer_id: str, status: str, limit: int, *, can_manage: bool
) -> list[Row]:
    scope_clause, scope_params = _scope(viewer_id)
    status_clause = _status(status)
    found = rows(
        c,
        f"""SELECT id, scope, user_id, fact_key, field, role, code, outcome, summary,
                           confidence, evidence_count, source_job_id, source_episode_id, source_step,
                           created_at, updated_at, retired_at, retire_reason, superseded_by
                    FROM memory_items
                    WHERE agent_id = ? AND {scope_clause} {status_clause}
                    ORDER BY (retired_at IS NOT NULL) ASC, updated_at DESC, rowid DESC
                    LIMIT ?""",  # noqa: S608
        agent_id,
        *scope_params,
        limit,
    )
    return [_fact(row, viewer_id, can_manage) for row in found]


def _episode(ep: Row, can_manage: bool) -> Row:
    return {
        "id": ep["id"],
        "kind": "episodic",
        "scope": "agent",
        "field": ep["field"],
        "role": ep["role"],
        "outcome": ep["outcome"],
        "mistakes": json.loads(ep["mistakes"] or "[]"),
        "trust_before": ep["trust_before"],
        "trust_after": ep["trust_after"],
        "summary": ep["summary"],
        "status": "retired" if ep["retired_at"] is not None else "current",
        "source_job_id": ep["job_id"],
        "source_step": ep["source_step"],
        "occurred_at": ep["occurred_at"],
        "consolidated_at": ep["consolidated_at"],
        "retired_at": ep["retired_at"],
        "can_forget": bool(can_manage),
    }


def episodic(c: sqlite3.Connection, agent_id: str, status: str, limit: int, *, can_manage: bool) -> list[Row]:
    status_clause = _status(status)
    ep_rows = rows(
        c,
        f"""SELECT id, job_id, role, field, outcome, mistakes, trust_before, trust_after,
                           summary, source_step, occurred_at, consolidated_at, retired_at
                    FROM memory_episodes
                    WHERE agent_id = ? {status_clause}
                    ORDER BY occurred_at DESC, rowid DESC
                    LIMIT ?""",  # noqa: S608
        agent_id,
        limit,
    )
    return [_episode(ep, can_manage) for ep in ep_rows]


def counts(c: sqlite3.Connection, agent_id: str, viewer_id: str, procedural_count: int) -> dict[str, int]:
    scope_clause, scope_params = _scope(viewer_id)
    return {
        "procedural": procedural_count,
        "semantic_current": c.execute(
            f"SELECT count(*) FROM memory_items WHERE agent_id=? AND {scope_clause} AND retired_at IS NULL",  # noqa: S608
            (agent_id, *scope_params),
        ).fetchone()[0],
        "semantic_retired": c.execute(
            f"SELECT count(*) FROM memory_items WHERE agent_id=? AND {scope_clause} AND retired_at IS NOT NULL",  # noqa: S608
            (agent_id, *scope_params),
        ).fetchone()[0],
        "episodic": c.execute("SELECT count(*) FROM memory_episodes WHERE agent_id=?", (agent_id,)).fetchone()[0],
    }


def last_recall(c: sqlite3.Connection, agent_id: str, viewer_id: str) -> Row | None:
    rec = one(
        c,
        """SELECT assignment_id, job_id, user_id, role, field, needed, gate_reason,
                      keywords, matched_skill, recalled, created_at
               FROM memory_recalls
               WHERE agent_id = ?
               ORDER BY created_at DESC, rowid DESC LIMIT 1""",
        agent_id,
    )
    if not rec:
        return None
    return privacy.filter_recall_for_viewer(rec, viewer_id)
