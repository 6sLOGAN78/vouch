"""Scheduled and repeating tasks (Vouch Pro feature). Agents prepare work; nothing is ever auto-placed."""

from __future__ import annotations

import json
import sqlite3
from typing import Any, Literal

from vouch_server.billing import service as billing
from vouch_server.core import events
from vouch_server.core.context import Context, new_id
from vouch_server.core.db import dumps, insert, one, rows
from vouch_server.core.errors import VouchError, not_found
from vouch_server.jobs import service as jobs
from vouch_server.jobs.states import network_stopped, refuse_if_stopped
from vouch_server.jobs.types import task
from vouch_server.platform import logs

Cadence = Literal["once", "daily", "weekly"]
_STEP_SECONDS = {"daily": 86400.0, "weekly": 7 * 86400.0}
MAX_ACTIVE_SCHEDULES = 10


def _view(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "title": row["title"],
        "brief": json.loads(row["brief"]),
        "tier": row["tier"],
        "cadence": row["cadence"],
        "next_run_at": row["next_run_at"],
        "last_run_at": row["last_run_at"],
        "last_job_id": row["last_job_id"],
        "status": row["status"],
        "created_at": row["created_at"],
    }


def create(
    c: sqlite3.Connection,
    ctx: Context,
    user_id: str,
    *,
    title: str,
    brief: task.Brief,
    cadence: Cadence,
    next_run_at: float | None = None,
    tier: billing.Tier = "vouch",
    source_hash: str = "",
) -> dict[str, Any]:
    refuse_if_stopped(c, user_id)
    now = float(ctx.now())
    billing.require_pro(c, now, user_id, "Scheduled tasks")
    user = one(c, "SELECT email FROM users WHERE id = ?", user_id)
    if user and str(user["email"]).endswith("@guest.invalid"):
        stored = one(c, "SELECT source_hash FROM guest_sources WHERE user_id = ?", user_id)
        sources = sorted({s for s in (source_hash, stored["source_hash"] if stored else "") if s})
        if sources:
            marks = ",".join("?" * len(sources))
            active = one(
                c,
                f"""SELECT COUNT(*) AS n FROM scheduled_tasks WHERE status='active'
                    AND (user_id = ? OR user_id IN (
                        SELECT user_id FROM guest_sources WHERE source_hash IN ({marks})))""",  # noqa: S608
                user_id,
                *sources,
            )
        else:
            active = one(c, "SELECT COUNT(*) AS n FROM scheduled_tasks WHERE user_id=? AND status='active'", user_id)
    else:
        active = one(c, "SELECT COUNT(*) AS n FROM scheduled_tasks WHERE user_id=? AND status='active'", user_id)
    if active and int(active["n"]) >= MAX_ACTIVE_SCHEDULES:
        raise VouchError(429, "TOO_MANY_SCHEDULES", "You already have ten active scheduled tasks")
    when = float(next_run_at) if next_run_at is not None else now + 60.0
    if when < now - 60:
        raise VouchError(422, "INVALID_SCHEDULE", "Choose a start time that is not in the past")
    sched_id = new_id("sch")
    insert(
        c,
        "scheduled_tasks",
        id=sched_id,
        user_id=user_id,
        title=title.strip(),
        brief=dumps(brief.model_dump(mode="json")),
        tier=tier,
        cadence=cadence,
        next_run_at=when,
        status="active",
        created_at=now,
    )
    events.record(c, now, "SCHEDULE_CREATED", user_id, schedule_id=sched_id, cadence=cadence, tier=tier)
    logs.log("schedule_created", user_id=user_id, cadence=cadence)
    row = one(c, "SELECT * FROM scheduled_tasks WHERE id=?", sched_id)
    assert row is not None  # noqa: S101
    return _view(row)


def list_for_user(c: sqlite3.Connection, user_id: str) -> list[dict[str, Any]]:
    found = rows(c, "SELECT * FROM scheduled_tasks WHERE user_id=? ORDER BY created_at DESC", user_id)
    return [_view(r) for r in found]


