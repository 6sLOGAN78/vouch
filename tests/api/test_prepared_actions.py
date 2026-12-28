"""Prepared sandbox actions across all five domains, plain-code checks, and human-only approval."""

from __future__ import annotations

import json
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from vouch_server.apps import gateway, prepared
from vouch_server.apps.sandbox import APPS
from vouch_server.core import events
from vouch_server.core.context import Context
from vouch_server.core.db import insert
from vouch_server.jobs.types.examples import VOUCH_EXAMPLES

ORIGIN = "http://127.0.0.1:8000"


def _setup_maker_job(
    web: TestClient, ctx: Context, *, email: str, brief: dict[str, Any], address: str
) -> tuple[TestClient, gateway.AgentCall, str]:
    person = TestClient(web.app, base_url=ORIGIN, headers={"Origin": ORIGIN}, client=(address, 1234))
    user = person.post("/v1/auth/signup", json={"email": email, "password": "a long test password"}).json()
    user_id = user["id"]
    job_id = f"job_{email.split('@')[0]}"
    agent_id = f"ag_{email.split('@')[0]}"
    owner_id = f"own_{email.split('@')[0]}"
    with ctx.db.tx() as c:
        insert(
            c,
            "owners",
            id=owner_id,
            name=f"own-{email.split('@')[0]}",
            name_skeleton=f"own{email.split('@')[0]}",
            user_id="u_vouch",
            token_hash="x",
            verified=1,
            created_at=ctx.now(),
        )
        insert(
            c,
            "agents",
            id=agent_id,
            owner_id=owner_id,
            name=f"vouch/{email.split('@')[0]}",
            kind="single",
            hosting="vouch",
            public_key="00" * 32,
            permissions='["job.accept","input.synthetic","input.public","job.create","apps.read","apps.propose"]',
            created_at=ctx.now(),
        )
        insert(c, "skills", agent_id=agent_id, skill="work.do", good=8, bad=2, level=1)
        insert(
            c,
            "jobs",
            id=job_id,
            type="task",
            requester_id=user_id,
            input=json.dumps({"brief": brief, "use_apps": True}),
            revision=1,
            state="WORKING",
            created_at=ctx.now(),
            updated_at=ctx.now(),
        )
        insert(
            c,
            "assignments",
            id=f"as_{email.split('@')[0]}",
            job_id=job_id,
            revision=1,
            agent_id=agent_id,
            role="maker",
            skill="work.do",
            permissions='["job.accept","input.public","job.create","apps.read","apps.propose"]',
            payload="{}",
            status="working",
            reason="Chosen",
            candidates="[]",
            created_at=ctx.now(),
            expires_at=ctx.now() + 90,
        )
    call = gateway.AgentCall(
        job_id,
        agent_id,
        f"vouch/{email.split('@')[0]}",
        "vouch",
        "vouch",
        user_id,
        1,
        ("apps.read", "apps.propose"),
        False,
    )
    return person, call, job_id


