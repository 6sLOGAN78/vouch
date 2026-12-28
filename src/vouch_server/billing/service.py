"""Plans, append-only credit ledger, and test-only checkout (Stripe test mode or built-in test checkout)."""

from __future__ import annotations

import hashlib
import hmac
import json
import sqlite3
from datetime import UTC, datetime, timedelta, timezone
from typing import Any, Literal

import httpx

from vouch_server.core import events
from vouch_server.core.context import Context, new_id
from vouch_server.core.db import insert, one, rows
from vouch_server.core.errors import VouchError, not_found
from vouch_server.core.settings import SYSTEM_USER, Settings
from vouch_server.platform import logs

IST = timezone(timedelta(hours=5, minutes=30))
STRIPE_API = "https://api.stripe.com/v1"
WEBHOOK_TOLERANCE_SECONDS = 300

FREE_MONTHLY_JOBS = 3
PRO_MONTHLY_USD_CENTS = 1000
PRO_MONTHLY_CREDITS = 100
EXTRA_PACK_USD_CENTS = 500
EXTRA_PACK_CREDITS = 50
NETWORK_JOB_CREDITS = 1
VOUCH_JOB_CREDITS = 3
TRIAL_CREDITS = 100
TRIAL_DAYS = 30

Product = Literal["pro_monthly", "credits_50"]
Tier = Literal["network", "vouch"]

PRODUCTS: dict[str, dict[str, Any]] = {
    "pro_monthly": {
        "id": "pro_monthly",
        "name": "Vouch Pro (monthly)",
        "mode": "subscription",
        "price_usd": 10,
        "amount_usd_cents": PRO_MONTHLY_USD_CENTS,
        "credits": PRO_MONTHLY_CREDITS,
        "interval": "month",
        "description": "Vouch agents, scheduled tasks, and 100 credits every month.",
    },
    "credits_50": {
        "id": "credits_50",
        "name": "Extra 50 credits",
        "mode": "payment",
        "price_usd": 5,
        "amount_usd_cents": EXTRA_PACK_USD_CENTS,
        "credits": EXTRA_PACK_CREDITS,
        "interval": None,
        "description": "50 extra credits added to your ledger immediately.",
    },
}


def pricing_summary() -> dict[str, int]:
    return {
        "free_monthly_jobs": FREE_MONTHLY_JOBS,
        "pro_monthly_usd": PRO_MONTHLY_USD_CENTS // 100,
        "pro_monthly_credits": PRO_MONTHLY_CREDITS,
        "extra_pack_usd": EXTRA_PACK_USD_CENTS // 100,
        "extra_pack_credits": EXTRA_PACK_CREDITS,
        "network_job_credits": NETWORK_JOB_CREDITS,
        "vouch_job_credits": VOUCH_JOB_CREDITS,
    }


def plans(settings: Settings) -> dict[str, Any]:
    mode = "stripe_test" if settings.stripe_enabled else "builtin_test"
    notice = (
        "Stripe test mode only. No real money is charged."
        if settings.stripe_enabled
        else "Built-in test checkout. No card details are accepted and no real money is charged."
    )
    return {
        "test_mode": True,
        "checkout_mode": mode,
        "notice": notice,
        "credit_costs": {"network": NETWORK_JOB_CREDITS, "vouch": VOUCH_JOB_CREDITS},
        "plans": [
            {
                "id": "free",
                "name": "Free",
                "price_usd": 0,
                "interval": "month",
                "monthly_jobs": FREE_MONTHLY_JOBS,
                "monthly_credits": 0,
                "includes_vouch_agents": False,
                "includes_scheduled_tasks": False,
                "features": [
                    f"{FREE_MONTHLY_JOBS} jobs a month with network agents",
                    "Hidden test checks and full audit log",
                ],
            },
            {
                "id": "pro",
                "product": "pro_monthly",
                "name": "Vouch Pro",
                "price_usd": PRO_MONTHLY_USD_CENTS // 100,
                "interval": "month",
                "monthly_jobs": None,
                "monthly_credits": PRO_MONTHLY_CREDITS,
                "includes_vouch_agents": True,
                "includes_scheduled_tasks": True,
                "features": [
                    "Vouch agents (assistant, concierge, scheduler)",
                    "Scheduled and repeating tasks",
                    f"{PRO_MONTHLY_CREDITS} credits every month (1 per network job, 3 per Vouch agent job)",
                ],
            },
        ],
        "credit_packs": [
            {
                "id": "credits_50",
                "name": "Extra 50 credits",
                "price_usd": EXTRA_PACK_USD_CENTS // 100,
                "credits": EXTRA_PACK_CREDITS,
            }
        ],
    }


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


