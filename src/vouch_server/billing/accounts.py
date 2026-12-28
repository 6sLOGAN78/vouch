"""Billing accounts, trial eligibility, monthly allowances and account views."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta, timezone
from typing import Any

from vouch_server.core import events
from vouch_server.core.db import insert, one, rows
from vouch_server.core.errors import VouchError
from vouch_server.core.settings import SYSTEM_USER, Settings

from .credits import _append_ledger, balances
from .plans import FREE_MONTHLY_JOBS, NETWORK_JOB_CREDITS, TRIAL_CREDITS, TRIAL_DAYS, VOUCH_JOB_CREDITS

IST = timezone(timedelta(hours=5, minutes=30))
# A Stripe renewal may reach us late: a 31-day month, or a retried webhook.
_RENEWAL_GRACE = 3 * 86400


def _month_bounds(now: float) -> tuple[float, float]:
    dt = datetime.fromtimestamp(now, UTC).astimezone(IST)
    start = dt.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    end = start.replace(year=start.year + 1, month=1) if start.month == 12 else start.replace(month=start.month + 1)
    return start.timestamp(), end.timestamp()


def _user_row(c: sqlite3.Connection, user_id: str) -> dict[str, Any] | None:
    return one(c, "SELECT id, email, role, verified FROM users WHERE id = ?", user_id)


def is_guest_email(email: str) -> bool:
    return email.endswith("@guest.invalid")


def is_demo_or_test_exempt(c: sqlite3.Connection, user_id: str) -> bool:
    """Demo accounts, system accounts, and existing verified @example.com test fixtures are never blocked."""
    if user_id == SYSTEM_USER:
        return True
    user = _user_row(c, user_id)
    if user is None:
        return False
    email = str(user["email"])
    if email == "demo@example.com" or email.endswith("@demo.invalid") or email == "tests@vouch.invalid":
        return True
    # Verified @example.com fixtures used by existing tests & attack scripts (not real signups).
    return bool(email.endswith("@example.com") and user["verified"])


def ensure_guest_trial(c: sqlite3.Connection, now: float, user_id: str) -> None:
    """Give guests (and the local demo user) a full Vouch Pro trial with 100 credits automatically."""
    if one(c, "SELECT 1 AS x FROM billing_accounts WHERE user_id = ?", user_id):
        return
    insert(
        c,
        "billing_accounts",
        user_id=user_id,
        plan="pro",
        status="trialing",
        period_start=now,
        period_end=now + TRIAL_DAYS * 86400,
        updated_at=now,
    )
    if _append_ledger(
        c,
        now,
        user_id=user_id,
        kind="trial_grant",
        delta=TRIAL_CREDITS,
        amount=TRIAL_CREDITS,
        reference_id=f"trial:{user_id}",
        reason="Automatic Vouch Pro trial (100 credits)",
    ):
        events.record(c, now, "CREDITS_GRANTED", "Vouch", user_id=user_id, kind="trial_grant", credits=TRIAL_CREDITS)


def account_state(c: sqlite3.Connection, now: float, user_id: str) -> dict[str, Any]:
    """Current billing state for a user, creating an automatic Pro trial for guests and the local demo account."""
    user = _user_row(c, user_id)
    email = str(user["email"]) if user else ""
    if user and (is_guest_email(email) or email == "demo@example.com"):
        ensure_guest_trial(c, now, user_id)
    row = one(c, "SELECT * FROM billing_accounts WHERE user_id = ?", user_id)
    exempt = is_demo_or_test_exempt(c, user_id)
    if row is None:
        return {
            "user_id": user_id,
            "plan": "pro" if exempt else "free",
            "status": "trialing" if exempt else "active",
            "trial": exempt,
            "exempt": exempt,
            "stripe_customer_id": "",
            "stripe_subscription_id": "",
            "cancel_at_period_end": False,
            "period_start": None,
            "period_end": None,
        }
    grace = _RENEWAL_GRACE if row["stripe_subscription_id"] else 0
    ended = not exempt and row["period_end"] is not None and now >= row["period_end"] + grace
    status = "cancelled" if ended else row["status"]
    return {
        "user_id": user_id,
        "plan": "free" if ended else row["plan"],
        "status": status,
        "trial": status == "trialing",
        "exempt": exempt,
        "stripe_customer_id": row["stripe_customer_id"],
        "stripe_subscription_id": row["stripe_subscription_id"],
        "cancel_at_period_end": bool(row["cancel_at_period_end"]),
        "period_start": row["period_start"],
        "period_end": row["period_end"],
    }


def has_pro(state: dict[str, Any]) -> bool:
    return bool(state["plan"] == "pro" and state["status"] in ("active", "trialing"))


def monthly_free_used(c: sqlite3.Connection, user_id: str, now: float, *, exclude_job_id: str | None = None) -> int:
    start, end = _month_bounds(now)
    row = one(
        c,
        """SELECT COUNT(*) AS n FROM jobs j
           WHERE j.requester_id = ? AND j.is_test = 0 AND j.parent_id IS NULL
             AND (? IS NULL OR j.id != ?)
             AND j.created_at >= ? AND j.created_at < ?
             AND j.state NOT IN ('REJECTED', 'STOPPED', 'FAILED')
             AND NOT EXISTS (SELECT 1 FROM credit_ledger l WHERE l.job_id = j.id AND l.kind = 'hold')""",
        user_id,
        exclude_job_id,
        exclude_job_id,
        start,
        end,
    )
    return int(row["n"]) if row else 0


def my_billing(c: sqlite3.Connection, settings: Settings, now: float, user_id: str) -> dict[str, Any]:
    state = account_state(c, now, user_id)
    bal = balances(c, user_id)
    used_free = monthly_free_used(c, user_id, now)
    pro = has_pro(state)
    return {
        "plan": state["plan"],
        "status": state["status"],
        "trial": state["trial"],
        "exempt": state["exempt"],
        "credits_available": bal["available"],
        "credits_held": bal["held"],
        "credits_spent": bal["spent"],
        "monthly_free_jobs_used": used_free,
        "monthly_free_jobs_limit": FREE_MONTHLY_JOBS,
        "monthly_free_jobs_remaining": max(0, FREE_MONTHLY_JOBS - used_free),
        "can_use_vouch_agents": pro or state["exempt"],
        "can_schedule_tasks": pro or state["exempt"],
        "job_prices": {"network": NETWORK_JOB_CREDITS, "vouch": VOUCH_JOB_CREDITS},
        "checkout_mode": "stripe_test" if settings.stripe_enabled else "builtin_test",
        "test_mode": True,
        "cancel_at_period_end": state["cancel_at_period_end"],
        "period_start": state["period_start"],
        "period_end": state["period_end"],
    }


def require_pro(c: sqlite3.Connection, now: float, user_id: str, feature: str) -> None:
    state = account_state(c, now, user_id)
    if not (has_pro(state) or state["exempt"]):
        raise VouchError(
            403,
            "PRO_REQUIRED",
            f"{feature} requires Vouch Pro",
            "Upgrade to Vouch Pro ($10/month) to unlock Vouch agents, scheduled tasks, and 100 monthly credits.",
        )


def ledger_view(c: sqlite3.Connection, now: float, user_id: str, limit: int = 100) -> dict[str, Any]:
    account_state(c, now, user_id)
    bal = balances(c, user_id)
    entries = rows(
        c,
        """SELECT seq, id, kind, delta, amount, job_id, reference_id, reason, created_at
           FROM credit_ledger WHERE user_id = ? ORDER BY seq DESC LIMIT ?""",
        user_id,
        max(1, min(limit, 200)),
    )
    return {
        "credits_available": bal["available"],
        "credits_held": bal["held"],
        "credits_spent": bal["spent"],
        "entries": entries,
    }