def test_all_five_sandbox_domains_prepare_approve_place_receipt_and_audit(web: TestClient, ctx: Context) -> None:
    brief = {
        "ask": "Organise dinner, table, stay, cab and a focus block under 10,000 rupees",
        "needs": ["Keep within budget", "No nuts", "Avoid busy slots"],
        "material": "Budget under 10,000 rupees. Nut allergy. Dates 2027-01-12 to 2027-01-22.",
    }
    person, call, job_id = _setup_maker_job(web, ctx, email="five@vouch.test", brief=brief, address="127.0.0.70")
    for app_name in ("swiggy", "zomato", "makemytrip", "uber", "calendar"):
        person.post(f"/v1/connections/{app_name}", json={"scopes": list(APPS[app_name].actions)}).raise_for_status()

    cases = [
        (
            "swiggy",
            "prepare_order",
            {
                "items": [{"item_id": "s4", "quantity": 2}, {"item_id": "s3", "quantity": 2}],
                "address": "42 Banyan Lane, Bani Park (sandbox)",
                "dietary_notes": "2 veg, no nuts",
            },
            "food_order",
            1300,
        ),
        (
            "zomato",
            "prepare_table",
            {"table_id": "t1", "date": "2027-01-22", "time": "19:30", "guests": 4, "dietary_notes": "Nut-free"},
            "table",
            1150,
        ),
        (
            "makemytrip",
            "prepare_stay",
            {"stay_id": "st1", "check_in": "2027-01-12", "check_out": "2027-01-14", "rooms": 1, "guests": 2},
            "stay",
            3680,
        ),
        (
            "uber",
            "prepare_ride",
            {
                "ride_id": "r_compact",
                "pickup": "Pink Loom Cafe",
                "destination": "42 Banyan Lane",
                "date": "2027-01-22",
                "pickup_time": "21:30",
                "passengers": 4,
            },
            "cab",
            170,
        ),
        (
            "calendar",
            "prepare_event",
            {
                "title": "Deep work block",
                "date": "2027-01-18",
                "start_time": "14:00",
                "end_time": "16:00",
                "event_kind": "focus_block",
                "recurrence": "weekly",
            },
            "calendar",
            0,
        ),
    ]

    for app_name, action, params, expected_kind, expected_total in cases:
        res = gateway.propose(ctx, call, app_name, action, params, f"Prepare {expected_kind}")
        assert res["status"] == "prepared" and res["checks_ok"] is True
        pa = person.get(f"/v1/prepared-actions/{res['prepared_action_id']}").raise_for_status().json()
        assert pa["state"] == "prepared" and pa["kind"] == expected_kind and pa["sandbox"] is True
        assert pa["total_inr"] == expected_total and pa["receipt"] is None and pa["shared_data"]

        # Person approves with exact confirmation -> server checks again and places in sandbox with a receipt.
        placed = (
            person.post(
                f"/v1/prepared-actions/{pa['id']}/approve",
                json={
                    "expected_total_inr": pa["total_inr"],
                    "expected_address": pa["address"],
                    "expected_items_hash": pa["items_hash"],
                },
            )
            .raise_for_status()
            .json()
        )
        assert placed["state"] == "placed" and placed["state_label"] == "placed (sandbox)"
        assert placed["receipt"]["sandbox"] is True
        assert placed["receipt"]["confirmation_code"].startswith("SBX-")
        assert placed["receipt"]["total_inr"] == expected_total

    # Placed calendar event is now visible in calendar busy_times.
    read_req = gateway.read(ctx, call, "calendar", "busy_times", {"start": "2027-01-18", "end": "2027-01-18"})
    person.post(f"/v1/approvals/{read_req['approval_id']}/allow").raise_for_status()
    busy = gateway.read(ctx, call, "calendar", "busy_times", {"start": "2027-01-18", "end": "2027-01-18"})["data"][
        "busy"
    ]
    assert any("2027-01-18T14:00" in slot["start"] for slot in busy)

    with ctx.db.tx() as c:
        job_events = [e["type"] for e in events.for_job(c, job_id)]
        assert job_events.count("PREPARED_ACTION_CREATED") == 5
        assert job_events.count("PREPARED_ACTION_APPROVED") == 5
        assert job_events.count("PREPARED_ACTION_PLACED") == 5
        assert events.chain_is_intact(c)


