"""Merge duplicate facts and retire older contradictions within each agent's memory."""

from __future__ import annotations

import sqlite3

from vouch_network.memory import detect_contradiction, jaccard_similarity, sanitize_keywords
from vouch_server.core.db import rows

from .types import Row


def _same_scope(newer: Row, older: Row) -> bool:
    return (
        newer["scope"] == older["scope"] and newer["user_id"] == older["user_id"] and newer["field"] == older["field"]
    )


def _duplicate(newer: Row, older: Row) -> bool:
    if not _same_scope(newer, older) or newer["role"] != older["role"]:
        return False
    same_outcome = newer["outcome"] == older["outcome"]
    return (
        (newer["fact_key"] == older["fact_key"] and same_outcome)
        or newer["summary"].casefold() == older["summary"].casefold()
        or (same_outcome and jaccard_similarity(newer["summary"], older["summary"]) >= 0.85)
    )


def _contradiction(newer: Row, older: Row) -> bool:
    if not _same_scope(newer, older):
        return False
    if newer["fact_key"] == older["fact_key"] and newer["summary"] != older["summary"]:
        return True
    if (
        newer["role"] == older["role"]
        and newer["code"]
        and newer["code"] == older["code"]
        and newer["outcome"]
        and older["outcome"]
        and newer["outcome"] != older["outcome"]
    ):
        return True
    return detect_contradiction(older["summary"], newer["summary"])


def _merge_duplicate(c: sqlite3.Connection, dup: Row, item: Row, now: float) -> None:
    merged_kw = " ".join(sanitize_keywords([dup["keywords"], item["keywords"]]))
    c.execute(
        """UPDATE memory_items
                               SET evidence_count = evidence_count + ?, keywords = ?, updated_at = ?
                               WHERE id = ?""",
        (int(item["evidence_count"]), merged_kw, now, dup["id"]),
    )
    c.execute(
        """UPDATE memory_items
                               SET retired_at = ?, retire_reason = 'merged_duplicate', superseded_by = ?
                               WHERE id = ?""",
        (now, dup["id"], item["id"]),
    )


def _retire_contradiction(c: sqlite3.Connection, clash: Row, item: Row, now: float) -> None:
    c.execute(
        """UPDATE memory_items
                               SET retired_at = ?, retire_reason = 'contradiction', superseded_by = ?
                               WHERE id = ?""",
        (now, clash["id"], item["id"]),
    )


def reflect(c: sqlite3.Connection, agent_id: str | None, now: float) -> tuple[dict[str, int], list[Row]]:
    merged = 0
    contradictions = 0
    retired_rows: list[Row] = []
    items = rows(
        c,
        """SELECT * FROM memory_items
                   WHERE retired_at IS NULL AND (? IS NULL OR agent_id = ?)
                   ORDER BY agent_id, updated_at DESC, rowid DESC""",
        agent_id,
        agent_id,
    )
    scanned = len(items)
    by_agent: dict[str, list[Row]] = {}
    for item in items:
        by_agent.setdefault(item["agent_id"], []).append(item)

    for group in by_agent.values():
        survivors: list[Row] = []
        for item in group:
            dup = next((s for s in survivors if _duplicate(s, item)), None)
            if dup is not None:
                _merge_duplicate(c, dup, item, now)
                retired_rows.append(item)
                merged += 1
                continue

            clash = next((s for s in survivors if _contradiction(s, item)), None)
            if clash is not None:
                _retire_contradiction(c, clash, item, now)
                retired_rows.append(item)
                contradictions += 1
                continue

            survivors.append(item)
    return {"merged": merged, "contradictions_retired": contradictions, "scanned": scanned}, retired_rows