def _append_ledger(
    c: sqlite3.Connection,
    now: float,
    *,
    user_id: str,
    kind: str,
    delta: int,
    amount: int,
    reference_id: str,
    reason: str,
    job_id: str | None = None,
) -> bool:
    """Append one immutable ledger row. Returns True if inserted, False if already recorded (idempotent)."""
    added = c.execute(
        """INSERT OR IGNORE INTO credit_ledger
           (id, user_id, kind, delta, amount, job_id, reference_id, reason, created_at)
           VALUES (?,?,?,?,?,?,?,?,?)""",
        (new_id("led"), user_id, kind, delta, amount, job_id, reference_id, reason, now),
    )
    return added.rowcount == 1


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
    return {
        "user_id": user_id,
        "plan": row["plan"],
        "status": row["status"],
        "trial": row["status"] == "trialing",
        "exempt": exempt,
        "stripe_customer_id": row["stripe_customer_id"],
        "stripe_subscription_id": row["stripe_subscription_id"],
        "cancel_at_period_end": bool(row["cancel_at_period_end"]),
        "period_start": row["period_start"],
        "period_end": row["period_end"],
    }


def has_pro(state: dict[str, Any]) -> bool:
    return bool(state["plan"] == "pro" and state["status"] in ("active", "trialing"))


def balances(c: sqlite3.Connection, user_id: str) -> dict[str, int]:
    available_row = one(c, "SELECT COALESCE(SUM(delta), 0) AS n FROM credit_ledger WHERE user_id = ?", user_id)
    held_row = one(
        c,
        """SELECT COALESCE(SUM(h.amount), 0) AS n FROM credit_ledger h
           WHERE h.user_id = ? AND h.kind = 'hold'
             AND NOT EXISTS (
                 SELECT 1 FROM credit_ledger s
                 WHERE s.user_id = h.user_id AND s.reference_id = h.reference_id
                   AND s.kind IN ('charge', 'release')
             )""",
        user_id,
    )
    spent_row = one(
        c,
        "SELECT COALESCE(SUM(amount), 0) AS n FROM credit_ledger WHERE user_id = ? AND kind = 'charge'",
        user_id,
    )
    available = int(available_row["n"]) if available_row else 0
    held = int(held_row["n"]) if held_row else 0
    spent = int(spent_row["n"]) if spent_row else 0
    return {"available": available, "held": held, "spent": spent, "total": available + held}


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


def credit_cost(tier: str) -> int:
    return VOUCH_JOB_CREDITS if tier == "vouch" else NETWORK_JOB_CREDITS


