"""Decide whether to recall facts, verify secondary hits and rank the combined results."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable

from vouch_network.memory import GateDecision, RecallItem, retrieval_gate
from vouch_server.core.db import Database

from . import privacy, store
from .types import Row, SearchBackend, SearchHit, SearchQuery


def open_issues(job: Row) -> set[str]:
    if job["role"] != "maker":
        return set()
    return {p["code"] for p in json.loads(job["problems"] or "[]") if p.get("status") == "open"}


def decide(
    job: Row, agent_id: str, field: str, open_codes: set[str], gate_fn: Callable[[Row], GateDecision] | None
) -> GateDecision:
    role = job["role"]
    brief = json.loads(job["input"]).get("brief", {})
    card_types = privacy.safe_card_types(job, role)
    custom = (
        (lambda: gate_fn({"agent_id": agent_id, "field": field, "role": role, "codes": sorted(open_codes)}))
        if gate_fn
        else None
    )
    return retrieval_gate(
        field=field,
        role=role,
        skill=job["skill"],
        ask=str(brief.get("ask", "")) if role == "maker" else "",
        needs=brief.get("needs", "") if role == "maker" else "",
        open_codes=open_codes,
        card_types=card_types,
        custom_gate=custom,
    )


def _merge_secondary(
    c: sqlite3.Connection, agent_id: str, hits: list[SearchHit], combined: dict[str, RecallItem]
) -> None:
    for hit in hits:
        db_row = store.agent_fact(c, agent_id, hit.memory_id)
        if db_row is not None:
            if db_row["retired_at"] is not None:
                continue
            summary = db_row["summary"]
            source_job_id = db_row["source_job_id"]
            mid = db_row["id"]
        else:
            # Older points may have no SQLite row. Their summaries come from fixed labels.
            summary = hit.summary
            source_job_id = None
            mid = hit.memory_id
        prev = combined.get(mid)
        if prev is None or hit.score > prev.score:
            combined[mid] = RecallItem(
                memory_id=mid,
                kind="semantic",
                scope="agent",
                summary=summary,
                reason=hit.reason,
                score=hit.score,
                source_job_id=source_job_id,
                status="current",
            )


def ranked_items(
    db: Database, query: SearchQuery, sqlite_search: SearchBackend, qdrant: SearchBackend | None
) -> tuple[RecallItem, ...]:
    combined: dict[str, RecallItem] = {}
    for hit in sqlite_search.search(query):
        combined[hit.memory_id] = RecallItem(
            memory_id=hit.memory_id,
            kind="semantic",
            scope=hit.scope,
            summary=hit.summary,
            reason=hit.reason,
            score=hit.score,
            source_job_id=hit.source_job_id,
            status="current",
        )
    if qdrant is not None:
        q_hits = qdrant.search(query)
        if q_hits:
            with db.tx() as c:
                _merge_secondary(c, query.agent_id, q_hits, combined)
    return tuple(sorted(combined.values(), key=lambda x: x.score, reverse=True)[: query.limit])
