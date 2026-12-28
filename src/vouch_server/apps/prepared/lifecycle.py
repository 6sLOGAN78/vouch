"""Expiry, cancellation, and query operations for prepared sandbox actions."""

from __future__ import annotations

import sqlite3
from typing import Any

from vouch_server.apps.base import Data
from vouch_server.apps.prepared.snapshot import to_view
from vouch_server.core import events
from vouch_server.core.context import Context
from vouch_server.core.db import one, rows
from vouch_server.core.errors import VouchError, not_found
from vouch_server.platform import logs


def expire_due(c: sqlite3.Connection, now: float, user_id: str | None = None) -> int:
    sql = "SELECT id, user_id, job_id FROM prepared_actions WHERE state='prepared' AND expires_at<=?"
    args: tuple[Any, ...] = (now,)
    if user_id is not None:
        sql += " AND user_id=?"
        args = (now, user_id)
    due = rows(c, sql, *args)
    for item in due:
        updated = c.execute(
            "UPDATE prepared_actions SET state='expired' WHERE id=? AND state='prepared'",
            (item["id"],),
        )
        if updated.rowcount == 1:
            events.record(c, now, "PREPARED_ACTION_EXPIRED", "Vouch", item["job_id"], prepared_action_id=item["id"])
    return len(due)


def cancel_for_job(c: sqlite3.Connection, now: float, job_id: str, reason: str = "Job ended") -> int:
    open_items = rows(c, "SELECT id FROM prepared_actions WHERE job_id=? AND state='prepared'", job_id)
    for item in open_items:
        updated = c.execute(
            "UPDATE prepared_actions SET state='cancelled', cancelled_at=? WHERE id=? AND state='prepared'",
            (now, item["id"]),
        )
        if updated.rowcount == 1:
            events.record(
                c, now, "PREPARED_ACTION_CANCELLED", "Vouch", job_id, prepared_action_id=item["id"], why=reason
            )
    return len(open_items)


def cancel_for_stop(c: sqlite3.Connection, now: float, by: str, user_id: str = "") -> int:
    open_items = rows(
        c,
        "SELECT id, job_id FROM prepared_actions WHERE state='prepared' AND (?='' OR user_id=?)",
        user_id,
        user_id,
    )
    reason = "You stopped all your work" if user_id else "The whole network was stopped"
    for item in open_items:
        updated = c.execute(
            "UPDATE prepared_actions SET state='cancelled', cancelled_at=? WHERE id=? AND state='prepared'",
            (now, item["id"]),
        )
        if updated.rowcount == 1:
            events.record(
                c, now, "PREPARED_ACTION_CANCELLED", by, item["job_id"], prepared_action_id=item["id"], why=reason
            )
    return len(open_items)


def cancel_for_app(c: sqlite3.Connection, now: float, user_id: str, app: str) -> int:
    open_items = rows(
        c,
        "SELECT id, job_id FROM prepared_actions WHERE user_id=? AND app=? AND state='prepared'",
        user_id,
        app,
    )
    for item in open_items:
        updated = c.execute(
            "UPDATE prepared_actions SET state='cancelled', cancelled_at=? WHERE id=? AND state='prepared'",
            (now, item["id"]),
        )
        if updated.rowcount == 1:
            events.record(
                c,
                now,
                "PREPARED_ACTION_CANCELLED",
                user_id,
                item["job_id"],
                prepared_action_id=item["id"],
                why="App disconnected",
            )
    return len(open_items)


def list_for_user(ctx: Context, user_id: str, job_id: str | None = None) -> list[Data]:
    with ctx.db.tx() as c:
        if job_id is not None and not one(c, "SELECT id FROM jobs WHERE id=? AND requester_id=?", job_id, user_id):
            raise not_found("job")
        expire_due(c, float(ctx.now()), user_id)
        found = rows(
            c,
            """SELECT * FROM prepared_actions WHERE user_id=?
               AND (? IS NULL OR job_id=?) ORDER BY created_at DESC, rowid DESC""",
            user_id,
            job_id,
            job_id,
        )
        return [to_view(r) for r in found]


def list_for_job(c: sqlite3.Connection, job_id: str, now: float | None = None) -> list[Data]:
    if now is not None:
        expire_due(c, now)
    found = rows(c, "SELECT * FROM prepared_actions WHERE job_id=? ORDER BY created_at ASC, rowid ASC", job_id)
    return [to_view(r) for r in found]


def get_one(ctx: Context, user_id: str, prepared_id: str) -> Data:
    with ctx.db.tx() as c:
        expire_due(c, float(ctx.now()), user_id)
        row = one(c, "SELECT * FROM prepared_actions WHERE id=? AND user_id=?", prepared_id, user_id)
        if row is None:
            raise not_found("prepared action")
        return to_view(row)


def cancel(ctx: Context, user_id: str, prepared_id: str) -> Data:
    with ctx.db.tx() as c:
        now = float(ctx.now())
        row = one(c, "SELECT * FROM prepared_actions WHERE id=? AND user_id=?", prepared_id, user_id)
        if row is None:
            raise not_found("prepared action")
        if row["state"] == "prepared" and row["expires_at"] <= now:
            c.execute("UPDATE prepared_actions SET state='expired' WHERE id=?", (prepared_id,))
            events.record(c, now, "PREPARED_ACTION_EXPIRED", "Vouch", row["job_id"], prepared_action_id=prepared_id)
            raise VouchError(409, "PREPARED_ACTION_EXPIRED", "This prepared action has expired")
        if row["state"] != "prepared":
            raise VouchError(409, "PREPARED_ACTION_CLOSED", "This prepared action is no longer open")
        c.execute(
            "UPDATE prepared_actions SET state='cancelled', cancelled_at=? WHERE id=? AND state='prepared'",
            (now, prepared_id),
        )
        events.record(c, now, "PREPARED_ACTION_CANCELLED", user_id, row["job_id"], prepared_action_id=prepared_id)
        logs.log("prepared_action_cancelled", job_id=row["job_id"], app=row["app"], action=row["action"])
        final = one(c, "SELECT * FROM prepared_actions WHERE id=?", prepared_id)
        assert final is not None  # noqa: S101
        return to_view(final)