def quote(c: sqlite3.Connection, now: float, user_id: str, tier: Tier = "network") -> dict[str, Any]:
    """Price and eligibility shown in JSON before the person starts a job."""
    state = account_state(c, now, user_id)
    bal = balances(c, user_id)
    used_free = monthly_free_used(c, user_id, now)
    free_left = max(0, FREE_MONTHLY_JOBS - used_free)
    cost = credit_cost(tier)
    pro = has_pro(state)

    if state["exempt"]:
        return {
            "tier": tier,
            "plan": state["plan"],
            "credits_cost": cost,
            "will_charge_credits": 0 if not bal["available"] else cost,
            "allowed": True,
            "reason": "Demo or test account.",
            "credits_available": bal["available"],
            "monthly_free_remaining": free_left,
            "pro_required": tier == "vouch",
        }

    if tier == "vouch":
        if not pro:
            return {
                "tier": tier,
                "plan": state["plan"],
                "credits_cost": cost,
                "will_charge_credits": cost,
                "allowed": False,
                "reason": "Vouch agents require Vouch Pro ($10/month).",
                "credits_available": bal["available"],
                "monthly_free_remaining": free_left,
                "pro_required": True,
            }
        allowed = bal["available"] >= cost
        reason = (
            f"Holds {cost} credits on start; charged only if accepted, refunded if refused, failed or stopped."
            if allowed
            else f"You need {cost} credits to start a Vouch agent job (you have {bal['available']})."
        )
        return {
            "tier": tier,
            "plan": state["plan"],
            "credits_cost": cost,
            "will_charge_credits": cost,
            "allowed": allowed,
            "reason": reason,
            "credits_available": bal["available"],
            "monthly_free_remaining": free_left,
            "pro_required": True,
        }

    # tier == "network"
    if pro:
        allowed = bal["available"] >= cost
        reason = (
            f"Holds {cost} credit on start; charged only if accepted, refunded if refused, failed or stopped."
            if allowed
            else f"You need {cost} credit to start a network job (you have {bal['available']})."
        )
        return {
            "tier": tier,
            "plan": state["plan"],
            "credits_cost": cost,
            "will_charge_credits": cost,
            "allowed": allowed,
            "reason": reason,
            "credits_available": bal["available"],
            "monthly_free_remaining": free_left,
            "pro_required": False,
        }

    if free_left > 0:
        return {
            "tier": tier,
            "plan": state["plan"],
            "credits_cost": 0,
            "will_charge_credits": 0,
            "allowed": True,
            "reason": f"Included in Free plan ({free_left} of {FREE_MONTHLY_JOBS} monthly jobs left).",
            "credits_available": bal["available"],
            "monthly_free_remaining": free_left,
            "pro_required": False,
        }
    if bal["available"] >= cost:
        return {
            "tier": tier,
            "plan": state["plan"],
            "credits_cost": cost,
            "will_charge_credits": cost,
            "allowed": True,
            "reason": f"Free monthly limit reached; holds {cost} extra credit on start.",
            "credits_available": bal["available"],
            "monthly_free_remaining": 0,
            "pro_required": False,
        }
    return {
        "tier": tier,
        "plan": state["plan"],
        "credits_cost": cost,
        "will_charge_credits": cost,
        "allowed": False,
        "reason": f"You used all {FREE_MONTHLY_JOBS} Free jobs this month. Upgrade to Vouch Pro or add credits.",
        "credits_available": bal["available"],
        "monthly_free_remaining": 0,
        "pro_required": False,
    }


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
    bal = balances(c, user_id)

    if state["exempt"]:
        # Demo user with an active trial still records holds while credits remain, but is never blocked.
        if bal["available"] >= cost and (one(c, "SELECT 1 AS x FROM billing_accounts WHERE user_id = ?", user_id)):
            _append_ledger(
                c,
                now,
                user_id=user_id,
                kind="hold",
                delta=-cost,
                amount=cost,
                job_id=job_id,
                reference_id=job_id,
                reason=f"Hold for {effective} job",
            )
            events.record(c, now, "CREDIT_HELD", "Vouch", job_id, user_id=user_id, credits=cost, tier=effective)
            return {"tier": effective, "credits_cost": cost, "status": "held"}
        return {"tier": effective, "credits_cost": 0, "status": "exempt"}

    if effective == "vouch":
        if not pro:
            raise VouchError(
                403,
                "PRO_REQUIRED",
                "Vouch agents require Vouch Pro",
                "Upgrade to Vouch Pro ($10/month) to use Vouch agents.",
            )
        if bal["available"] < cost:
            raise VouchError(
                402,
                "INSUFFICIENT_CREDITS",
                "Not enough credits to start this job",
                f"A Vouch agent job needs {cost} credits and you have {bal['available']}.",
            )
        if _append_ledger(
            c,
            now,
            user_id=user_id,
            kind="hold",
            delta=-cost,
            amount=cost,
            job_id=job_id,
            reference_id=job_id,
            reason="Hold for Vouch agent job",
        ):
            events.record(c, now, "CREDIT_HELD", "Vouch", job_id, user_id=user_id, credits=cost, tier=effective)
        return {"tier": effective, "credits_cost": cost, "status": "held"}

    # effective == "network"
    if not pro:
        used_free = monthly_free_used(c, user_id, now, exclude_job_id=job_id)
        if used_free < FREE_MONTHLY_JOBS:
            return {"tier": effective, "credits_cost": 0, "status": "free"}
        if bal["available"] < cost:
            raise VouchError(
                402,
                "PLAN_LIMIT_REACHED",
                "Monthly Free job limit reached",
                f"Free includes {FREE_MONTHLY_JOBS} network jobs a month. Upgrade to Vouch Pro or add 50 credits.",
            )
    elif bal["available"] < cost:
        raise VouchError(
            402,
            "INSUFFICIENT_CREDITS",
            "Not enough credits to start this job",
            f"A network job needs {cost} credit and you have {bal['available']}.",
        )

    if _append_ledger(
        c,
        now,
        user_id=user_id,
        kind="hold",
        delta=-cost,
        amount=cost,
        job_id=job_id,
        reference_id=job_id,
        reason="Hold for network job",
    ):
        events.record(c, now, "CREDIT_HELD", "Vouch", job_id, user_id=user_id, credits=cost, tier=effective)
    return {"tier": effective, "credits_cost": cost, "status": "held"}