def test_human_only_rechecks_tamper_expiry_cancel_disconnect_and_concurrency(
    web: TestClient, ctx: Context, clock: Any
) -> None:
    brief = VOUCH_EXAMPLES[0].model_dump(mode="json")
    person, call, job_id = _setup_maker_job(web, ctx, email="safe@vouch.test", brief=brief, address="127.0.0.71")
    stranger = TestClient(web.app, base_url=ORIGIN, headers={"Origin": ORIGIN}, client=("127.0.0.72", 1234))
    stranger.post(
        "/v1/auth/signup", json={"email": "other@vouch.test", "password": "a long test password"}
    ).raise_for_status()
    person.post("/v1/connections/swiggy", json={"scopes": list(APPS["swiggy"].actions)}).raise_for_status()

    params = {
        "items": [{"item_id": "s4", "quantity": 2}, {"item_id": "s3", "quantity": 4}],
        "address": "42 Banyan Lane, Bani Park, Jaipur (sandbox)",
        "dietary_notes": "2 veg, no nuts",
    }
    first = gateway.propose(ctx, call, "swiggy", "prepare_order", params, "Prepare dinner")
    pa_id = first["prepared_action_id"]

    # Unsigned client, bad origin, and another user cannot approve.
    anon = TestClient(web.app, base_url=ORIGIN, headers={"Origin": ORIGIN})
    assert anon.post(f"/v1/prepared-actions/{pa_id}/approve").status_code == 401
    assert (
        person.post(f"/v1/prepared-actions/{pa_id}/approve", headers={"Origin": "https://evil.example"}).status_code
        == 403
    )
    assert stranger.post(f"/v1/prepared-actions/{pa_id}/approve").status_code == 404

    # Mismatched confirmation total or address is refused.
    assert (
        person.post(f"/v1/prepared-actions/{pa_id}/approve", json={"expected_total_inr": 999}).json()["code"]
        == "PREPARED_ACTION_CHANGED"
    )
    assert (
        person.post(f"/v1/prepared-actions/{pa_id}/approve", json={"expected_address": "Wrong Rd"}).json()["code"]
        == "PREPARED_ACTION_CHANGED"
    )

    # Tampering in SQLite is caught by snapshot_hash.
    with ctx.db.tx() as c:
        c.execute("UPDATE prepared_actions SET total_inr = 1 WHERE id = ?", (pa_id,))
    assert person.post(f"/v1/prepared-actions/{pa_id}/approve").json()["code"] == "PREPARED_ACTION_CHANGED"
    with ctx.db.tx() as c:
        c.execute("UPDATE prepared_actions SET total_inr = 1940 WHERE id = ?", (pa_id,))

    # Concurrent double-approval: exactly ONE succeeds and ONE fails with PREPARED_ACTION_CLOSED.
    cookie = person.cookies["vouch_session"]
    barrier = threading.Barrier(2)

    def approve_once(_: int) -> str:
        c = TestClient(web.app, base_url=ORIGIN, headers={"Origin": ORIGIN}, client=("127.0.0.73", 1234))
        c.cookies.set("vouch_session", cookie)
        barrier.wait(timeout=3)
        r = c.post(f"/v1/prepared-actions/{pa_id}/approve")
        return str(r.json().get("state") if r.is_success else r.json().get("code"))

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = sorted(pool.map(approve_once, range(2)))
    assert results == ["PREPARED_ACTION_CLOSED", "placed"]

    # Expiry check.
    second = gateway.propose(
        ctx, call, "swiggy", "prepare_order", {**params, "address": "99 Lotus Lane (sandbox)"}, "Second"
    )
    pa2 = second["prepared_action_id"]
    clock.now += ctx.settings.job.approval_seconds + 1
    assert person.post(f"/v1/prepared-actions/{pa2}/approve").json()["code"] == "PREPARED_ACTION_EXPIRED"
    assert person.get(f"/v1/prepared-actions/{pa2}").json()["state"] == "expired"

    # Cancel check & disconnect cancellation check.
    with ctx.db.tx() as c:
        c.execute("UPDATE assignments SET expires_at = ? WHERE job_id = ?", (clock() + 300, job_id))
    third = gateway.propose(
        ctx, call, "swiggy", "prepare_order", {**params, "address": "11 Rose Rd (sandbox)"}, "Third"
    )
    pa3 = third["prepared_action_id"]
    assert person.post(f"/v1/prepared-actions/{pa3}/cancel").json()["state"] == "cancelled"
    assert person.post(f"/v1/prepared-actions/{pa3}/approve").json()["code"] == "PREPARED_ACTION_CLOSED"

    fourth = gateway.propose(
        ctx, call, "swiggy", "prepare_order", {**params, "address": "12 Rose Rd (sandbox)"}, "Fourth"
    )
    pa4 = fourth["prepared_action_id"]
    person.delete("/v1/connections/swiggy").raise_for_status()
    assert person.get(f"/v1/prepared-actions/{pa4}").json()["state"] == "cancelled"

    with ctx.db.tx() as c:
        assert events.chain_is_intact(c)


