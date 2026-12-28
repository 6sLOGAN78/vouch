"""Privacy and scope rules defining what agent memory may never keep or reveal."""

from __future__ import annotations

import json
from typing import Any

from vouch_network.memory import is_unsafe_memory_text, strip_private_markers

from .categories import ADVICE, FIELDS, ROLES
from .types import Row

_SYSTEM_USER = "u_vouch"


def validate_scope(scope: str, user_id: str | None) -> None:
    if scope not in ("agent", "person") or (scope == "person") != (user_id is not None):
        raise ValueError("person scope requires user_id; agent scope forbids user_id")


def ensure_safe_text(text: str) -> None:
    if is_unsafe_memory_text(text):
        raise ValueError("Unsafe or hidden test content cannot enter memory")


def clean_brief_needs(raw_needs: Any) -> str:
    text = (
        strip_private_markers(raw_needs)
        if isinstance(raw_needs, str)
        else strip_private_markers("; ".join(str(x) for x in raw_needs if isinstance(x, str)))
    )
    if len(text) < 4 or is_unsafe_memory_text(text):
        return ""
    return text[:280]


def clean_dismissed_reason(raw_reason: Any) -> str:
    reason = strip_private_markers(str(raw_reason))[:200]
    if not reason or is_unsafe_memory_text(reason):
        return ""
    return reason


def is_public_category_item(item: Row) -> bool:
    return (
        item.get("scope") == "agent"
        and item.get("field") in FIELDS
        and item.get("role") in ROLES
        and item.get("code") in ADVICE
        and item.get("outcome") in ("ACCEPTED", "REJECTED")
    )


def is_valid_qdrant_payload(data: Row, agent_id: str, role: str) -> bool:
    return (
        data.get("agent") == agent_id
        and data.get("role") == role
        and data.get("field") in FIELDS
        and data.get("code") in ADVICE
        and data.get("outcome") in ("ACCEPTED", "REJECTED")
    )


def person_scope_user_id(job: Row) -> str | None:
    if job["requester_verified"] and job["role"] == "maker" and job["requester_id"] != _SYSTEM_USER:
        return job["requester_id"]
    return None


def can_store_person_facts(job: Row, role: str, outcome: str) -> bool:
    return role == "maker" and job["requester_id"] != _SYSTEM_USER and outcome in ("ACCEPTED", "REJECTED")


def safe_card_types(job: Row, role: str) -> list[str]:
    # Never inspect raw card text for reviewers so hidden test cards can never enter query keywords.
    if role not in ("breaker", "judge"):
        return []
    cards = json.loads(job["payload"] or "{}").get("cards", [])
    return sorted({str(card.get("type", "")) for card in cards if isinstance(card, dict)})


def filter_recall_for_viewer(rec: Row, viewer_id: str) -> Row:
    same_person = bool(viewer_id) and rec["user_id"] == viewer_id
    raw_items = json.loads(rec["recalled"] or "[]")
    # Never reveal another person's facts or requester-specific keywords to public visitors or other people.
    visible_items = [item for item in raw_items if item.get("scope") != "person" or same_person]
    raw_keywords: list[str] = json.loads(rec["keywords"] or "[]")
    safe_public = {rec["field"].casefold(), rec["role"].casefold(), *(k.casefold() for k in ADVICE)}
    visible_keywords = raw_keywords if same_person else [k for k in raw_keywords if k in safe_public]
    return {
        "assignment_id": rec["assignment_id"],
        "job_id": rec["job_id"],
        "role": rec["role"],
        "field": rec["field"],
        "needed": bool(rec["needed"]),
        "reason": rec["gate_reason"],
        "keywords": visible_keywords,
        "matched_skill": rec["matched_skill"],
        "items": visible_items,
        "created_at": rec["created_at"],
    }
