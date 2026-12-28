"""Pricing, append-only credit ledger, Stripe test checkout/webhooks, built-in test checkout, guest trial, schedules."""

from __future__ import annotations

import hashlib
import hmac
import json
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from tests import scripted
from tests.api.scripted_vouch import build_vouch_agent
from tests.api.test_network import new_agent
from vouch_host.trusted import deploy_vouch_agents
from vouch_network import Agent
from vouch_server.api.app import tidy
from vouch_server.billing import service as billing
from vouch_server.core import events
from vouch_server.core.context import Context
from vouch_server.core.db import one
from vouch_server.core.settings import BadSetup, Settings
from vouch_server.jobs.types.examples import EXAMPLES, VOUCH_EXAMPLES
from vouch_server.platform import logs

ORIGIN = "http://127.0.0.1:8000"


def _fresh_user(web: TestClient, email: str, address: str = "127.0.0.50") -> TestClient:
    """A brand-new unverified user (not a demo/test fixture) who starts on the Free plan."""
    client = TestClient(web.app, base_url=ORIGIN, headers={"Origin": ORIGIN}, client=(address, 1234))
    client.post("/v1/auth/signup", json={"email": email, "password": "a long test password"}).raise_for_status()
    return client


def _stripe_sig(raw: bytes, secret: str, ts: int) -> str:
    sig = hmac.new(secret.encode(), f"{ts}.".encode() + raw, hashlib.sha256).hexdigest()
    return f"t={ts},v1={sig}"


def _work_crew(web: TestClient, sign_in: Any, tmp_path: Path, clock: Any) -> list[Agent]:
    """Three outside-owner agents for work.do / work.break / work.judge."""
    out: list[Agent] = []
    for owner, skill, fn in (
        ("make-co", "work.do", lambda job: scripted.good_work(job.brief)),
        ("brk-co", "work.break", lambda job: scripted.honest_breaker(job.input["cards"])),
        ("jdg-co", "work.judge", lambda job: scripted.honest_judge(job.input["cards"])),
    ):
        token = sign_in(owner).post("/v1/owners", json={"name": owner}).raise_for_status().json()["token"]
        agent = Agent(
            f"{owner}/worker",
            skills=[skill],
            permissions=["job.accept", "input.synthetic", "input.public", "job.create", "apps.read", "apps.propose"],
            max_jobs=10,
            owner_token=token,
            key_file=tmp_path / f"{owner}.key",
            http=TestClient(web.app, base_url=ORIGIN),
            clock=clock,
        )
        agent.job(skill)(fn)
        agent.register()
        out.append(agent)
    for _ in range(4):
        for a in out:
            a.step()
    return out


def test_real_payment_keys_refused_at_startup_and_redacted_in_logs(capsys: pytest.CaptureFixture[str]) -> None:
    for bad in ("sk_live_real123456", "rk_live_real123456", "rk_test_real123456", "not_a_key", "sk_test_"):
        with pytest.raises(BadSetup, match="sk_test_"):
            Settings(stripe_secret_key=bad, stripe_webhook_secret="whsec_valid12345").check()
    with pytest.raises(BadSetup, match="pk_test_"):
        Settings(stripe_publishable_key="pk_live_real123456").check()
    with pytest.raises(BadSetup, match="whsec_"):
        Settings(stripe_secret_key="sk_test_valid12345", stripe_webhook_secret="bad_secret").check()
    with pytest.raises(BadSetup, match="together"):
        Settings(stripe_secret_key="sk_test_valid12345").check()
    with pytest.raises(BadSetup, match="together"):
        Settings(stripe_webhook_secret="whsec_valid12345").check()

    good = Settings(
        stripe_secret_key="sk_test_valid12345",
        stripe_webhook_secret="whsec_valid12345",
        stripe_publishable_key="pk_test_valid12345",
    ).check()
    assert good.stripe_enabled is True

    # Ensure Stripe keys & webhook secrets are never written into structured logs.
    secrets_list = ["sk_test_fakekey123456", "sk_live_fakekey123456", "pk_test_fakekey123456", "whsec_fakewhsec123456"]
    logs.configure("INFO")
    logs.log("billing_check", note=" ".join(secrets_list))
    out = capsys.readouterr().out
    assert all(s not in out for s in secrets_list)