def test_plain_code_checks_catch_allergy_budget_diet_access_and_calendar_clashes(
    web: TestClient, ctx: Context, tmp_path: Path
) -> None:
    # 1. Nut allergy + budget + diet checks on dinner order.
    dinner_brief = VOUCH_EXAMPLES[0].model_dump(mode="json")
    person, call, _ = _setup_maker_job(web, ctx, email="checks@vouch.test", brief=dinner_brief, address="127.0.0.74")
    person.post("/v1/connections/swiggy", json={"scopes": list(APPS["swiggy"].actions)}).raise_for_status()

    # Cashew malai kofta (s5) contains nuts -> plain code catches allergy violation and refuses placement.
    nut_order = gateway.propose(
        ctx,
        call,
        "swiggy",
        "prepare_order",
        {
            "items": [{"item_id": "s5", "quantity": 2}, {"item_id": "s3", "quantity": 4}],
            "address": "42 Banyan Lane (sandbox)",
        },
        "Try cashew dish",
    )
    assert nut_order["checks_ok"] is False
    by_id = {ch["id"]: ch for ch in nut_order["checks"]}
    assert by_id["allergies"]["ok"] is False and "nuts" in by_id["allergies"]["detail"]
    refused = person.post(f"/v1/prepared-actions/{nut_order['prepared_action_id']}/approve")
    assert (refused.status_code, refused.json()["code"]) == (409, "PREPARED_ACTION_CHECK_FAILED")

    # Over-budget order (10 x ₹320 + ₹80 = ₹3,280 > ₹2,500) -> plain code catches budget violation.
    over_budget = gateway.propose(
        ctx,
        call,
        "swiggy",
        "prepare_order",
        {"items": [{"item_id": "s3", "quantity": 10}], "address": "42 Banyan Lane (sandbox)"},
        "Too pricey",
    )
    by_id2 = {ch["id"]: ch for ch in over_budget["checks"]}
    assert by_id2["budget"]["ok"] is False and by_id2["diet"]["ok"] is False
    assert person.post(f"/v1/prepared-actions/{over_budget['prepared_action_id']}/approve").status_code == 409

    # 2. Calendar clash check against existing meeting on 2027-01-18 10:00-11:30.
    week_brief = VOUCH_EXAMPLES[1].model_dump(mode="json")
    p2, call2, _ = _setup_maker_job(web, ctx, email="calchk@vouch.test", brief=week_brief, address="127.0.0.75")
    p2.post("/v1/connections/calendar", json={"scopes": list(APPS["calendar"].actions)}).raise_for_status()
    clash = gateway.propose(
        ctx,
        call2,
        "calendar",
        "prepare_event",
        {
            "title": "Clashing focus block",
            "date": "2027-01-18",
            "start_time": "10:30",
            "end_time": "12:30",
            "event_kind": "focus_block",
        },
        "Overlaps sync",
    )
    assert clash["checks_ok"] is False and clash["checks"][0]["id"] == "dates"
    assert (
        p2.post(f"/v1/prepared-actions/{clash['prepared_action_id']}/approve").json()["code"]
        == "PREPARED_ACTION_CHECK_FAILED"
    )

    # 3. Step-free stay check catches Marigold Terrace Inn (st2, 28 steps).
    offsite_brief = VOUCH_EXAMPLES[3].model_dump(mode="json")
    p3, call3, _ = _setup_maker_job(web, ctx, email="staychk@vouch.test", brief=offsite_brief, address="127.0.0.76")
    p3.post("/v1/connections/makemytrip", json={"scopes": list(APPS["makemytrip"].actions)}).raise_for_status()
    stairs = gateway.propose(
        ctx,
        call3,
        "makemytrip",
        "prepare_stay",
        {"stay_id": "st2", "check_in": "2027-01-12", "check_out": "2027-01-14", "rooms": 1, "guests": 2},
        "Stay with steps",
    )
    by_id3 = {ch["id"]: ch for ch in stairs["checks"]}
    assert by_id3["access"]["ok"] is False and by_id3["budget"]["ok"] is False
    assert p3.post(f"/v1/prepared-actions/{stairs['prepared_action_id']}/approve").status_code == 409
    assert isinstance(prepared.is_prepared_action("swiggy", "prepare_order"), bool)
