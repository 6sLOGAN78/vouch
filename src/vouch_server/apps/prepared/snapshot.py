"""Prepared-action kind lookup, snapshot hashing, and API view projection."""

from __future__ import annotations

import hashlib
import json

from vouch_server.apps.base import Data
from vouch_server.apps.sandbox import APPS, PREPARED_ACTION_KINDS
from vouch_server.core.db import dumps

_DIGEST_FIELDS = (
    "id",
    "user_id",
    "job_id",
    "agent_id",
    "app",
    "action",
    "kind",
    "items",
    "subtotal_inr",
    "fees_inr",
    "total_inr",
    "address",
    "shared_data",
    "parameters",
    "created_at",
    "expires_at",
)


def is_prepared_action(app: str, action: str) -> bool:
    return (app, action) in PREPARED_ACTION_KINDS


def _state_label(state: str) -> str:
    return "placed (sandbox)" if state == "placed" else state


def snapshot_digest(row: Data) -> str:
    return hashlib.sha256(dumps([row[k] for k in _DIGEST_FIELDS]).encode()).hexdigest()


def items_hash(items: list[Data]) -> str:
    return hashlib.sha256(dumps(items).encode()).hexdigest()


def to_view(row: Data) -> Data:
    items = json.loads(row["items"])
    checks = json.loads(row["checks"])
    params = json.loads(row["parameters"])
    return {
        "id": row["id"],
        "job_id": row["job_id"],
        "agent_id": row["agent_id"],
        "agent": params["agent"],
        "app": row["app"],
        "app_name": APPS[row["app"]].name,
        "sandbox": True,
        "action": row["action"],
        "kind": row["kind"],
        "title": row["title"],
        "why": row["why"],
        "items": items,
        "items_hash": items_hash(items),
        "subtotal_inr": row["subtotal_inr"],
        "fees_inr": row["fees_inr"],
        "fee_breakdown": params.get("fee_breakdown", {}),
        "total_inr": row["total_inr"],
        "address": row["address"],
        "shared_data": json.loads(row["shared_data"]),
        "checks": checks,
        "checks_ok": all(ch["ok"] for ch in checks),
        "state": row["state"],
        "state_label": _state_label(row["state"]),
        "receipt": json.loads(row["receipt"]) if row["receipt"] else None,
        "created_at": row["created_at"],
        "expires_at": row["expires_at"],
        "approved_at": row["approved_at"],
        "placed_at": row["placed_at"],
        "cancelled_at": row["cancelled_at"],
    }