def test_plans_and_pre_start_price_shown_in_json(web: TestClient) -> None:
    plans = web.get("/v1/billing/plans").raise_for_status().json()
    assert plans["test_mode"] is True and plans["checkout_mode"] == "builtin_test"
    assert plans["credit_costs"] == {"network": 1, "vouch": 3}
    by_id = {p["id"]: p for p in plans["plans"]}
    assert by_id["free"]["monthly_jobs"] == 3 and by_id["free"]["price_usd"] == 0
    assert by_id["pro"]["price_usd"] == 10 and by_id["pro"]["monthly_credits"] == 100
    assert plans["credit_packs"][0] == {"id": "credits_50", "name": "Extra 50 credits", "price_usd": 5, "credits": 50}

    meta = web.get("/v1/meta").raise_for_status().json()
    assert meta["pricing"]["pro_monthly_usd"] == 10
    assert meta["pricing"]["vouch_job_credits"] == 3
    assert [e["apps"] for e in meta["vouch_examples"]] == [["swiggy"], ["calendar"]]  # only what is recorded

    maya = _fresh_user(web, "maya@vouch.test", "127.0.0.51")
    me = maya.get("/v1/billing/me").raise_for_status().json()
    assert me["plan"] == "free" and me["monthly_free_jobs_limit"] == 3 and me["monthly_free_jobs_remaining"] == 3
    assert me["can_use_vouch_agents"] is False and me["can_schedule_tasks"] is False
    assert me["job_prices"] == {"network": 1, "vouch": 3}

    q_net = maya.get("/v1/billing/quote?tier=network").raise_for_status().json()
    assert q_net["allowed"] is True and q_net["credits_cost"] == 0 and q_net["monthly_free_remaining"] == 3
    q_vouch = maya.get("/v1/billing/quote?tier=vouch").raise_for_status().json()
    assert q_vouch["allowed"] is False and q_vouch["credits_cost"] == 3 and q_vouch["pro_required"] is True


def test_free_plan_three_job_limit_and_refund_on_stop(
    web: TestClient, sign_in: Any, tmp_path: Path, clock: Any
) -> None:
    _work_crew(web, sign_in, tmp_path, clock)
    maya = _fresh_user(web, "free-user@vouch.test", "127.0.0.52")
    brief = EXAMPLES[0].model_dump(mode="json")

    # Vouch tier and scheduled tasks are blocked on Free.
    assert maya.post("/v1/work", json={"brief": brief, "tier": "vouch"}).json()["code"] == "PRO_REQUIRED"
    assert (
        maya.post("/v1/schedules", json={"title": "Weekly check", "brief": brief, "cadence": "weekly"}).json()["code"]
        == "PRO_REQUIRED"
    )

    started = []
    for _ in range(3):
        r = maya.post("/v1/work", json={"brief": brief})
        assert r.status_code == 201, r.text
        started.append(r.json()["id"])

    fourth = maya.post("/v1/work", json={"brief": brief})
    assert (fourth.status_code, fourth.json()["code"]) == (402, "PLAN_LIMIT_REACHED")

    # Stopping a Free job gives back its monthly slot immediately.
    maya.post(f"/v1/jobs/{started[0]}/stop").raise_for_status()
    assert maya.get("/v1/billing/me").json()["monthly_free_jobs_remaining"] == 1
    assert maya.post("/v1/work", json={"brief": brief}).status_code == 201