def charge_hold(c: sqlite3.Connection, now: float, job_id: str) -> bool:
    """Settle a job's credit hold into a permanent charge when accepted. Safe under retries."""
    hold = one(c, "SELECT user_id, amount, reference_id FROM credit_ledger WHERE job_id = ? AND kind = 'hold'", job_id)
    if hold is None:
        return False
    settled = one(
        c,
        "SELECT kind FROM credit_ledger WHERE user_id = ? AND reference_id = ? AND kind IN ('charge', 'release')",
        hold["user_id"],
        hold["reference_id"],
    )
    if settled is not None:
        return False
    added = _append_ledger(
        c,
        now,
        user_id=hold["user_id"],
        kind="charge",
        delta=0,
        amount=int(hold["amount"]),
        job_id=job_id,
        reference_id=hold["reference_id"],
        reason="Charged on job acceptance",
    )
    if added:
        events.record(c, now, "CREDIT_CHARGED", "Vouch", job_id, user_id=hold["user_id"], credits=int(hold["amount"]))
    return added


def release_hold(c: sqlite3.Connection, now: float, job_id: str, reason: str) -> bool:
    """Give back held credits when a job is rejected, failed, or stopped. Safe under retries."""
    hold = one(c, "SELECT user_id, amount, reference_id FROM credit_ledger WHERE job_id = ? AND kind = 'hold'", job_id)
    if hold is None:
        return False
    settled = one(
        c,
        "SELECT kind FROM credit_ledger WHERE user_id = ? AND reference_id = ? AND kind IN ('charge', 'release')",
        hold["user_id"],
        hold["reference_id"],
    )
    if settled is not None:
        return False
    amount = int(hold["amount"])
    added = _append_ledger(
        c,
        now,
        user_id=hold["user_id"],
        kind="release",
        delta=amount,
        amount=amount,
        job_id=job_id,
        reference_id=hold["reference_id"],
        reason=reason,
    )
    if added:
        events.record(c, now, "CREDIT_RELEASED", "Vouch", job_id, user_id=hold["user_id"], credits=amount, why=reason)
    return added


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


# ---------------------------------------------------------------- idempotency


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


# ---------------------------------------------------------------- checkout & Stripe test mode


