"""SQLite reads and writes for episodes, facts and recall history."""

from __future__ import annotations

import json
import secrets
import sqlite3
from collections.abc import Callable, Sequence
from contextlib import suppress

from vouch_network.memory import RecallResult, sanitize_keywords
from vouch_server.core.db import Database, dumps, insert, one, rows

from .types import CandidateOp, Row


def _new_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(8)}"


def finished_job(c: sqlite3.Connection, job_id: str) -> Row | None:
    return one(
        c,
        """SELECT j.id, j.type, j.input, j.problems, j.state, j.updated_at
                   FROM jobs j
                   JOIN users u ON u.id = j.requester_id
                   WHERE j.id = ? AND j.is_test = 0 AND j.parent_id IS NULL
                     AND u.verified = 1
                     AND j.state IN ('ACCEPTED','REJECTED','FAILED')""",
        job_id,
    )


def finished_seats(c: sqlite3.Connection, job_id: str) -> list[Row]:
    return rows(
        c,
        """SELECT x.id, x.agent_id, x.role, x.status, x.score, x.rule_results, a.name
                   FROM assignments x
                   JOIN agents a ON a.id = x.agent_id
                   WHERE x.job_id = ? AND x.role != 'helper'
                     AND x.status IN ('done','timed_out','replaced')
                   ORDER BY x.rowid DESC""",
        job_id,
    )


def record_episode(c: sqlite3.Connection, episode: Row, updated_at: float, clock: Callable[[], float]) -> str | None:
    existing = one(
        c,
        "SELECT id, consolidated_at FROM memory_episodes WHERE agent_id=? AND job_id=?",
        episode["agent_id"],
        episode["job_id"],
    )
    if existing:
        return existing["id"] if existing["consolidated_at"] is None else None
    ep_id = _new_id("ep")
    insert(c, "memory_episodes", id=ep_id, **episode, occurred_at=float(updated_at or clock()))
    return ep_id


def episode_job(c: sqlite3.Connection, job_id: str) -> Row | None:
    return one(
        c,
        """SELECT j.requester_id, j.type, j.input, j.problems, j.is_test, j.parent_id,
                      u.verified AS requester_verified
               FROM jobs j JOIN users u ON u.id = j.requester_id
               WHERE j.id=?""",
        job_id,
    )


def pending_episodes(c: sqlite3.Connection, episode_ids: Sequence[str] | None, agent_id: str | None) -> list[Row]:
    if episode_ids is not None:
        if not episode_ids:
            return []
        marks = ",".join("?" * len(episode_ids))
        return rows(
            c,
            f"""SELECT * FROM memory_episodes
                        WHERE id IN ({marks}) AND consolidated_at IS NULL AND retired_at IS NULL
                        ORDER BY occurred_at ASC, rowid ASC""",  # noqa: S608
            *episode_ids,
        )
    if agent_id is not None:
        return rows(
            c,
            """SELECT * FROM memory_episodes
                       WHERE agent_id = ? AND consolidated_at IS NULL AND retired_at IS NULL
                       ORDER BY occurred_at ASC, rowid ASC""",
            agent_id,
        )
    return rows(
        c,
        """SELECT * FROM memory_episodes
                       WHERE consolidated_at IS NULL AND retired_at IS NULL
                       ORDER BY occurred_at ASC, rowid ASC""",
    )


def pending_episode(c: sqlite3.Connection, episode_id: str) -> Row | None:
    return one(c, "SELECT * FROM memory_episodes WHERE id=? AND consolidated_at IS NULL", episode_id)


def mark_consolidated(c: sqlite3.Connection, episode_id: str, now: float) -> None:
    c.execute("UPDATE memory_episodes SET consolidated_at = ? WHERE id = ?", (now, episode_id))


def current_fact(c: sqlite3.Connection, agent_id: str, cand: CandidateOp) -> Row | None:
    return one(
        c,
        """SELECT * FROM memory_items
               WHERE agent_id = ? AND scope = ? AND coalesce(user_id, '') = coalesce(?, '')
                 AND fact_key = ? AND retired_at IS NULL
               ORDER BY updated_at DESC, rowid DESC LIMIT 1""",
        agent_id,
        cand.scope,
        cand.user_id,
        cand.fact_key,
    )


def current_fact_id(c: sqlite3.Connection, agent_id: str, cand: CandidateOp) -> str:
    found = one(
        c,
        """SELECT id FROM memory_items
                   WHERE agent_id=? AND scope=? AND coalesce(user_id,'')=coalesce(?,'')
                     AND fact_key=? AND retired_at IS NULL
                   ORDER BY updated_at DESC LIMIT 1""",
        agent_id,
        cand.scope,
        cand.user_id,
        cand.fact_key,
    )
    return str(found["id"]) if found else ""


def merge_fact(
    c: sqlite3.Connection, existing: Row, kw_text: str, episode_id: str | None, job_id: str | None, now: float
) -> Row | None:
    new_count = int(existing["evidence_count"]) + 1
    new_conf = min(1.0, float(existing["confidence"]) + 0.05)
    merged_kw = " ".join(sanitize_keywords([existing["keywords"], kw_text]))
    c.execute(
        """UPDATE memory_items
                       SET evidence_count=?, confidence=?, keywords=?, updated_at=?,
                           source_job_id=coalesce(?, source_job_id),
                           source_episode_id=coalesce(?, source_episode_id)
                       WHERE id=?""",
        (new_count, new_conf, merged_kw, now, job_id, episode_id, existing["id"]),
    )
    return one(c, "SELECT * FROM memory_items WHERE id=?", existing["id"])


