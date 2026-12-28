"""Built-in and Stripe test checkouts, product activation and plan cancellation."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from typing import Any

import httpx

from vouch_server.core import events
from vouch_server.core.context import Context, new_id
from vouch_server.core.db import insert, one
from vouch_server.core.errors import VouchError, not_found
from vouch_server.core.settings import Settings
from vouch_server.platform import logs

from .accounts import account_state, has_pro, my_billing
from .credits import _append_ledger
from .plans import EXTRA_PACK_CREDITS, EXTRA_PACK_USD_CENTS, PRO_MONTHLY_CREDITS, PRODUCTS, Product

STRIPE_API = "https://api.stripe.com/v1"


def _start_pro_period(c: sqlite3.Connection, now: float, user_id: str, customer_id: str, subscription_id: str) -> None:
    existing = one(c, "SELECT * FROM billing_accounts WHERE user_id = ?", user_id)
    if existing is None:
        insert(
            c,
            "billing_accounts",
            user_id=user_id,
            plan="pro",
            status="active",
            stripe_customer_id=customer_id,
            stripe_subscription_id=subscription_id,
            cancel_at_period_end=0,
            period_start=now,
            period_end=now + 30 * 86400,
            updated_at=now,
        )
    else:
        c.execute(
            """UPDATE billing_accounts
                   SET plan='pro', status='active',
                       stripe_customer_id=CASE WHEN ?!='' THEN ? ELSE stripe_customer_id END,
                       stripe_subscription_id=CASE WHEN ?!='' THEN ? ELSE stripe_subscription_id END,
                       cancel_at_period_end=0, period_start=?, period_end=?, updated_at=?
                   WHERE user_id=?""",
            (customer_id, customer_id, subscription_id, subscription_id, now, now + 30 * 86400, now, user_id),
        )


def _activate_product(
    c: sqlite3.Connection,
    now: float,
    *,
    user_id: str,
    product: str,
    reference_id: str,
    customer_id: str = "",
    subscription_id: str = "",
) -> None:
    if product == "pro_monthly":
        _start_pro_period(c, now, user_id, customer_id, subscription_id)
        if _append_ledger(
            c,
            now,
            user_id=user_id,
            kind="plan_grant",
            delta=PRO_MONTHLY_CREDITS,
            amount=PRO_MONTHLY_CREDITS,
            reference_id=reference_id,
            reason="Vouch Pro monthly credits (100)",
        ):
            events.record(
                c, now, "PLAN_ACTIVATED", user_id, plan="pro", credits=PRO_MONTHLY_CREDITS, reference_id=reference_id
            )
    elif product == "credits_50" and _append_ledger(
        c,
        now,
        user_id=user_id,
        kind="pack_purchase",
        delta=EXTRA_PACK_CREDITS,
        amount=EXTRA_PACK_CREDITS,
        reference_id=reference_id,
        reason="Extra 50 credits pack ($5)",
    ):
        events.record(
            c,
            now,
            "CREDITS_PURCHASED",
            user_id,
            credits=EXTRA_PACK_CREDITS,
            amount_usd_cents=EXTRA_PACK_USD_CENTS,
            reference_id=reference_id,
        )


def _create_stripe_session(settings: Settings, user_id: str, checkout_id: str, product: Product) -> tuple[str, str]:
    if not settings.stripe_secret_key.startswith("sk_test_"):
        raise VouchError(500, "LIVE_PAYMENT_REFUSED", "Only Stripe test keys are allowed")
    info = PRODUCTS[product]
    origin = settings.allowed_origins[0]
    data: dict[str, str] = {
        "mode": info["mode"],
        "success_url": f"{origin}/billing?checkout=success&session_id={{CHECKOUT_SESSION_ID}}",
        "cancel_url": f"{origin}/billing?checkout=cancelled",
        "client_reference_id": user_id,
        "line_items[0][quantity]": "1",
        "line_items[0][price_data][currency]": "usd",
        "line_items[0][price_data][unit_amount]": str(info["amount_usd_cents"]),
        "line_items[0][price_data][product_data][name]": f"{info['name']} (test)",
        "metadata[user_id]": user_id,
        "metadata[product]": product,
        "metadata[checkout_id]": checkout_id,
    }
    if info["mode"] == "subscription":
        data["line_items[0][price_data][recurring][interval]"] = "month"
    try:
        with httpx.Client(timeout=10, trust_env=False, follow_redirects=False) as http:
            response = http.post(
                f"{STRIPE_API}/checkout/sessions",
                data=data,
                headers={
                    "Authorization": f"Bearer {settings.stripe_secret_key}",
                    "Idempotency-Key": checkout_id,
                },
            )
    except httpx.TransportError:
        raise VouchError(
            503, "CHECKOUT_UNAVAILABLE", "Test checkout service is unavailable", "Try again later."
        ) from None
    if response.status_code >= 500:
        raise VouchError(503, "CHECKOUT_UNAVAILABLE", "Test checkout service is unavailable", "Try again later.")
    if not response.is_success:
        raise VouchError(502, "CHECKOUT_FAILED", "Could not start Stripe test checkout", "Check Stripe test settings.")
    body = response.json()
    if body.get("livemode") is not False or not body.get("id") or not body.get("url"):
        raise VouchError(403, "LIVE_PAYMENT_REFUSED", "Stripe returned a non-test checkout session")
    return str(body["id"]), str(body["url"])


def start_checkout(
    ctx: Context,
    user_id: str,
    product: Product,
    *,
    create_session: Callable[[Settings, str, str, Product], tuple[str, str]],
) -> dict[str, Any]:
    info = PRODUCTS[product]
    checkout_id = new_id("chk")
    now = float(ctx.now())
    if ctx.settings.stripe_enabled:
        stripe_id, checkout_url = create_session(ctx.settings, user_id, checkout_id, product)
        mode = "stripe_test"
        notice = "Stripe test mode only. No real money is charged."
        complete_path = None
    else:
        stripe_id, checkout_url = "", None
        mode = "builtin_test"
        notice = "Built-in test checkout. No card details are accepted and no real money is charged."
        complete_path = f"/v1/billing/checkout/{checkout_id}/complete"
    with ctx.db.tx() as c:
        insert(
            c,
            "checkout_sessions",
            id=checkout_id,
            user_id=user_id,
            product=product,
            mode=mode,
            stripe_session_id=stripe_id,
            amount_usd_cents=info["amount_usd_cents"],
            status="open",
            created_at=now,
        )
        events.record(c, now, "CHECKOUT_STARTED", user_id, checkout_id=checkout_id, product=product, mode=mode)
    logs.log("checkout_started", user_id=user_id, mode=mode, product=product)
    return {
        "checkout_id": checkout_id,
        "product": product,
        "name": info["name"],
        "amount_usd": info["price_usd"],
        "credits": info["credits"],
        "mode": mode,
        "test_mode": True,
        "takes_card_details": False,
        "notice": notice,
        "status": "open",
        "checkout_url": checkout_url,
        "complete_path": complete_path,
    }


def complete_builtin_checkout(ctx: Context, user_id: str, checkout_id: str) -> dict[str, Any]:
    """Complete a built-in test checkout without any card details. Safe against double completion."""
    with ctx.db.tx() as c:
        now = float(ctx.now())
        row = one(c, "SELECT * FROM checkout_sessions WHERE id = ? AND user_id = ?", checkout_id, user_id)
        if row is None:
            raise not_found("checkout")
        if row["mode"] != "builtin_test":
            raise VouchError(409, "STRIPE_CHECKOUT", "Stripe test checkouts are completed by Stripe webhooks")
        if row["status"] != "open":
            raise VouchError(409, "CHECKOUT_CLOSED", "This test checkout is already closed")
        updated = c.execute(
            "UPDATE checkout_sessions SET status='completed', completed_at=? WHERE id=? AND status='open'",
            (now, checkout_id),
        )
        if updated.rowcount != 1:
            raise VouchError(409, "CHECKOUT_CLOSED", "This test checkout is already closed")
        _activate_product(c, now, user_id=user_id, product=row["product"], reference_id=checkout_id)
        events.record(c, now, "CHECKOUT_COMPLETED", user_id, checkout_id=checkout_id, product=row["product"])
        logs.log("checkout_completed", user_id=user_id, mode="builtin_test", product=row["product"])
        return {
            "checkout_id": checkout_id,
            "product": row["product"],
            "mode": "builtin_test",
            "test_mode": True,
            "status": "completed",
            "notice": "Built-in test checkout completed. No real money was charged.",
            "billing": my_billing(c, ctx.settings, now, user_id),
        }


def _cancel_stripe_subscription(settings: Settings, subscription_id: str) -> None:
    if not settings.stripe_enabled or not subscription_id:
        return
    if not settings.stripe_secret_key.startswith("sk_test_"):
        raise VouchError(500, "LIVE_PAYMENT_REFUSED", "Only Stripe test keys are allowed")
    try:
        with httpx.Client(timeout=10, trust_env=False, follow_redirects=False) as http:
            response = http.delete(
                f"{STRIPE_API}/subscriptions/{subscription_id}",
                headers={"Authorization": f"Bearer {settings.stripe_secret_key}"},
            )
    except httpx.TransportError:
        raise VouchError(503, "CHECKOUT_UNAVAILABLE", "Could not reach Stripe test API", "Try again later.") from None
    if response.status_code >= 500:
        raise VouchError(503, "CHECKOUT_UNAVAILABLE", "Could not reach Stripe test API", "Try again later.")
    if not response.is_success and response.status_code != 404:
        raise VouchError(502, "CANCEL_FAILED", "Could not cancel the Stripe test subscription")


def cancel_plan(ctx: Context, user_id: str, *, cancel_subscription: Callable[[Settings, str], None]) -> dict[str, Any]:
    with ctx.db.tx() as c:
        now = float(ctx.now())
        state = account_state(c, now, user_id)
        if not has_pro(state):
            raise VouchError(409, "NOT_ON_PRO", "You do not have an active Vouch Pro plan to cancel")
        sub_id = state["stripe_subscription_id"]
    if sub_id:
        cancel_subscription(ctx.settings, sub_id)
    with ctx.db.tx() as c:
        now = float(ctx.now())
        existing = one(c, "SELECT 1 AS x FROM billing_accounts WHERE user_id = ?", user_id)
        if existing:
            c.execute(
                """UPDATE billing_accounts
                   SET plan='free', status='cancelled', stripe_subscription_id='',
                       cancel_at_period_end=0, updated_at=?
                   WHERE user_id=?""",
                (now, user_id),
            )
        else:
            insert(c, "billing_accounts", user_id=user_id, plan="free", status="cancelled", updated_at=now)
        c.execute("UPDATE scheduled_tasks SET status='paused' WHERE user_id=? AND status='active'", (user_id,))
        events.record(c, now, "PLAN_CANCELLED", user_id, previous_plan="pro")
        logs.log("plan_cancelled", user_id=user_id)
        return {"cancelled": True, "billing": my_billing(c, ctx.settings, now, user_id)}
