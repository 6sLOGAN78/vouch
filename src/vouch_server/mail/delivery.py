"""Deliver a bounded batch. Never hold the SQLite writer lock over the network."""

import html
from typing import Any

import httpx

from vouch_server.core.context import Context
from vouch_server.core.db import one, rows
from vouch_server.core.settings import Settings
from vouch_server.mail import outbox
from vouch_server.platform import logs

_RESEND = "https://api.resend.com/emails"
_TITLES = {
    "confirm": "Confirm your email address for Vouch",
    "reset": "Reset your Vouch password",
    "job_needs_you": "A Vouch job needs your attention",
    "job_finished": "A Vouch job has finished",
    "weekly_summary": "Your week on Vouch",
}
_MAX_ATTEMPTS = 3


def _message(settings: Settings, row: dict[str, Any], email: str) -> dict[str, Any]:
    origin = settings.allowed_origins[0]
    kind = row["kind"]
    title = _TITLES.get(kind) or f"Reminder: {row['reminder']}"
    headers = {}
    if kind in outbox.OPTIONAL:
        token = outbox.mac(settings, kind, row["user_id"])
        unsubscribe = origin + "/v1/mail/unsubscribe"
        headers = {
            "List-Unsubscribe": f"<{unsubscribe}?token={token}>",
            "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
        }
        if kind == "weekly_summary":
            count = row["weekly_count"]
            title += f" — {count} new {'job' if count == 1 else 'jobs'}"
            url = origin + "/jobs/"
        else:
            url = origin + "/job/?id=" + row["job_id"]
    elif kind == "reminder":
        url = origin + (f"/job/?id={row['job_id']}" if row["job_id"] else "/reminders/")
    else:
        token = outbox.mac(settings, kind, row["id"])
        url = f"{origin}/v1/auth/{kind}#{token}"
    text = f"{title}\n\n{url}"
    body = f'<p><a href="{html.escape(url)}">{html.escape(title)}</a></p>'
    if headers:
        link = f"{unsubscribe}#{token}"
        text += f"\n\nUnsubscribe: {link}"
        body += f'<p><a href="{html.escape(link)}">Unsubscribe</a></p>'
    return {"from": settings.mail_from, "to": [email], "subject": title, "text": text, "html": body, "headers": headers}


def _claim(ctx: Context, mid: str) -> dict[str, Any] | None:
    with ctx.db.tx() as c:
        now = ctx.now()
        row = one(
            c,
            """SELECT m.*,r.text AS reminder FROM mail_outbox m LEFT JOIN reminders r ON r.id=m.reminder_id
               WHERE m.id=? AND m.status='pending' AND m.next_attempt<=?""",
            mid,
            now,
        )
        if not row:
            return None
        user_id = row["user_id"]
        email = outbox.recipient(c, ctx.settings, user_id, row["kind"])
        if row["kind"] == "reminder" and row["reminder"] is None:
            email = None  # The person removed it. The row stays, because the daily limit counts it.
        if not email or row["expires_at"] <= now or outbox.address_hash(ctx.settings, email) != row["address_hash"]:
            c.execute("UPDATE mail_outbox SET status='cancelled',token_hash=NULL WHERE id=?", (mid,))
            return None
        if row["first_attempt"] is None:
            used = c.execute(
                "SELECT count(*) FROM mail_outbox WHERE user_id=? AND first_attempt>?", (user_id, now - outbox.DAY)
            ).fetchone()[0]
            if used >= ctx.settings.mail_daily_limit:
                c.execute("UPDATE mail_outbox SET status='cancelled',token_hash=NULL WHERE id=?", (mid,))
                return None
        if row["attempts"] >= _MAX_ATTEMPTS:
            c.execute("UPDATE mail_outbox SET status='failed' WHERE id=?", (mid,))
            return None
        # Reserve the budget once. If the worker dies, another can retry this ID in a minute.
        c.execute(
            """UPDATE mail_outbox SET first_attempt=coalesce(first_attempt,?), attempts=attempts+1,
                     next_attempt=? WHERE id=?""",
            (now, now + 60, mid),
        )
        return _message(ctx.settings, row, email)


def _send(client: httpx.Client, mid: str, message: dict[str, Any]) -> str:
    try:
        response = client.post(_RESEND, headers={"Idempotency-Key": "vouch/" + mid}, json=message)
    except httpx.TransportError:
        return "pending"
    if response.is_success:
        return "sent"
    if response.status_code in (408, 429) or response.status_code >= 500:
        return "pending"
    return "failed"


def deliver(ctx: Context) -> None:
    if not ctx.settings.mail_enabled:
        return
    with ctx.db.tx() as c:
        batch = rows(
            c,
            """SELECT id,attempts FROM mail_outbox WHERE status='pending' AND next_attempt<=?
                        ORDER BY next_attempt,rowid LIMIT 20""",
            ctx.now(),
        )
    if not batch:
        return
    headers = {"Authorization": "Bearer " + ctx.settings.resend_api_key}
    with httpx.Client(headers=headers, timeout=4, trust_env=False) as client:
        for item in batch:
            if ctx.shutting_down:
                return
            mid, attempt = item["id"], item["attempts"] + 1
            message = _claim(ctx, mid)
            if message is None:
                continue
            status = _send(client, mid, message)
            if status == "pending" and attempt >= _MAX_ATTEMPTS:
                status = "failed"
            if status != "sent":
                logs.log("mail_delivery_failed", "warning", attempt=attempt, retry=status == "pending")
            delay = 30 * 2 ** (attempt - 1) + int(mid[:2], 16) % 15
            with ctx.db.tx() as c:
                c.execute(
                    """UPDATE mail_outbox SET status=?,next_attempt=?
                            WHERE id=? AND status='pending' AND attempts=?""",
                    (status, ctx.now() + delay, mid, attempt),
                )
