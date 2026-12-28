"""Private in-app notifications. Reprocessing an event preserves its read state."""

import sqlite3
from typing import Any

from vouch_server.core.context import Context, new_id
from vouch_server.core.db import rows
from vouch_server.mail import outbox


def notify(
    c: sqlite3.Connection,
    now: float,
    user_id: str,
    type: str,
    message: str,
    link: str,
    dedupe_key: str,
    needs_you: bool = False,
    *,
    ctx: Context | None = None,
    job_id: str | None = None,
) -> None:
    note_id = new_id("note")
    inserted = c.execute(
        """INSERT INTO notifications(id,user_id,type,message,link,dedupe_key,created_at,needs_you)
                 VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(user_id,dedupe_key) DO NOTHING""",
        (note_id, user_id, type, message, link, dedupe_key, now, needs_you),
    )
    if inserted.rowcount and ctx and job_id:
        kind = "job_needs_you" if needs_you else "job_finished"
        outbox.queue(c, ctx, user_id, kind, job_id=job_id, dedupe_key=note_id)


def finished(c: sqlite3.Connection, ctx: Context, job: dict[str, Any]) -> None:
    if not job["is_test"] and not job["parent_id"]:
        notify(
            c,
            ctx.now(),
            job["requester_id"],
            "job_finished",
            "Your job has finished.",
            f"/job/?id={job['id']}",
            f"finished:{job['id']}",
            ctx=ctx,
            job_id=job["id"],
        )


def inbox(c: sqlite3.Connection, user_id: str) -> dict[str, Any]:
    items = rows(
        c,
        """SELECT id,type,message,link,created_at,needs_you,read_at IS NOT NULL AS read
                    FROM notifications WHERE user_id=? ORDER BY needs_you DESC,created_at DESC,rowid DESC""",
        user_id,
    )
    for item in items:
        item["needs_you"] = bool(item["needs_you"])
        item["read"] = bool(item["read"])
    return {"unread": sum(not item["read"] for item in items), "notifications": items}


def mark_read(c: sqlite3.Connection, now: float, user_id: str, ids: list[str]) -> int:
    c.executemany(
        "UPDATE notifications SET read_at=? WHERE user_id=? AND id=? AND read_at IS NULL",
        [(now, user_id, i) for i in ids],
    )
    total: int = c.execute(
        "SELECT COUNT(*) FROM notifications WHERE user_id=? AND read_at IS NULL", (user_id,)
    ).fetchone()[0]
    return total
