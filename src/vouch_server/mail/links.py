"""One-use account links. Only hashes go into SQLite, including in the outbox."""

from vouch_server.accounts import service as accounts
from vouch_server.core import events
from vouch_server.core.context import Context
from vouch_server.core.db import one
from vouch_server.core.errors import VouchError
from vouch_server.mail import outbox
from vouch_server.platform import logs


def request_link(ctx: Context, kind: str, email: str) -> None:
    if not ctx.settings.mail_enabled:
        return
    with ctx.db.tx() as c:
        user = one(c, "SELECT id FROM users WHERE email=?", email.strip().lower())
        if user:
            outbox.queue(c, ctx, user["id"], kind)


def redeem(ctx: Context, kind: str, token: str, password: str = "") -> None:
    # Do the expensive password work outside the writer lock.
    password_hash = accounts.hash_password(password) if kind == "reset" else None
    with ctx.db.tx() as c:
        now = ctx.now()
        row = one(
            c,
            """SELECT user_id,address_hash FROM mail_outbox WHERE token_hash=? AND kind=?
                        AND first_attempt IS NOT NULL AND expires_at>?""",
            outbox.digest(token),
            kind,
            now,
        )
        email = outbox.recipient(c, ctx.settings, row["user_id"], kind) if row else None
        if not row or not email or row["address_hash"] != outbox.address_hash(ctx.settings, email):
            raise VouchError(400, "INVALID_MAIL_LINK", "This link is invalid or expired", "Request another link.")
        uid = row["user_id"]
        # Consume all outstanding links of this kind, including retries, in the same transaction.
        c.execute(
            """UPDATE mail_outbox SET token_hash=NULL,
                     status=CASE WHEN status='pending' THEN 'cancelled' ELSE status END
                     WHERE user_id=? AND kind=? AND token_hash IS NOT NULL""",
            (uid, kind),
        )
        if kind == "confirm":
            c.execute("UPDATE users SET verified=1 WHERE id=?", (uid,))
            events.record(c, now, "ADDRESS_CONFIRMED", uid)
        else:
            c.execute("UPDATE users SET password_hash=? WHERE id=?", (password_hash, uid))
            c.execute("DELETE FROM sessions WHERE user_id=?", (uid,))
            events.record(c, now, "PASSWORD_RESET", uid)
    logs.log("address_confirmed" if kind == "confirm" else "password_reset", user_id=uid)


def unsubscribe(ctx: Context, token: str) -> None:
    with ctx.db.tx() as c:
        removed = c.execute("DELETE FROM mail_preferences WHERE unsubscribe_hash=?", (outbox.digest(token),))
        if removed.rowcount:
            logs.log("mail_unsubscribed")