def test_builtin_checkout_ledger_hold_charge_release_and_append_only_immutability(
    web: TestClient, sign_in: Any, tmp_path: Path, clock: Any, ctx: Context
) -> None:
    crew = _work_crew(web, sign_in, tmp_path, clock)
    vouch_ids = deploy_vouch_agents(ctx)
    vouch_agents = []
    for aid in vouch_ids.values():
        profile = json.loads((tmp_path / "hosted" / f"{aid}.json").read_text())
        vouch_agents.append(build_vouch_agent(profile, http=TestClient(web.app, base_url=ORIGIN), clock=clock))
    for _ in range(4):
        for va in vouch_agents:
            va.step()

    maya = _fresh_user(web, "pro-user@vouch.test", "127.0.0.53")

    # Built-in test checkout refuses card details.
    bad_card = maya.post("/v1/billing/checkout", json={"product": "pro_monthly", "card_number": "4242"})
    assert bad_card.status_code == 422

    # Start & complete built-in test checkout for Vouch Pro ($10 -> 100 credits).
    chk = maya.post("/v1/billing/checkout", json={"product": "pro_monthly"}).raise_for_status().json()
    assert chk["mode"] == "builtin_test" and chk["test_mode"] is True and chk["takes_card_details"] is False
    assert "test" in chk["notice"].lower()
    done = maya.post(chk["complete_path"]).raise_for_status().json()
    assert done["status"] == "completed" and done["billing"]["plan"] == "pro"
    assert done["billing"]["credits_available"] == 100
    # Completing twice is refused and never double-credits.
    assert maya.post(chk["complete_path"]).json()["code"] == "CHECKOUT_CLOSED"
    assert maya.get("/v1/billing/me").json()["credits_available"] == 100

    # Buy extra 50 credits ($5).
    pack = maya.post("/v1/billing/checkout", json={"product": "credits_50"}).raise_for_status().json()
    maya.post(pack["complete_path"]).raise_for_status()
    assert maya.get("/v1/billing/me").json()["credits_available"] == 150

    brief = EXAMPLES[0].model_dump(mode="json")

    # 1. Network job: hold 1 on start, charge 1 on accept.
    j_net = maya.post("/v1/work", json={"brief": brief, "tier": "network"}).raise_for_status().json()
    assert j_net["billing"] == {"tier": "network", "credits_cost": 1, "status": "held"}
    assert maya.get("/v1/billing/me").json()["credits_available"] == 149
    assert maya.get("/v1/billing/me").json()["credits_held"] == 1
    for _ in range(4):
        for a in crew:
            a.step()
    accepted = maya.post(f"/v1/jobs/{j_net['id']}/accept").raise_for_status().json()
    assert accepted["billing"] == {"tier": "network", "credits_cost": 1, "status": "charged"}
    assert maya.get("/v1/billing/me").json()["credits_available"] == 149
    assert maya.get("/v1/billing/me").json()["credits_held"] == 0
    assert maya.get("/v1/billing/me").json()["credits_spent"] == 1

    # 2. Vouch agent job: hold 3 on start, release 3 on reject.
    j_vouch = maya.post("/v1/work", json={"brief": brief, "tier": "vouch"}).raise_for_status().json()
    assert j_vouch["billing"] == {"tier": "vouch", "credits_cost": 3, "status": "held"}
    assert maya.get("/v1/billing/me").json()["credits_available"] == 146
    for _ in range(4):
        for a in [*vouch_agents, *crew]:
            a.step()
    rejected = maya.post(f"/v1/jobs/{j_vouch['id']}/reject").raise_for_status().json()
    assert rejected["billing"] == {"tier": "vouch", "credits_cost": 3, "status": "released"}
    assert maya.get("/v1/billing/me").json()["credits_available"] == 149

    # 3. Vouch agent job stopped -> release 3.
    j_stop = maya.post("/v1/work", json={"brief": brief, "tier": "vouch"}).raise_for_status().json()
    assert maya.get("/v1/billing/me").json()["credits_available"] == 146
    stopped = maya.post(f"/v1/jobs/{j_stop['id']}/stop").raise_for_status().json()
    assert stopped["billing"] == {"tier": "vouch", "credits_cost": 3, "status": "released"}
    assert maya.get("/v1/billing/me").json()["credits_available"] == 149

    # 4. Vouch agent job fails immediately when no Vouch agent is online -> release 3 in same tx.
    clock.now += 30
    j_fail = maya.post("/v1/work", json={"brief": brief, "tier": "vouch"}).raise_for_status().json()
    assert j_fail["state"] == "FAILED"
    assert j_fail["billing"] == {"tier": "vouch", "credits_cost": 3, "status": "released"}
    assert maya.get("/v1/billing/me").json()["credits_available"] == 149

    # 5. Ledger route returns full append-only history, and DB triggers physically block UPDATE / DELETE.
    ledger = maya.get("/v1/billing/ledger").raise_for_status().json()
    kinds = {e["kind"] for e in ledger["entries"]}
    assert {"plan_grant", "pack_purchase", "hold", "charge", "release"} <= kinds
    with ctx.db.tx() as c:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            c.execute("UPDATE credit_ledger SET delta = 999")
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            c.execute("DELETE FROM credit_ledger")
        assert events.chain_is_intact(c)

    # 6. Cancel Pro reverts to free and cannot be cancelled twice.
    cancelled = maya.post("/v1/billing/cancel").raise_for_status().json()
    assert cancelled["cancelled"] is True and cancelled["billing"]["plan"] == "free"
    assert maya.post("/v1/billing/cancel").json()["code"] == "NOT_ON_PRO"