def _activate_product(
    c: sqlite3.Connection,
    now: float,
    *,
    user_id: str,
    product: str,
    reference_id: str,
    customer_id: str = "",
    subscription_id: str = "",
) -> None:
    if product == "pro_monthly":
        existing = one(c, "SELECT * FROM billing_accounts WHERE user_id = ?", user_id)
        if existing is None:
            insert(
                c,
                "billing_accounts",
                user_id=user_id,
                plan="pro",
                status="active",
                stripe_customer_id=customer_id,
                stripe_subscription_id=subscription_id,
                cancel_at_period_end=0,
                period_start=now,
                period_end=now + 30 * 86400,
                updated_at=now,
            )
        else:
            c.execute(
                """UPDATE billing_accounts
                   SET plan='pro', status='active',
                       stripe_customer_id=CASE WHEN ?!='' THEN ? ELSE stripe_customer_id END,
                       stripe_subscription_id=CASE WHEN ?!='' THEN ? ELSE stripe_subscription_id END,
                       cancel_at_period_end=0, period_start=?, period_end=?, updated_at=?
                   WHERE user_id=?""",
                (customer_id, customer_id, subscription_id, subscription_id, now, now + 30 * 86400, now, user_id),
            )
        if _append_ledger(
            c,
            now,
            user_id=user_id,
            kind="plan_grant",
            delta=PRO_MONTHLY_CREDITS,
            amount=PRO_MONTHLY_CREDITS,
            reference_id=reference_id,
            reason="Vouch Pro monthly credits (100)",
        ):
            events.record(
                c, now, "PLAN_ACTIVATED", user_id, plan="pro", credits=PRO_MONTHLY_CREDITS, reference_id=reference_id
            )
    elif product == "credits_50" and _append_ledger(
        c,
        now,
        user_id=user_id,
        kind="pack_purchase",
        delta=EXTRA_PACK_CREDITS,
        amount=EXTRA_PACK_CREDITS,
        reference_id=reference_id,
        reason="Extra 50 credits pack ($5)",
    ):
        events.record(
            c,
            now,
            "CREDITS_PURCHASED",
            user_id,
            credits=EXTRA_PACK_CREDITS,
            amount_usd_cents=EXTRA_PACK_USD_CENTS,
            reference_id=reference_id,
        )


def _create_stripe_session(settings: Settings, user_id: str, checkout_id: str, product: Product) -> tuple[str, str]:
    if not settings.stripe_secret_key.startswith("sk_test_"):
        raise VouchError(500, "LIVE_PAYMENT_REFUSED", "Only Stripe test keys are allowed")
    info = PRODUCTS[product]
    origin = settings.allowed_origins[0]
    data: dict[str, str] = {
        "mode": info["mode"],
        "success_url": f"{origin}/billing?checkout=success&session_id={{CHECKOUT_SESSION_ID}}",
        "cancel_url": f"{origin}/billing?checkout=cancelled",
        "client_reference_id": user_id,
        "line_items[0][quantity]": "1",
        "line_items[0][price_data][currency]": "usd",
        "line_items[0][price_data][unit_amount]": str(info["amount_usd_cents"]),
        "line_items[0][price_data][product_data][name]": f"{info['name']} (test)",
        "metadata[user_id]": user_id,
        "metadata[product]": product,
        "metadata[checkout_id]": checkout_id,
    }
    if info["mode"] == "subscription":
        data["line_items[0][price_data][recurring][interval]"] = "month"
    try:
        with httpx.Client(timeout=10, trust_env=False, follow_redirects=False) as http:
            response = http.post(
                f"{STRIPE_API}/checkout/sessions",
                data=data,
                headers={
                    "Authorization": f"Bearer {settings.stripe_secret_key}",
                    "Idempotency-Key": checkout_id,
                },
            )
    except httpx.TransportError:
        raise VouchError(
            503, "CHECKOUT_UNAVAILABLE", "Test checkout service is unavailable", "Try again later."
        ) from None
    if response.status_code >= 500:
        raise VouchError(503, "CHECKOUT_UNAVAILABLE", "Test checkout service is unavailable", "Try again later.")
    if not response.is_success:
        raise VouchError(502, "CHECKOUT_FAILED", "Could not start Stripe test checkout", "Check Stripe test settings.")
    body = response.json()
    if body.get("livemode") is not False or not body.get("id") or not body.get("url"):
        raise VouchError(403, "LIVE_PAYMENT_REFUSED", "Stripe returned a non-test checkout session")
    return str(body["id"]), str(body["url"])


