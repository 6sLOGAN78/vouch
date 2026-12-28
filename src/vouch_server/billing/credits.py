"""Append-only credit ledger, balances and job hold settlement."""

from __future__ import annotations

import sqlite3
from typing import Any

from vouch_server.core import events
from vouch_server.core.context import new_id
from vouch_server.core.db import one

from .plans import Tier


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


def place_hold(
    c: sqlite3.Connection, now: float, user_id: str, job_id: str, tier: Tier, cost: int, *, exempt: bool
) -> None:
    reason = "Hold for Vouch agent job" if tier == "vouch" and not exempt else f"Hold for {tier} job"
    added = _append_ledger(
        c,
        now,
        user_id=user_id,
        kind="hold",
        delta=-cost,
        amount=cost,
        job_id=job_id,
        reference_id=job_id,
        reason=reason,
    )
    # Exempt accounts record each qualifying attempt, even if the hold already exists.
    if added or exempt:
        events.record(c, now, "CREDIT_HELD", "Vouch", job_id, user_id=user_id, credits=cost, tier=tier)


def _open_hold(c: sqlite3.Connection, job_id: str) -> dict[str, Any] | None:
    hold = one(c, "SELECT user_id, amount, reference_id FROM credit_ledger WHERE job_id = ? AND kind = 'hold'", job_id)
    if hold is None:
        return None
    settled = one(
        c,
        "SELECT kind FROM credit_ledger WHERE user_id = ? AND reference_id = ? AND kind IN ('charge', 'release')",
        hold["user_id"],
        hold["reference_id"],
    )
    return hold if settled is None else None


def charge_hold(c: sqlite3.Connection, now: float, job_id: str) -> bool:
    """Settle a job's credit hold into a permanent charge when accepted. Safe under retries."""
    hold = _open_hold(c, job_id)
    if hold is None:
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
    hold = _open_hold(c, job_id)
    if hold is None:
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
