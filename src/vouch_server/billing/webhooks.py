"""Verify Stripe test events and apply each event once in a single transaction."""

from __future__ import annotations

import hashlib
import hmac
import json
import sqlite3
from typing import Any

from vouch_server.core import events
from vouch_server.core.context import Context
from vouch_server.core.db import one
from vouch_server.core.errors import VouchError
from vouch_server.platform import logs

from .checkout import _activate_product
from .plans import PRODUCTS

WEBHOOK_TOLERANCE_SECONDS = 300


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


def _checkout_completed(c: sqlite3.Connection, now: float, event_id: str, obj: dict[str, Any]) -> None:
    raw_meta = obj.get("metadata")
    metadata: dict[str, Any] = raw_meta if isinstance(raw_meta, dict) else {}
    stripe_session_id = str(obj.get("id", ""))
    checkout = (
        one(c, "SELECT * FROM checkout_sessions WHERE stripe_session_id = ?", stripe_session_id)
        if stripe_session_id
        else None
    )
    user_id = str(checkout["user_id"] if checkout else metadata.get("user_id") or obj.get("client_reference_id") or "")
    product = str(checkout["product"] if checkout else metadata.get("product") or "")
    payment_status = str(obj.get("payment_status", ""))
    if not user_id or product not in PRODUCTS or payment_status not in ("paid", "no_payment_required"):
        return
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


def _invoice_paid(c: sqlite3.Connection, now: float, event_id: str, obj: dict[str, Any]) -> None:
    sub_id = str(obj.get("subscription") or "")
    billing_reason = str(obj.get("billing_reason") or "")
    # Checkout already grants the first month of credits.
    if not sub_id or billing_reason != "subscription_cycle":
        return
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


def _subscription_deleted(c: sqlite3.Connection, now: float, event_id: str, obj: dict[str, Any]) -> None:
    sub_id = str(obj.get("id") or "")
    if not sub_id:
        return
    acct = one(c, "SELECT user_id FROM billing_accounts WHERE stripe_subscription_id = ?", sub_id)
    if not acct:
        return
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
            _checkout_completed(c, now, event_id, obj)
        elif event_type == "invoice.paid":
            _invoice_paid(c, now, event_id, obj)
        elif event_type == "customer.subscription.deleted":
            _subscription_deleted(c, now, event_id, obj)

        events.record(c, now, "STRIPE_WEBHOOK_HANDLED", "stripe_test", event_id=event_id, event_type=event_type)
        logs.log("stripe_webhook_handled", event_type=event_type)
    return {"received": True, "duplicate": False, "event_id": event_id}
