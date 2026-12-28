"""Job quotes, eligibility, billing summaries and idempotent job starts."""

from __future__ import annotations

import sqlite3
from typing import Any

from vouch_server.core.db import one, rows
from vouch_server.core.errors import VouchError

from .accounts import account_state, has_pro, is_demo_or_test_exempt, monthly_free_used
from .credits import balances, place_hold
from .plans import FREE_MONTHLY_JOBS, Tier, credit_cost


def quote(c: sqlite3.Connection, now: float, user_id: str, tier: Tier = "network") -> dict[str, Any]:
    """Price and eligibility shown in JSON before the person starts a job."""
    state = account_state(c, now, user_id)
    available = balances(c, user_id)["available"]
    used_free = monthly_free_used(c, user_id, now)
    free_left = max(0, FREE_MONTHLY_JOBS - used_free)
    cost = credit_cost(tier)
    pro = has_pro(state)
    allowed = available >= cost

    if state["exempt"]:
        allowed = True
        reason = "Demo or test account."
    elif tier == "vouch" and not pro:
        allowed = False
        reason = "Vouch agents require Vouch Pro ($10/month)."
    elif tier == "vouch":
        reason = (
            f"Holds {cost} credits on start; charged only if accepted, refunded if refused, failed or stopped."
            if allowed
            else f"You need {cost} credits to start a Vouch agent job (you have {available})."
        )
    elif pro:
        reason = (
            f"Holds {cost} credit on start; charged only if accepted, refunded if refused, failed or stopped."
            if allowed
            else f"You need {cost} credit to start a network job (you have {available})."
        )
    elif free_left > 0:
        cost = 0
        allowed = True
        reason = f"Included in Free plan ({free_left} of {FREE_MONTHLY_JOBS} monthly jobs left)."
    elif allowed:
        reason = f"Free monthly limit reached; holds {cost} extra credit on start."
    else:
        reason = f"You used all {FREE_MONTHLY_JOBS} Free jobs this month. Upgrade to Vouch Pro or add credits."

    return {
        "tier": tier,
        "plan": state["plan"],
        "credits_cost": cost,
        "will_charge_credits": 0 if state["exempt"] and not available else cost,
        "allowed": allowed,
        "reason": reason,
        "credits_available": available,
        "monthly_free_remaining": free_left,
        "pro_required": tier == "vouch",
    }


def resolve_job_tier(c: sqlite3.Connection, now: float, user_id: str, requested_tier: str | None) -> str:
    """Resolve effective matcher tier: 'auto' for exempt demo/test defaults, 'network' or 'vouch' otherwise."""
    if requested_tier in ("network", "vouch"):
        return requested_tier
    state = account_state(c, now, user_id)
    if state["exempt"]:
        return "auto"
    return "network"


def check_and_hold(c: sqlite3.Connection, now: float, user_id: str, job_id: str, tier: str) -> dict[str, Any]:
    """Check plan & credits and atomically place a hold in the append-only ledger on job start."""
    state = account_state(c, now, user_id)
    effective: Tier = "vouch" if tier == "vouch" else "network"
    cost = credit_cost(effective)
    pro = has_pro(state)
    available = balances(c, user_id)["available"]

    if state["exempt"]:
        if available < cost or not one(c, "SELECT 1 AS x FROM billing_accounts WHERE user_id = ?", user_id):
            return {"tier": effective, "credits_cost": 0, "status": "exempt"}
    elif effective == "vouch":
        if not pro:
            raise VouchError(
                403,
                "PRO_REQUIRED",
                "Vouch agents require Vouch Pro",
                "Upgrade to Vouch Pro ($10/month) to use Vouch agents.",
            )
        if available < cost:
            raise VouchError(
                402,
                "INSUFFICIENT_CREDITS",
                "Not enough credits to start this job",
                f"A Vouch agent job needs {cost} credits and you have {available}.",
            )
    elif not pro:
        used_free = monthly_free_used(c, user_id, now, exclude_job_id=job_id)
        if used_free < FREE_MONTHLY_JOBS:
            return {"tier": effective, "credits_cost": 0, "status": "free"}
        if available < cost:
            raise VouchError(
                402,
                "PLAN_LIMIT_REACHED",
                "Monthly Free job limit reached",
                f"Free includes {FREE_MONTHLY_JOBS} network jobs a month. Upgrade to Vouch Pro or add 50 credits.",
            )
    elif available < cost:
        raise VouchError(
            402,
            "INSUFFICIENT_CREDITS",
            "Not enough credits to start this job",
            f"A network job needs {cost} credit and you have {available}.",
        )

    place_hold(c, now, user_id, job_id, effective, cost, exempt=state["exempt"])
    return {"tier": effective, "credits_cost": cost, "status": "held"}


def job_billing_summary(c: sqlite3.Connection, job: dict[str, Any]) -> dict[str, Any]:
    entries = rows(c, "SELECT kind, amount FROM credit_ledger WHERE job_id = ? ORDER BY seq", job["id"])
    tier = job["input"].get("tier") or "network"
    if tier == "auto":
        tier = "network"
    if not entries:
        return {
            "tier": tier,
            "credits_cost": 0,
            "status": "exempt" if is_demo_or_test_exempt(c, job["requester_id"]) else "free",
        }
    kinds = [e["kind"] for e in entries]
    cost = int(entries[0]["amount"])
    if "charge" in kinds:
        status = "charged"
    elif "release" in kinds:
        status = "released"
    else:
        status = "held"
    return {"tier": tier, "credits_cost": cost, "status": status}


def lookup_idempotency(c: sqlite3.Connection, user_id: str, key: str | None) -> str | None:
    if not key:
        return None
    row = one(
        c,
        "SELECT job_id FROM billing_idempotency WHERE user_id = ? AND idempotency_key = ?",
        user_id,
        key,
    )
    return str(row["job_id"]) if row else None


def save_idempotency(c: sqlite3.Connection, now: float, user_id: str, key: str | None, job_id: str) -> None:
    if not key:
        return
    c.execute(
        """INSERT OR IGNORE INTO billing_idempotency (user_id, idempotency_key, job_id, created_at)
           VALUES (?,?,?,?)""",
        (user_id, key, job_id, now),
    )