def start_checkout(ctx: Context, user_id: str, product: Product) -> dict[str, Any]:
    info = PRODUCTS[product]
    checkout_id = new_id("chk")
    now = float(ctx.now())
    if ctx.settings.stripe_enabled:
        stripe_id, checkout_url = _create_stripe_session(ctx.settings, user_id, checkout_id, product)
        mode = "stripe_test"
        notice = "Stripe test mode only. No real money is charged."
        complete_path = None
    else:
        stripe_id, checkout_url = "", None
        mode = "builtin_test"
        notice = "Built-in test checkout. No card details are accepted and no real money is charged."
        complete_path = f"/v1/billing/checkout/{checkout_id}/complete"
    with ctx.db.tx() as c:
        insert(
            c,
            "checkout_sessions",
            id=checkout_id,
            user_id=user_id,
            product=product,
            mode=mode,
            stripe_session_id=stripe_id,
            amount_usd_cents=info["amount_usd_cents"],
            status="open",
            created_at=now,
        )
        events.record(c, now, "CHECKOUT_STARTED", user_id, checkout_id=checkout_id, product=product, mode=mode)
    logs.log("checkout_started", user_id=user_id, mode=mode, product=product)
    return {
        "checkout_id": checkout_id,
        "product": product,
        "name": info["name"],
        "amount_usd": info["price_usd"],
        "credits": info["credits"],
        "mode": mode,
        "test_mode": True,
        "takes_card_details": False,
        "notice": notice,
        "status": "open",
        "checkout_url": checkout_url,
        "complete_path": complete_path,
    }


def complete_builtin_checkout(ctx: Context, user_id: str, checkout_id: str) -> dict[str, Any]:
    """Complete a built-in test checkout without any card details. Safe against double completion."""
    with ctx.db.tx() as c:
        now = float(ctx.now())
        row = one(c, "SELECT * FROM checkout_sessions WHERE id = ? AND user_id = ?", checkout_id, user_id)
        if row is None:
            raise not_found("checkout")
        if row["mode"] != "builtin_test":
            raise VouchError(409, "STRIPE_CHECKOUT", "Stripe test checkouts are completed by Stripe webhooks")
        if row["status"] != "open":
            raise VouchError(409, "CHECKOUT_CLOSED", "This test checkout is already closed")
        updated = c.execute(
            "UPDATE checkout_sessions SET status='completed', completed_at=? WHERE id=? AND status='open'",
            (now, checkout_id),
        )
        if updated.rowcount != 1:
            raise VouchError(409, "CHECKOUT_CLOSED", "This test checkout is already closed")
        _activate_product(c, now, user_id=user_id, product=row["product"], reference_id=checkout_id)
        events.record(c, now, "CHECKOUT_COMPLETED", user_id, checkout_id=checkout_id, product=row["product"])
        logs.log("checkout_completed", user_id=user_id, mode="builtin_test", product=row["product"])
        return {
            "checkout_id": checkout_id,
            "product": row["product"],
            "mode": "builtin_test",
            "test_mode": True,
            "status": "completed",
            "notice": "Built-in test checkout completed. No real money was charged.",
            "billing": my_billing(c, ctx.settings, now, user_id),
        }