def cancel(c: sqlite3.Connection, now: float, user_id: str, schedule_id: str) -> dict[str, Any]:
    row = one(c, "SELECT * FROM scheduled_tasks WHERE id=? AND user_id=?", schedule_id, user_id)
    if row is None:
        raise not_found("schedule")
    if row["status"] != "cancelled":
        c.execute("UPDATE scheduled_tasks SET status='cancelled' WHERE id=?", (schedule_id,))
        events.record(c, now, "SCHEDULE_CANCELLED", user_id, schedule_id=schedule_id)
    updated = one(c, "SELECT * FROM scheduled_tasks WHERE id=?", schedule_id)
    assert updated is not None  # noqa: S101
    return _view(updated)


def cancel_for_stop(c: sqlite3.Connection, now: float, by: str, user_id: str = "") -> int:
    open_items = rows(
        c,
        "SELECT id FROM scheduled_tasks WHERE status != 'cancelled' AND (?='' OR user_id=?)",
        user_id,
        user_id,
    )
    reason = "You stopped all your work" if user_id else "The whole network was stopped"
    for item in open_items:
        updated = c.execute(
            "UPDATE scheduled_tasks SET status='cancelled' WHERE id=? AND status != 'cancelled'",
            (item["id"],),
        )
        if updated.rowcount == 1:
            events.record(c, now, "SCHEDULE_CANCELLED", by, schedule_id=item["id"], why=reason)
    return len(open_items)


def _trigger(c: sqlite3.Connection, ctx: Context, row: dict[str, Any], source_hash: str = "") -> dict[str, Any]:
    from vouch_server.jobs import seats

    now = float(ctx.now())
    seats.check_open_job_limit(c, row["user_id"], source_hash)
    brief = task.Brief(**json.loads(row["brief"]))
    job = jobs.create(c, ctx, row["user_id"], brief, type_="task", tier=row["tier"], use_apps=True)
    if row["cadence"] == "once":
        c.execute(
            "UPDATE scheduled_tasks SET status='paused', last_run_at=?, last_job_id=? WHERE id=?",
            (now, job["id"], row["id"]),
        )
    else:
        step = _STEP_SECONDS[row["cadence"]]
        next_at = row["next_run_at"] + step
        while next_at <= now:
            next_at += step
        c.execute(
            "UPDATE scheduled_tasks SET last_run_at=?, last_job_id=?, next_run_at=? WHERE id=?",
            (now, job["id"], next_at, row["id"]),
        )
    events.record(c, now, "SCHEDULE_TRIGGERED", "Vouch", job["id"], schedule_id=row["id"])
    return job


def run_now(
    c: sqlite3.Connection, ctx: Context, user_id: str, schedule_id: str, *, source_hash: str = ""
) -> dict[str, Any]:
    refuse_if_stopped(c, user_id)
    now = float(ctx.now())
    billing.require_pro(c, now, user_id, "Scheduled tasks")
    row = one(c, "SELECT * FROM scheduled_tasks WHERE id=? AND user_id=?", schedule_id, user_id)
    if row is None:
        raise not_found("schedule")
    if row["status"] == "cancelled":
        raise VouchError(409, "SCHEDULE_CANCELLED", "This scheduled task has been cancelled")
    job = _trigger(c, ctx, row, source_hash)
    updated = one(c, "SELECT * FROM scheduled_tasks WHERE id=?", schedule_id)
    assert updated is not None  # noqa: S101
    return {"schedule": _view(updated), "job_id": job["id"]}


def run_due(c: sqlite3.Connection, ctx: Context) -> int:
    """Trigger any due active schedules during housekeeping. Respects Stop and Pro status."""
    if network_stopped(c):
        return 0
    now = float(ctx.now())
    due = rows(
        c,
        "SELECT * FROM scheduled_tasks WHERE status='active' AND next_run_at <= ? ORDER BY next_run_at LIMIT 10",
        now,
    )
    triggered = 0
    for row in due:
        if network_stopped(c, row["user_id"]):
            continue
        state = billing.account_state(c, now, row["user_id"])
        if not (billing.has_pro(state) or state["exempt"]):
            c.execute("UPDATE scheduled_tasks SET status='paused' WHERE id=?", (row["id"],))
            continue
        c.execute("SAVEPOINT run_sched")
        try:
            _trigger(c, ctx, row)
            triggered += 1
        except VouchError as e:
            c.execute("ROLLBACK TO run_sched")
            if e.code != "TOO_MANY_JOBS":
                c.execute("UPDATE scheduled_tasks SET status='paused' WHERE id=?", (row["id"],))
        c.execute("RELEASE run_sched")
    return triggered