def test_no_double_charge_under_retries_and_concurrent_requests(
    web: TestClient, sign_in: Any, tmp_path: Path, clock: Any, ctx: Context
) -> None:
    _work_crew(web, sign_in, tmp_path, clock)
    vouch_ids = deploy_vouch_agents(ctx)
    vouch_agents = []
    for aid in vouch_ids.values():
        profile = json.loads((tmp_path / "hosted" / f"{aid}.json").read_text())
        vouch_agents.append(build_vouch_agent(profile, http=TestClient(web.app, base_url=ORIGIN), clock=clock))
    for _ in range(4):
        for va in vouch_agents:
            va.step()

    maya = _fresh_user(web, "race-user@vouch.test", "127.0.0.54")
    chk = maya.post("/v1/billing/checkout", json={"product": "pro_monthly"}).raise_for_status().json()
    maya.post(chk["complete_path"]).raise_for_status()
    me = maya.get("/v1/auth/me").json()
    # Adjust balance down to exactly 3 credits via an append-only adjustment so only ONE Vouch job fits.
    with ctx.db.tx() as c:
        billing._append_ledger(
            c,
            clock(),
            user_id=me["id"],
            kind="adjustment",
            delta=-97,
            amount=97,
            reference_id="test_trim",
            reason="Set balance to 3 for concurrency test",
        )
    assert maya.get("/v1/billing/me").json()["credits_available"] == 3

    brief = EXAMPLES[0].model_dump(mode="json")

    # 1. Retry with same Idempotency-Key returns the exact same job and holds only once.
    r1 = maya.post("/v1/work", json={"brief": brief, "tier": "vouch"}, headers={"Idempotency-Key": "retry-1"})
    r2 = maya.post("/v1/work", json={"brief": brief, "tier": "vouch"}, headers={"Idempotency-Key": "retry-1"})
    assert r1.status_code == 201 and r2.status_code == 201 and r1.json()["id"] == r2.json()["id"]
    assert maya.get("/v1/billing/me").json()["credits_available"] == 0
    maya.post(f"/v1/jobs/{r1.json()['id']}/stop").raise_for_status()
    assert maya.get("/v1/billing/me").json()["credits_available"] == 3

    # 2. Two simultaneous requests competing for the last 3 credits: only ONE succeeds, never negative.
    cookie = maya.cookies["vouch_session"]
    barrier = threading.Barrier(2)

    def fire(_: int) -> int:
        c = TestClient(web.app, base_url=ORIGIN, headers={"Origin": ORIGIN}, client=("127.0.0.55", 1234))
        c.cookies.set("vouch_session", cookie)
        barrier.wait(timeout=3)
        return c.post("/v1/work", json={"brief": brief, "tier": "vouch"}).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = sorted(pool.map(fire, range(2)))
    assert statuses == [201, 402]
    assert maya.get("/v1/billing/me").json()["credits_available"] == 0