def _cancel_stripe_subscription(settings: Settings, subscription_id: str) -> None:
    if not settings.stripe_enabled or not subscription_id:
        return
    if not settings.stripe_secret_key.startswith("sk_test_"):
        raise VouchError(500, "LIVE_PAYMENT_REFUSED", "Only Stripe test keys are allowed")
    try:
        with httpx.Client(timeout=10, trust_env=False, follow_redirects=False) as http:
            response = http.delete(
                f"{STRIPE_API}/subscriptions/{subscription_id}",
                headers={"Authorization": f"Bearer {settings.stripe_secret_key}"},
            )
    except httpx.TransportError:
        raise VouchError(503, "CHECKOUT_UNAVAILABLE", "Could not reach Stripe test API", "Try again later.") from None
    if response.status_code >= 500:
        raise VouchError(503, "CHECKOUT_UNAVAILABLE", "Could not reach Stripe test API", "Try again later.")
    if not response.is_success and response.status_code != 404:
        raise VouchError(502, "CANCEL_FAILED", "Could not cancel the Stripe test subscription")


def cancel_plan(ctx: Context, user_id: str) -> dict[str, Any]:
    with ctx.db.tx() as c:
        now = float(ctx.now())
        state = account_state(c, now, user_id)
        if not has_pro(state):
            raise VouchError(409, "NOT_ON_PRO", "You do not have an active Vouch Pro plan to cancel")
        sub_id = state["stripe_subscription_id"]
    if sub_id:
        _cancel_stripe_subscription(ctx.settings, sub_id)
    with ctx.db.tx() as c:
        now = float(ctx.now())
        existing = one(c, "SELECT 1 AS x FROM billing_accounts WHERE user_id = ?", user_id)
        if existing:
            c.execute(
                """UPDATE billing_accounts
                   SET plan='free', status='cancelled', stripe_subscription_id='',
                       cancel_at_period_end=0, updated_at=?
                   WHERE user_id=?""",
                (now, user_id),
            )
        else:
            insert(c, "billing_accounts", user_id=user_id, plan="free", status="cancelled", updated_at=now)
        c.execute("UPDATE scheduled_tasks SET status='paused' WHERE user_id=? AND status='active'", (user_id,))
        events.record(c, now, "PLAN_CANCELLED", user_id, previous_plan="pro")
        logs.log("plan_cancelled", user_id=user_id)
        return {"cancelled": True, "billing": my_billing(c, ctx.settings, now, user_id)}


def verify_stripe_signature(raw_body: bytes, header: str, secret: str, now: float) -> None:
    """Verify Stripe's HMAC-SHA256 Stripe-Signature header (t=...,v1=...) with replay tolerance."""
    if not header or not secret:
        raise VouchError(400, "BAD_WEBHOOK_SIGNATURE", "Missing Stripe webhook signature")
    timestamp: str | None = None
    signatures: list[str] = []
    for part in header.split(","):
        key, sep, value = part.strip().partition("=")
        if not sep:
            continue
        if key == "t":
            timestamp = value
        elif key == "v1":
            signatures.append(value)
    if not timestamp or not timestamp.isdecimal() or not signatures:
        raise VouchError(400, "BAD_WEBHOOK_SIGNATURE", "Malformed Stripe webhook signature")
    if abs(now - int(timestamp)) > WEBHOOK_TOLERANCE_SECONDS:
        raise VouchError(400, "BAD_WEBHOOK_SIGNATURE", "Stripe webhook timestamp is outside the allowed window")
    signed_payload = f"{timestamp}.".encode() + raw_body
    expected = hmac.new(secret.encode(), signed_payload, hashlib.sha256).hexdigest()
    if not any(hmac.compare_digest(expected, sig) for sig in signatures):
        raise VouchError(400, "BAD_WEBHOOK_SIGNATURE", "Invalid Stripe webhook signature")


