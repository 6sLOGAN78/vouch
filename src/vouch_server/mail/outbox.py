"""Queue only identifiers, keyed address fingerprints and fixed-purpose metadata."""

import hashlib
import hmac
import re
import secrets
from sqlite3 import Connection

from vouch_server.core.context import Context
from vouch_server.core.db import insert, one
from vouch_server.core.settings import SYSTEM_USER, Settings

LINKS = ("confirm", "reset")
OPTIONAL = ("job_needs_you", "job_finished", "weekly_summary")
DAY = 86400
WEEK = 7 * DAY


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def mac(settings: Settings, purpose: str, value: str) -> str:
    # A random outbox ID lets a retry reconstruct the same link without saving it.
    return hmac.digest(settings.secret_key.encode(), f"mail:{purpose}:{value}".encode(), "sha256").hex()


def address_hash(settings: Settings, email: str) -> str:
    return mac(settings, "address", email.strip().lower())


def _deliverable(email: str) -> bool:
    # Refuse display names, address lists and reserved example / demo domains.
    if not re.fullmatch(r"[a-z0-9_+'%.-]+@[a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,}", email, re.ASCII | re.I):
        return False
    domain = "." + email.lower().split("@")[1]
    return not domain.endswith(
        (".invalid", ".test", ".localhost", ".example", ".example.com", ".example.net", ".example.org")
    )


def recipient(c: Connection, settings: Settings, user_id: str, kind: str) -> str | None:
    if not settings.mail_enabled or not settings.secret_key or user_id in (SYSTEM_USER, "u_deleted"):
        return None
    user = one(
        c,
        """SELECT email,verified,password_hash!='' AS has_password FROM users
                    WHERE id=? AND NOT EXISTS(SELECT 1 FROM guest_sources WHERE user_id=users.id)""",
        user_id,
    )
    if not user or not _deliverable(user["email"]):
        return None
    if bool(user["verified"]) == (kind == "confirm") or (kind == "reset" and not user["has_password"]):
        return None
    if one(c, "SELECT 1 FROM mail_bounces WHERE address_hash=?", address_hash(settings, user["email"])):
        return None
    if kind in OPTIONAL and not one(c, "SELECT 1 FROM mail_preferences WHERE user_id=? AND kind=?", user_id, kind):
        return None
    return str(user["email"])


def preferences(c: Connection, user_id: str) -> dict[str, bool]:
    enabled = {r[0] for r in c.execute("SELECT kind FROM mail_preferences WHERE user_id=?", (user_id,))}
    return {kind: kind in enabled for kind in OPTIONAL}


def set_preferences(c: Connection, settings: Settings, user_id: str, choices: dict[str, bool]) -> None:
    for kind in OPTIONAL:
        if choices[kind]:
            token = mac(settings, kind, user_id)
            c.execute("INSERT OR IGNORE INTO mail_preferences VALUES(?,?,?)", (user_id, kind, digest(token)))
        else:
            c.execute("DELETE FROM mail_preferences WHERE user_id=? AND kind=?", (user_id, kind))


def queue(
    c: Connection,
    ctx: Context,
    user_id: str,
    kind: str,
    *,
    dedupe_key: str = "",
    job_id: str | None = None,
    weekly_count: int | None = None,
    reminder_id: str | None = None,
) -> None:
    settings = ctx.settings
    email = recipient(c, settings, user_id, kind)
    if not email:
        return
    if kind in ("job_needs_you", "job_finished") and not (
        job_id
        and re.fullmatch(r"job_[0-9a-f]{1,16}", job_id)
        and one(
            c, "SELECT 1 FROM jobs WHERE id=? AND requester_id=? AND is_test=0 AND parent_id IS NULL", job_id, user_id
        )
    ):
        return
    now = ctx.now()
    if kind in LINKS and one(
        c,
        """SELECT 1 FROM mail_outbox
            WHERE user_id=? AND kind=? AND created_at>? AND status='pending'""",
        user_id,
        kind,
        now - 60,
    ):
        return
    if dedupe_key and one(
        c, "SELECT 1 FROM mail_outbox WHERE user_id=? AND kind=? AND dedupe_key=?", user_id, kind, dedupe_key
    ):
        return
    mid = secrets.token_hex(16)
    insert(
        c,
        "mail_outbox",
        id=mid,
        user_id=user_id,
        kind=kind,
        address_hash=address_hash(settings, email),
        job_id=job_id,
        weekly_count=weekly_count,
        reminder_id=reminder_id,
        dedupe_key=dedupe_key or mid,
        token_hash=digest(mac(settings, kind, mid)) if kind in LINKS else None,
        created_at=now,
        next_attempt=now,
        expires_at=now + (1800 if kind == "reset" else DAY),
    )


def weekly_summary(ctx: Context) -> None:
    if not ctx.settings.mail_enabled:
        return
    now = ctx.now()
    week = str(int((now - 4 * DAY) // WEEK))  # Weeks start on Monday in UTC.
    with ctx.db.tx() as c:
        for user_id, total in c.execute(
            """SELECT p.user_id, count(j.id)
                FROM mail_preferences p LEFT JOIN jobs j ON j.requester_id=p.user_id
                AND j.is_test=0 AND j.parent_id IS NULL AND j.created_at>=? AND j.created_at<=?
                WHERE p.kind='weekly_summary' GROUP BY p.user_id""",
            (now - WEEK, now),
        ):
            queue(c, ctx, user_id, "weekly_summary", dedupe_key=week, weekly_count=total)