def test_stripe_test_mode_checkout_webhooks_and_cancel(
    web: TestClient, ctx: Context, clock: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    secret = "whsec_test_secret_12345"
    ctx.settings = replace(ctx.settings, stripe_secret_key="sk_test_fakekey12345", stripe_webhook_secret=secret)

    sent_requests: list[tuple[str, str, dict[str, str]]] = []
    orig_post = httpx.Client.post
    orig_delete = httpx.Client.delete

    def fake_post(self: httpx.Client, url: Any, **kwargs: Any) -> httpx.Response:
        if not str(url).startswith("https://api.stripe.com"):
            return orig_post(self, url, **kwargs)
        sent_requests.append(("POST", str(url), dict(kwargs.get("data", {}))))
        return httpx.Response(
            200,
            json={"id": "cs_test_abc123", "url": "https://checkout.stripe.com/c/pay/cs_test_abc123", "livemode": False},
        )

    def fake_delete(self: httpx.Client, url: Any, **kwargs: Any) -> httpx.Response:
        if not str(url).startswith("https://api.stripe.com"):
            return orig_delete(self, url, **kwargs)
        sent_requests.append(("DELETE", str(url), {}))
        return httpx.Response(200, json={"id": "sub_test_999", "status": "canceled"})

    monkeypatch.setattr(httpx.Client, "post", fake_post)
    monkeypatch.setattr(httpx.Client, "delete", fake_delete)

    maya = _fresh_user(web, "stripe-user@vouch.test", "127.0.0.56")
    user_id = maya.get("/v1/auth/me").json()["id"]

    # Start Stripe test checkout.
    chk = maya.post("/v1/billing/checkout", json={"product": "pro_monthly"}).raise_for_status().json()
    assert chk["mode"] == "stripe_test" and chk["test_mode"] is True
    assert chk["checkout_url"].startswith("https://checkout.stripe.com/")
    assert sent_requests[0][0] == "POST" and sent_requests[0][2]["line_items[0][price_data][unit_amount]"] == "1000"
    # Built-in completion endpoint is refused for Stripe sessions.
    assert maya.post(f"/v1/billing/checkout/{chk['checkout_id']}/complete").json()["code"] == "STRIPE_CHECKOUT"

    # Bad signature, stale timestamp, and livemode=True webhooks are all refused.
    event = {
        "id": "evt_test_1",
        "type": "checkout.session.completed",
        "livemode": False,
        "data": {
            "object": {
                "id": "cs_test_abc123",
                "customer": "cus_test_1",
                "subscription": "sub_test_999",
                "payment_status": "paid",
                "metadata": {"user_id": user_id, "product": "pro_monthly"},
            }
        },
    }
    raw = json.dumps(event).encode()
    assert web.post("/v1/billing/webhook", content=raw, headers={"Stripe-Signature": "bad"}).status_code == 400
    stale = _stripe_sig(raw, secret, int(clock()) - 400)
    assert web.post("/v1/billing/webhook", content=raw, headers={"Stripe-Signature": stale}).status_code == 400
    live_raw = json.dumps({**event, "id": "evt_live_1", "livemode": True}).encode()
    live_sig = _stripe_sig(live_raw, secret, int(clock()))
    assert (
        web.post("/v1/billing/webhook", content=live_raw, headers={"Stripe-Signature": live_sig}).json()["code"]
        == "LIVE_PAYMENT_REFUSED"
    )

    # Valid signed webhook activates Pro + grants 100 credits, and replays are ignored (handled once).
    sig = _stripe_sig(raw, secret, int(clock()))
    first = web.post("/v1/billing/webhook", content=raw, headers={"Stripe-Signature": sig}).raise_for_status().json()
    dup = web.post("/v1/billing/webhook", content=raw, headers={"Stripe-Signature": sig}).raise_for_status().json()
    assert first == {"received": True, "duplicate": False, "event_id": "evt_test_1"}
    assert dup == {"received": True, "duplicate": True, "event_id": "evt_test_1"}
    assert maya.get("/v1/billing/me").json()["plan"] == "pro"
    assert maya.get("/v1/billing/me").json()["credits_available"] == 100

    # Renewal invoice.paid adds +100 credits once.
    renew_raw = json.dumps(
        {
            "id": "evt_test_renew",
            "type": "invoice.paid",
            "livemode": False,
            "data": {"object": {"subscription": "sub_test_999", "billing_reason": "subscription_cycle"}},
        }
    ).encode()
    renew_sig = _stripe_sig(renew_raw, secret, int(clock()))
    web.post("/v1/billing/webhook", content=renew_raw, headers={"Stripe-Signature": renew_sig}).raise_for_status()
    web.post("/v1/billing/webhook", content=renew_raw, headers={"Stripe-Signature": renew_sig}).raise_for_status()
    assert maya.get("/v1/billing/me").json()["credits_available"] == 200

    # Cancel calls Stripe DELETE /subscriptions/{id} and reverts to free.
    maya.post("/v1/billing/cancel").raise_for_status()
    assert any(m == "DELETE" and "sub_test_999" in url for m, url, _ in sent_requests)
    assert maya.get("/v1/billing/me").json()["plan"] == "free"


def test_guest_gets_automatic_pro_trial_and_can_schedule_tasks(
    web: TestClient, sign_in: Any, tmp_path: Path, clock: Any, ctx: Context
) -> None:
    guest = TestClient(web.app, base_url=ORIGIN, headers={"Origin": ORIGIN}, client=("127.0.0.60", 1234))
    guest.post("/v1/auth/guest").raise_for_status()
    me_billing = guest.get("/v1/billing/me").raise_for_status().json()
    assert me_billing["plan"] == "pro" and me_billing["trial"] is True and me_billing["credits_available"] == 100
    assert me_billing["can_use_vouch_agents"] is True and me_billing["can_schedule_tasks"] is True

    # Demo user also gets full Pro access and is never blocked.
    demo_client = TestClient(web.app, base_url=ORIGIN, headers={"Origin": ORIGIN}, client=("127.0.0.1", 1234))
    demo_client.post("/v1/auth/demo").raise_for_status()
    demo_billing = demo_client.get("/v1/billing/me").raise_for_status().json()
    assert demo_billing["plan"] == "pro" and demo_billing["can_use_vouch_agents"] is True

    # Guest creates a weekly scheduled task; advancing time & running tidy triggers it automatically.
    new_agent(web, sign_in, tmp_path, clock, "plan-co", "trip.plan")
    brief = VOUCH_EXAMPLES[1].model_dump(mode="json")
    sched = (
        guest.post(
            "/v1/schedules",
            json={"title": "Monday focus blocks", "brief": brief, "cadence": "weekly", "next_run_at": clock() + 30},
        )
        .raise_for_status()
        .json()
    )
    assert sched["status"] == "active" and sched["cadence"] == "weekly"
    clock.now += 60
    tidy(ctx)
    listed = guest.get("/v1/schedules").raise_for_status().json()["schedules"]
    assert listed[0]["last_job_id"] is not None
    with ctx.db.tx() as c:
        assert one(c, "SELECT id FROM jobs WHERE id = ?", listed[0]["last_job_id"]) is not None
    cancelled = guest.post(f"/v1/schedules/{sched['id']}/cancel").raise_for_status().json()
    assert cancelled["status"] == "cancelled"


def test_pro_ends_with_its_period_and_a_late_renewal_gets_three_days(web: TestClient, ctx: Context, clock: Any) -> None:
    buyer = _fresh_user(web, "ended@corp.test")
    uid = buyer.get("/v1/auth/me").raise_for_status().json()["id"]
    end = clock() + 30 * 86400
    with ctx.db.tx() as c:
        c.execute("DELETE FROM billing_accounts WHERE user_id=?", (uid,))
        c.execute(
            """INSERT INTO billing_accounts(user_id,plan,status,period_start,period_end,updated_at)
               VALUES(?,'pro','trialing',?,?,?)""",
            (uid, clock(), end, clock()),
        )
        assert billing.has_pro(billing.account_state(c, end - 1, uid))
        ended = billing.account_state(c, end, uid)
        assert (ended["plan"], ended["status"], ended["trial"]) == ("free", "cancelled", False)
        c.execute("UPDATE billing_accounts SET status='active',stripe_subscription_id='sub_1' WHERE user_id=?", (uid,))
        assert billing.has_pro(billing.account_state(c, end + 2 * 86400, uid))
        assert not billing.has_pro(billing.account_state(c, end + 3 * 86400, uid))