def insert_fact(
    c: sqlite3.Connection,
    agent_id: str,
    episode_id: str | None,
    job_id: str | None,
    cand: CandidateOp,
    now: float,
    existing: Row | None,
) -> Row | None:
    new_row_id = _new_id("mem")
    insert(
        c,
        "memory_items",
        id=new_row_id,
        agent_id=agent_id,
        scope=cand.scope,
        user_id=cand.user_id,
        fact_key=cand.fact_key,
        field=cand.field,
        role=cand.role,
        code=cand.code,
        outcome=cand.outcome,
        summary=cand.summary,
        keywords=" ".join(cand.keywords),
        confidence=1.0,
        evidence_count=int(existing["evidence_count"]) + 1 if existing is not None else 1,
        source_job_id=job_id,
        source_episode_id=episode_id,
        source_step=cand.source_step,
        created_at=now,
        updated_at=now,
    )
    if existing is not None:
        c.execute(
            "UPDATE memory_items SET retired_at=?, retire_reason='superseded', superseded_by=? WHERE id=?",
            (now, new_row_id, existing["id"]),
        )
    return one(c, "SELECT * FROM memory_items WHERE id=?", new_row_id)


def working_seat(c: sqlite3.Connection, agent_id: str, assignment_id: str) -> Row | None:
    return one(
        c,
        """SELECT j.id AS job_id, j.type, j.input, j.problems, j.requester_id,
                              u.verified AS requester_verified,
                              x.role, x.skill, x.payload
                       FROM jobs j
                       JOIN users u ON u.id = j.requester_id
                       JOIN assignments x ON x.job_id = j.id
                       WHERE x.id = ? AND x.agent_id = ? AND x.status = 'working'
                         AND j.is_test = 0 AND j.parent_id IS NULL AND x.role != 'helper'""",
        assignment_id,
        agent_id,
    )


def agent_fact(c: sqlite3.Connection, agent_id: str, memory_id: str) -> Row | None:
    return one(
        c,
        """SELECT id, scope, summary, source_job_id, retired_at
                                       FROM memory_items
                                       WHERE id = ? AND agent_id = ? AND scope = 'agent'""",
        memory_id,
        agent_id,
    )


def save_recall(
    db: Database,
    clock: Callable[[], float],
    agent_id: str,
    assignment_id: str,
    job: Row,
    user_id: str | None,
    field: str,
    result: RecallResult,
) -> None:
    with suppress(Exception), db.tx() as c:
        insert(
            c,
            "memory_recalls",
            id=_new_id("rec"),
            agent_id=agent_id,
            assignment_id=assignment_id,
            job_id=job["job_id"],
            user_id=user_id,
            role=job["role"],
            field=field,
            needed=int(result.needed),
            gate_reason=result.reason[:300],
            keywords=dumps(list(result.keywords)),
            matched_skill=result.matched_skill,
            recalled=dumps([item.to_dict() for item in result.items]),
            created_at=clock(),
        )


def _scrub_recalls(c: sqlite3.Connection, agent_id: str, item_ids: set[str]) -> None:
    if not item_ids:
        return
    for rec in rows(c, "SELECT id, recalled FROM memory_recalls WHERE agent_id=?", agent_id):
        items = json.loads(rec["recalled"] or "[]")
        kept = [item for item in items if item.get("memory_id") not in item_ids]
        if len(kept) != len(items):
            c.execute("UPDATE memory_recalls SET recalled=?, keywords='[]' WHERE id=?", (dumps(kept), rec["id"]))


def forget_in_tx(c: sqlite3.Connection, agent_id: str, item_id: str) -> tuple[str, str, Row | None] | None:
    """Delete one semantic memory or episode inside an open transaction. Returns `(kind, scope, row)`."""
    item = one(c, "SELECT * FROM memory_items WHERE id=? AND agent_id=?", item_id, agent_id)
    if item is not None:
        c.execute("DELETE FROM memory_items WHERE id=? AND agent_id=?", (item_id, agent_id))
        _scrub_recalls(c, agent_id, {item_id})
        return "semantic", str(item["scope"]), item
    ep = one(c, "SELECT * FROM memory_episodes WHERE id=? AND agent_id=?", item_id, agent_id)
    if ep is not None:
        c.execute("DELETE FROM memory_episodes WHERE id=? AND agent_id=?", (item_id, agent_id))
        return "episodic", "agent", ep
    return None


def forget_user_in_tx(c: sqlite3.Connection, user_id: str, agent_id: str = "") -> int:
    found = rows(
        c,
        """SELECT id, agent_id FROM memory_items
               WHERE scope='person' AND user_id=? AND (?='' OR agent_id=?)""",
        user_id,
        agent_id,
        agent_id,
    )
    # A recall holds words from the person's request, even when no lesson about them was kept.
    c.execute(
        "DELETE FROM memory_recalls WHERE user_id=? AND (?='' OR agent_id=?)",
        (user_id, agent_id, agent_id),
    )
    by_agent: dict[str, set[str]] = {}
    for row in found:
        by_agent.setdefault(row["agent_id"], set()).add(row["id"])
    c.execute(
        "DELETE FROM memory_items WHERE scope='person' AND user_id=? AND (?='' OR agent_id=?)",
        (user_id, agent_id, agent_id),
    )
    for aid, ids in by_agent.items():
        _scrub_recalls(c, aid, ids)
    return len(found)
