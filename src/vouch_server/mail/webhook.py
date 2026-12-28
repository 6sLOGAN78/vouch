"""Verify Resend's Svix signature over the original bytes before decoding anything."""

import base64
import hmac
import json

from vouch_server.core.context import Context
from vouch_server.core.errors import VouchError
from vouch_server.mail.outbox import address_hash


def receive(ctx: Context, body: bytes, message_id: str, timestamp: str, signatures: str) -> None:
    secret = ctx.settings.resend_webhook_secret
    if not ctx.settings.mail_enabled or not secret:
        raise VouchError(503, "MAIL_WEBHOOK_DISABLED", "Mail webhooks are disabled")
    invalid = VouchError(400, "INVALID_MAIL_WEBHOOK", "Invalid mail webhook")
    if not (message_id and timestamp.isdecimal() and len(timestamp) <= 12 and abs(ctx.now() - int(timestamp)) <= 300):
        raise invalid
    signed = f"{message_id}.{timestamp}.".encode() + body
    key = base64.b64decode(secret.removeprefix("whsec_"), validate=True)
    expected = b"v1," + base64.b64encode(hmac.digest(key, signed, "sha256"))
    if not any(hmac.compare_digest(value, expected) for value in signatures.encode().split()):
        raise invalid
    try:
        event = json.loads(body)
        if event["type"] != "email.bounced":
            return
        addresses = event["data"]["to"]
        if not isinstance(addresses, list) or not addresses or not all(isinstance(a, str) for a in addresses):
            raise invalid
    except (KeyError, TypeError, ValueError, RecursionError):
        raise invalid from None
    with ctx.db.tx() as c:
        for email in addresses:
            fingerprint = address_hash(ctx.settings, email)
            c.execute("INSERT OR IGNORE INTO mail_bounces VALUES(?)", (fingerprint,))
            c.execute(
                """UPDATE mail_outbox SET status='cancelled',token_hash=NULL
                        WHERE address_hash=? AND status='pending'""",
                (fingerprint,),
            )
