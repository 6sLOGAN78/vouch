"""Reminders a person asks for, and one nudge for a job that has waited too long. They only ever reach that person."""

import sqlite3
from typing import Any

from vouch_server.core.context import Context, new_id
from vouch_server.core.db import insert, one, rows
from vouch_server.core.errors import VouchError, not_found
from vouch_server.mail import outbox
from vouch_server.platform.notifications import notify

MAX_WAITING = 50
LONGEST_WAIT = 366 * outbox.DAY
NUDGE_AFTER = 3600


def listing(c: sqlite3.Connection, ctx: Context, user_id: str) -> dict[str, Any]:
    return {
        # Guests, unconfirmed addresses and servers without email still get the note inside Vouch.
        "by_email": outbox.recipient(c, ctx.settings, user_id, "reminder") is not None,
        "reminders": rows(
            c,
            """SELECT id,text,job_id,due_at,sent_at FROM reminders WHERE user_id=?
               ORDER BY sent_at IS NOT NULL, CASE WHEN sent_at IS NULL THEN due_at ELSE -sent_at END LIMIT 100""",
            user_id,
        ),
    }


def create(
    c: sqlite3.Connection, ctx: Context, user_id: str, text: str, due_at: float, job_id: str | None
) -> dict[str, Any]:
    now = ctx.now()
    if not now < due_at <= now + LONGEST_WAIT:
        raise VouchError(422, "INVALID_REMINDER", "Choose a time in the next year", "The time must be in the future.")
    if job_id and not one(c, "SELECT 1 FROM jobs WHERE id=? AND requester_id=? AND is_test=0", job_id, user_id):
        raise not_found("job")
    waiting = c.execute("SELECT count(*) FROM reminders WHERE user_id=? AND sent_at IS NULL", (user_id,)).fetchone()[0]
    if waiting >= MAX_WAITING:
        raise VouchError(429, "TOO_MANY_REMINDERS", "You already have 50 reminders waiting", "Remove one first.")
    row = {"id": new_id("rem"), "text": text, "job_id": job_id, "due_at": due_at, "sent_at": None}
    insert(c, "reminders", user_id=user_id, created_at=now, **row)
    return row


def remove(c: sqlite3.Connection, user_id: str, reminder_id: str) -> None:
    if not c.execute("DELETE FROM reminders WHERE id=? AND user_id=?", (reminder_id, user_id)).rowcount:
        raise not_found("reminder")


def send_due(c: sqlite3.Connection, ctx: Context) -> None:
    now = ctx.now()
    due = rows(
        c,
        "SELECT id,user_id,text,job_id FROM reminders WHERE sent_at IS NULL AND due_at<=? ORDER BY due_at LIMIT 50",
        now,
    )
    for r in due:
        c.execute("UPDATE reminders SET sent_at=? WHERE id=?", (now, r["id"]))
        link = f"/job/?id={r['job_id']}" if r["job_id"] else "/reminders/"
        notify(c, now, r["user_id"], "reminder", f"Reminder: {r['text']}", link, f"reminder:{r['id']}")
        outbox.queue(c, ctx, r["user_id"], "reminder", dedupe_key=r["id"], reminder_id=r["id"], job_id=r["job_id"])
    # One nudge for each version of a job. Jobs older than a day are left alone.
    for job in rows(
        c,
        """SELECT id,requester_id,revision FROM jobs j WHERE state='AWAITING_HUMAN' AND is_test=0 AND parent_id IS NULL
           AND updated_at<=? AND updated_at>? AND NOT EXISTS(SELECT 1 FROM notifications n
               WHERE n.user_id=j.requester_id AND n.dedupe_key='waiting:'||j.id||':'||j.revision) LIMIT 50""",
        now - NUDGE_AFTER,
        now - outbox.DAY,
    ):
        notify(
            c,
            now,
            job["requester_id"],
            "job_waiting",
            "Reminder: a job is still waiting for your answer.",
            f"/job/?id={job['id']}",
            f"waiting:{job['id']}:{job['revision']}",
            needs_you=True,
            ctx=ctx,
            job_id=job["id"],
        )