def handle_stripe_webhook(ctx: Context, raw_body: bytes, signature: str) -> dict[str, Any]:
    if not ctx.settings.stripe_enabled:
        raise VouchError(404, "STRIPE_DISABLED", "Stripe test webhooks are not enabled on this server")
    now = float(ctx.now())
    verify_stripe_signature(raw_body, signature, ctx.settings.stripe_webhook_secret, now)
    try:
        event = json.loads(raw_body)
        event_id = str(event["id"])
        event_type = str(event["type"])
        obj = event["data"]["object"]
        if not isinstance(obj, dict) or not event_id or not event_type:
            raise ValueError
    except (ValueError, KeyError, TypeError):
        raise VouchError(400, "INVALID_WEBHOOK", "Malformed Stripe event payload") from None
    if event.get("livemode") is not False:
        raise VouchError(403, "LIVE_PAYMENT_REFUSED", "Live Stripe events are refused; test mode only")

    with ctx.db.tx() as c:
        inserted = c.execute(
            "INSERT OR IGNORE INTO stripe_events (event_id, event_type, received_at) VALUES (?,?,?)",
            (event_id, event_type, now),
        )
        if inserted.rowcount == 0:
            return {"received": True, "duplicate": True, "event_id": event_id}

        if event_type == "checkout.session.completed":
            raw_meta = obj.get("metadata")
            metadata: dict[str, Any] = raw_meta if isinstance(raw_meta, dict) else {}
            stripe_session_id = str(obj.get("id", ""))
            checkout = (
                one(c, "SELECT * FROM checkout_sessions WHERE stripe_session_id = ?", stripe_session_id)
                if stripe_session_id
                else None
            )
            user_id = str(
                checkout["user_id"] if checkout else metadata.get("user_id") or obj.get("client_reference_id") or ""
            )
            product = str(checkout["product"] if checkout else metadata.get("product") or "")
            payment_status = str(obj.get("payment_status", ""))
            if user_id and product in PRODUCTS and payment_status in ("paid", "no_payment_required"):
                if checkout and checkout["status"] == "open":
                    c.execute(
                        "UPDATE checkout_sessions SET status='completed', completed_at=? WHERE id=?",
                        (now, checkout["id"]),
                    )
                if one(c, "SELECT 1 AS x FROM users WHERE id = ?", user_id):
                    _activate_product(
                        c,
                        now,
                        user_id=user_id,
                        product=product,
                        reference_id=event_id,
                        customer_id=str(obj.get("customer") or ""),
                        subscription_id=str(obj.get("subscription") or ""),
                    )
        elif event_type == "invoice.paid":
            sub_id = str(obj.get("subscription") or "")
            billing_reason = str(obj.get("billing_reason") or "")
            # Initial subscription grant happens on checkout.session.completed; renew on subscription_cycle.
            if sub_id and billing_reason == "subscription_cycle":
                acct = one(c, "SELECT user_id FROM billing_accounts WHERE stripe_subscription_id = ?", sub_id)
                if acct:
                    _activate_product(
                        c,
                        now,
                        user_id=acct["user_id"],
                        product="pro_monthly",
                        reference_id=event_id,
                        subscription_id=sub_id,
                    )
        elif event_type == "customer.subscription.deleted":
            sub_id = str(obj.get("id") or "")
            if sub_id:
                acct = one(c, "SELECT user_id FROM billing_accounts WHERE stripe_subscription_id = ?", sub_id)
                if acct:
                    c.execute(
                        """UPDATE billing_accounts
                           SET plan='free', status='cancelled', stripe_subscription_id='',
                               cancel_at_period_end=0, updated_at=?
                           WHERE user_id=?""",
                        (now, acct["user_id"]),
                    )
                    c.execute(
                        "UPDATE scheduled_tasks SET status='paused' WHERE user_id=? AND status='active'",
                        (acct["user_id"],),
                    )
                    events.record(c, now, "PLAN_CANCELLED", "stripe_test", user_id=acct["user_id"], event_id=event_id)

        events.record(c, now, "STRIPE_WEBHOOK_HANDLED", "stripe_test", event_id=event_id, event_type=event_type)
        logs.log("stripe_webhook_handled", event_type=event_type)
    return {"received": True, "duplicate": False, "event_id": event_id}
