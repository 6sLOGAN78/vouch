"""Cross-branch integration tests: guests, unverified isolation, Stop, account deletion, prepared orders, upgrades."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests import scripted
from tests.api.scripted_vouch import build_vouch_agent
from tests.api.test_guest import enter
from tests.api.test_network import ask, new_agent, work
from tests.api.test_prepared_actions import _setup_maker_job
from vouch_host.trusted import deploy_vouch_agents
from vouch_network import Agent
from vouch_server.api.app import tidy
from vouch_server.apps import gateway
from vouch_server.apps.sandbox import APPS
from vouch_server.billing import service as billing
from vouch_server.core import events, migrations
from vouch_server.core.context import Context
from vouch_server.core.db import Database, insert, one
from vouch_server.core.settings import GUEST_HOSTED_AGENTS, GUEST_OPEN_JOBS, GUEST_POST_CLAPS
from vouch_server.jobs import matcher
from vouch_server.jobs.types import trip
from vouch_server.jobs.types.examples import VOUCH_EXAMPLES
from vouch_server.memory import service as memory
from vouch_server.trust import evaluation

ORIGIN = "http://127.0.0.1:8000"
SignIn = Callable[..., TestClient]


def _setup_vouch_and_network_crew(
    web: TestClient, sign_in: SignIn, tmp_path: Path, clock: Any, ctx: Context
) -> tuple[list[Agent], list[Agent]]:
    net_crew = [
        new_agent(web, sign_in, tmp_path, clock, owner, skill)
        for owner, skill in (
            ("plan-co", "trip.plan"),
            ("break-co", "trip.break"),
            ("judge-co", "trip.judge"),
        )
    ]
    work_crew: list[Agent] = []
    for owner, skill, fn in (
        ("work-make", "work.do", lambda j: scripted.good_work(j.brief)),
        ("work-brk", "work.break", lambda j: scripted.honest_breaker(j.input["cards"])),
        ("work-jdg", "work.judge", lambda j: scripted.honest_judge(j.input["cards"])),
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
        work_crew.append(agent)

    vouch_ids = deploy_vouch_agents(ctx)
    vouch_agents = [
        build_vouch_agent(
            json.loads((tmp_path / "hosted" / f"{aid}.json").read_text()),
            http=TestClient(web.app, base_url=ORIGIN),
            clock=clock,
        )
        for aid in vouch_ids.values()
    ]
    for _ in range(4):
        for agent in [*net_crew, *work_crew, *vouch_agents]:
            agent.step()
    return net_crew, [*work_crew, *vouch_agents]


def test_guest_gets_pro_trial_and_obeys_all_guest_limits(
    web: TestClient, sign_in: SignIn, tmp_path: Path, clock: Any, ctx: Context
) -> None:
    _net_crew, _work_crew = _setup_vouch_and_network_crew(web, sign_in, tmp_path, clock, ctx)

    # 1. Guest receives automatic Vouch Pro trial with 100 credits.
    ip = "127.0.21.1"
    g1 = enter(web, ip)
    bill = g1.get("/v1/billing/me").raise_for_status().json()
    assert bill["plan"] == "pro" and bill["trial"] is True and bill["credits_available"] == 100
    assert bill["can_use_vouch_agents"] is True and bill["can_schedule_tasks"] is True

    # 2. Guest still obeys GUEST_OPEN_JOBS across rotated guests AND across Vouch tier + schedules/run.
    brief = VOUCH_EXAMPLES[0].model_dump(mode="json")
    for _ in range(3):
        r = g1.post("/v1/work", json={"brief": brief, "tier": "vouch"})
        assert r.status_code == 201, r.text
    assert g1.get("/v1/billing/me").json()["credits_available"] == 91

    g2 = enter(web, ip)
    for _ in range(2):
        r = g2.post("/v1/jobs", json={"brief": trip.EXAMPLE.model_dump(mode="json")})
        assert r.status_code == 201, r.text

    # 6th open job from a third guest on the same IP is refused (both direct and via schedule run!).
    g3 = enter(web, ip)
    refused = g3.post("/v1/work", json={"brief": brief, "tier": "vouch"})
    assert (refused.status_code, refused.json()["code"]) == (429, "TOO_MANY_JOBS")
    assert g3.get("/v1/billing/me").json()["credits_available"] == 100  # refused job never held credits

    sched = (
        g3.post(
            "/v1/schedules",
            json={"title": "Sneaky run", "brief": brief, "cadence": "weekly", "next_run_at": clock() + 30},
        )
        .raise_for_status()
        .json()
    )
    run_refused = g3.post(f"/v1/schedules/{sched['id']}/run")
    assert (run_refused.status_code, run_refused.json()["code"]) == (429, "TOO_MANY_JOBS")

    # Background tidy() also refuses to exceed GUEST_OPEN_JOBS for that guest IP.
    clock.now += 60
    tidy(ctx)
    assert g3.get("/v1/schedules").json()["schedules"][0]["last_job_id"] is None

    # 3. Guest still obeys guest-NNNNNN owner name, GUEST_HOSTED_AGENTS, and GUEST_POST_CLAPS.
    own = g1.post("/v1/owners", json={"name": "grabbed-name"}).raise_for_status().json()["owner"]["name"]
    assert own.startswith("guest-") and own != "grabbed-name"
    for i in range(GUEST_HOSTED_AGENTS):
        assert (
            g1.post(
                "/v1/my/hosted-agents",
                json={
                    "name": f"{own}/bot-{i}",
                    "skill": "trip.break",
                    "model": "openai/gpt-6-luna",
                    "instructions": "Check every card carefully.",
                },
            ).status_code
            == 201
        )
    own2 = g2.post("/v1/owners", json={"name": "other-name"}).raise_for_status().json()["owner"]["name"]
    cap = g2.post(
        "/v1/my/hosted-agents",
        json={
            "name": f"{own2}/bot-over",
            "skill": "trip.break",
            "model": "openai/gpt-6-luna",
            "instructions": "Check every card carefully.",
        },
    )
    assert (cap.status_code, cap.json()["code"]) == (429, "TOO_MANY_AGENTS")

    writer = sign_in("author")
    writer.patch("/v1/me", json={"name": "Author"}).raise_for_status()
    post_id = writer.post("/v1/posts/mine", json={"text": "Checking guest limits."}).raise_for_status().json()["id"]
    assert GUEST_POST_CLAPS == 1 and GUEST_OPEN_JOBS == 5
    assert g1.post(f"/v1/posts/{post_id}/clap").status_code == 200
    assert g2.post(f"/v1/posts/{post_id}/clap").status_code == 429


def test_unverified_work_never_changes_trust_rankings_evaluations_or_memory(
    web: TestClient, sign_in: SignIn, tmp_path: Path, clock: Any, ctx: Context
) -> None:
    crew = [
        new_agent(web, sign_in, tmp_path, clock, owner, skill)
        for owner, skill in (("plan-co", "trip.plan"), ("break-co", "trip.break"), ("judge-co", "trip.judge"))
    ]
    for _ in range(4):
        for a in crew:
            a.step()

    # Baseline verified job populates trust, evaluations, and agent memory.
    verified = sign_in("asha")
    j_ver = ask(verified, needs="My mother cannot climb stairs.")
    work(crew)
    verified.post(f"/v1/jobs/{j_ver['id']}/accept").raise_for_status()
    tidy(ctx)
    for w in ctx.exports:
        w.pending.join()

    def snapshot() -> dict[str, Any]:
        with ctx.db.tx() as c:
            skills = {
                a.id: one(c, "SELECT good, bad, level, jobs_done, timeouts FROM skills WHERE agent_id=?", a.id)
                for a in crew
            }
            ranked = [
                (r["agent_id"], r["score"])
                for r in matcher.candidates(
                    c,
                    clock(),
                    ctx.settings,
                    skill="trip.plan",
                    requester_id="u_other",
                    taken_owners=set(),
                    used_agents=set(),
                )
            ]
            evals = evaluation.scores(c)
            episodes = c.execute("SELECT COUNT(*) FROM memory_episodes").fetchone()[0]
            items = c.execute("SELECT COUNT(*) FROM memory_items").fetchone()[0]
            recalls = c.execute("SELECT COUNT(*) FROM memory_recalls").fetchone()[0]
        return {
            "skills": skills,
            "ranked": ranked,
            "evals": evals,
            "episodes": episodes,
            "items": items,
            "recalls": recalls,
        }

    before = snapshot()
    assert before["episodes"] == 3 and before["items"] >= 3

    # Run jobs from BOTH a guest (unverified) AND a freshly signed-up unverified user (accepted & rejected, live mode).
    guest = enter(web, "127.0.22.1")
    unverified = TestClient(web.app, base_url=ORIGIN, headers={"Origin": ORIGIN}, client=("127.0.22.2", 1))
    unverified.post(
        "/v1/auth/signup", json={"email": "unv@vouch.test", "password": "a long test password"}
    ).raise_for_status()

    ctx.settings = replace(ctx.settings, mode="live")
    for client, action, need in (
        (guest, "accept", "Guest poison preference for rooftop pools."),
        (unverified, "reject", "Unverified poison preference for midnight ferries."),
    ):
        clock.now += 5
        job = ask(client, needs=need)
        work(crew)
        client.post(f"/v1/jobs/{job['id']}/{action}").raise_for_status()
        tidy(ctx)
        for w in ctx.exports:
            w.pending.join()

    after = snapshot()
    assert after == before


def test_stop_everything_cancels_prepared_orders_and_schedules(
    web: TestClient, sign_in: SignIn, clock: Any, ctx: Context
) -> None:
    brief = VOUCH_EXAMPLES[0].model_dump(mode="json")
    alice, call_a, job_a = _setup_maker_job(web, ctx, email="stop-a@vouch.test", brief=brief, address="127.0.23.1")
    bob, call_b, job_b = _setup_maker_job(web, ctx, email="stop-b@vouch.test", brief=brief, address="127.0.23.2")

    # Give both Pro (for schedules) and connected Swiggy sandbox.
    for client in (alice, bob):
        chk = client.post("/v1/billing/checkout", json={"product": "pro_monthly"}).raise_for_status().json()
        client.post(chk["complete_path"]).raise_for_status()
        client.post("/v1/connections/swiggy", json={"scopes": list(APPS["swiggy"].actions)}).raise_for_status()

    params = {
        "items": [{"item_id": "s4", "quantity": 2}, {"item_id": "s3", "quantity": 4}],
        "address": "42 Banyan Lane, Bani Park, Jaipur (sandbox)",
        "dietary_notes": "2 veg, no nuts",
    }
    pa_a = gateway.propose(ctx, call_a, "swiggy", "prepare_order", params, "Alice dinner")["prepared_action_id"]
    pa_b = gateway.propose(ctx, call_b, "swiggy", "prepare_order", params, "Bob dinner")["prepared_action_id"]

    # Mark both jobs ACCEPTED (with done assignments) so prepared actions outlive the active job.
    with ctx.db.tx() as c:
        c.execute("UPDATE jobs SET state='ACCEPTED' WHERE id IN (?, ?)", (job_a, job_b))
        c.execute("UPDATE assignments SET status='done' WHERE job_id IN (?, ?)", (job_a, job_b))

    sch_a = (
        alice.post(
            "/v1/schedules",
            json={"title": "Alice weekly", "brief": brief, "cadence": "weekly", "next_run_at": clock() + 30},
        )
        .raise_for_status()
        .json()["id"]
    )
    sch_b = (
        bob.post(
            "/v1/schedules",
            json={"title": "Bob weekly", "brief": brief, "cadence": "weekly", "next_run_at": clock() + 30},
        )
        .raise_for_status()
        .json()["id"]
    )

    # 1. Personal stop-all by Alice cancels ONLY Alice's prepared order and schedule.
    alice.post("/v1/stop-all").raise_for_status()
    assert alice.get(f"/v1/prepared-actions/{pa_a}").json()["state"] == "cancelled"
    assert alice.get("/v1/schedules").json()["schedules"][0]["status"] == "cancelled"
    assert alice.post(f"/v1/prepared-actions/{pa_a}/approve").json()["code"] == "YOU_STOPPED"
    assert alice.post(f"/v1/schedules/{sch_a}/run").json()["code"] == "YOU_STOPPED"

    # Bob's prepared order and schedule are completely unaffected.
    assert bob.get(f"/v1/prepared-actions/{pa_b}").json()["state"] == "prepared"
    assert bob.get("/v1/schedules").json()["schedules"][0]["status"] == "active"

    # After Alice resumes, her pre-stop prepared order and schedule remain cancelled and never fire.
    alice.post("/v1/resume-all").raise_for_status()
    assert alice.post(f"/v1/prepared-actions/{pa_a}/approve").json()["code"] == "PREPARED_ACTION_CLOSED"
    assert alice.post(f"/v1/schedules/{sch_a}/run").json()["code"] == "SCHEDULE_CANCELLED"

    # 2. Admin stop-all cancels Bob's prepared order and schedule across the whole network.
    admin = sign_in("boss", admin=True)
    admin.post("/v1/stop-all").raise_for_status()
    assert bob.get(f"/v1/prepared-actions/{pa_b}").json()["state"] == "cancelled"
    assert bob.get("/v1/schedules").json()["schedules"][0]["status"] == "cancelled"
    assert bob.post(f"/v1/prepared-actions/{pa_b}/approve").json()["code"] == "NETWORK_STOPPED"

    admin.post("/v1/resume-all").raise_for_status()
    assert bob.post(f"/v1/schedules/{sch_b}/run").json()["code"] == "SCHEDULE_CANCELLED"
    clock.now += 120
    tidy(ctx)
    assert alice.get("/v1/schedules").json()["schedules"][0]["last_job_id"] is None
    assert bob.get("/v1/schedules").json()["schedules"][0]["last_job_id"] is None
    with ctx.db.tx() as c:
        assert events.chain_is_intact(c)


def test_account_deletion_clears_memory_credits_and_prepared_orders(
    web: TestClient, sign_in: SignIn, clock: Any, ctx: Context
) -> None:
    brief = VOUCH_EXAMPLES[0].model_dump(mode="json")
    alice, call_a, _job_a = _setup_maker_job(web, ctx, email="del-a@vouch.test", brief=brief, address="127.0.24.1")
    bob, call_b, _job_b = _setup_maker_job(web, ctx, email="del-b@vouch.test", brief=brief, address="127.0.24.2")
    alice_id = alice.get("/v1/auth/me").json()["id"]
    bob_id = bob.get("/v1/auth/me").json()["id"]

    # Give both Pro credits, schedules, prepared sandbox orders, and person-scoped agent memory.
    params = {
        "items": [{"item_id": "s4", "quantity": 2}, {"item_id": "s3", "quantity": 4}],
        "address": "42 Banyan Lane, Bani Park, Jaipur (sandbox)",
        "dietary_notes": "2 veg, no nuts",
    }
    for client, call, uid, note in (
        (alice, call_a, alice_id, "Alice uniquely dislikes cilantro in every meal."),
        (bob, call_b, bob_id, "Bob prefers window seats on morning flights."),
    ):
        chk = client.post("/v1/billing/checkout", json={"product": "pro_monthly"}).raise_for_status().json()
        client.post(chk["complete_path"]).raise_for_status()
        client.post("/v1/connections/swiggy", json={"scopes": list(APPS["swiggy"].actions)}).raise_for_status()
        gateway.propose(ctx, call, "swiggy", "prepare_order", params, "Dinner order")
        client.post(
            "/v1/schedules",
            json={"title": "Weekly", "brief": brief, "cadence": "weekly", "next_run_at": clock() + 30},
        ).raise_for_status()
        assert ctx.memory is not None
        ctx.memory.add_fact(
            agent_id=call.agent_id,
            scope="person",
            user_id=uid,
            fact_key="person:pref",
            summary=note,
            field="general",
            role="maker",
        )

    # Origin + auth guards on DELETE /v1/auth/me; demo account cannot be deleted.
    assert TestClient(web.app, base_url=ORIGIN, headers={"Origin": ORIGIN}).delete("/v1/auth/me").status_code == 401
    assert alice.delete("/v1/auth/me", headers={"Origin": "https://evil.example"}).status_code == 403
    demo_client = TestClient(web.app, base_url=ORIGIN, headers={"Origin": ORIGIN}, client=("127.0.0.1", 1234))
    demo_client.post("/v1/auth/demo").raise_for_status()
    assert demo_client.delete("/v1/auth/me").status_code == 403

    # Alice deletes her account -> 204, session revoked, memory/credits/prepared orders/schedules all cleared.
    assert alice.delete("/v1/auth/me").status_code == 204
    assert alice.get("/v1/auth/me").status_code == 401

    with ctx.db.tx() as c:
        assert c.execute("SELECT COUNT(*) FROM users WHERE id=?", (alice_id,)).fetchone()[0] == 0
        for table in (
            "sessions",
            "memory_items",
            "memory_recalls",
            "credit_ledger",
            "billing_accounts",
            "checkout_sessions",
            "billing_idempotency",
            "prepared_actions",
            "scheduled_tasks",
        ):
            assert c.execute(f"SELECT COUNT(*) FROM {table} WHERE user_id=?", (alice_id,)).fetchone()[0] == 0, table  # noqa: S608
        # FTS5 index is also clean for Alice's deleted fact.
        assert ctx.memory is not None
        hits = ctx.memory.sqlite_search.search(
            memory.SearchQuery(call_a.agent_id, "maker", "general", ("cilantro",), user_id=alice_id)
        )
        assert hits == []

        # Bob's data is untouched, and direct DELETE on credit_ledger is STILL blocked by append-only trigger!
        assert c.execute("SELECT COUNT(*) FROM memory_items WHERE user_id=?", (bob_id,)).fetchone()[0] == 1
        assert c.execute("SELECT COUNT(*) FROM credit_ledger WHERE user_id=?", (bob_id,)).fetchone()[0] == 1
        assert c.execute("SELECT COUNT(*) FROM prepared_actions WHERE user_id=?", (bob_id,)).fetchone()[0] == 1
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            c.execute("DELETE FROM credit_ledger WHERE user_id=?", (bob_id,))
        assert c.execute("PRAGMA foreign_key_check").fetchall() == []
        assert events.chain_is_intact(c)

    # Raw SQL `DELETE FROM users` on a guest with automatic Pro trial credits also cascades cleanly.
    guest = enter(web, "127.0.24.9")
    guest_id = guest.get("/v1/auth/me").json()["id"]
    with ctx.db.tx() as c:
        assert billing.balances(c, guest_id)["available"] == 100
        c.execute("DELETE FROM users WHERE id=?", (guest_id,))
        assert c.execute("SELECT COUNT(*) FROM credit_ledger WHERE user_id=?", (guest_id,)).fetchone()[0] == 0
        assert c.execute("SELECT COUNT(*) FROM billing_accounts WHERE user_id=?", (guest_id,)).fetchone()[0] == 0
        assert c.execute("SELECT COUNT(*) FROM guest_sources WHERE user_id=?", (guest_id,)).fetchone()[0] == 0


def test_nobody_but_the_person_can_approve_prepared_order(
    web: TestClient, sign_in: SignIn, tmp_path: Path, clock: Any, ctx: Context
) -> None:
    brief = VOUCH_EXAMPLES[0].model_dump(mode="json")
    dev = sign_in("dev-owner")
    owner_token = dev.post("/v1/owners", json={"name": "dev-owner"}).raise_for_status().json()["token"]
    http = TestClient(web.app, base_url=ORIGIN)
    agent = Agent(
        "dev-owner/chef",
        skills=["work.do"],
        permissions=["job.accept", "input.synthetic", "input.public", "job.create", "apps.read", "apps.propose"],
        max_jobs=5,
        owner_token=owner_token,
        key_file=tmp_path / "chef.key",
        http=http,
        clock=clock,
    )
    agent.job("work.do")(lambda j: scripted.good_work(j.brief))
    agent.register()
    for _ in range(4):
        agent.step()

    person = sign_in("priya")
    stranger = sign_in("stranger")
    admin = sign_in("boss", admin=True)
    person.post("/v1/connections/swiggy", json={"scopes": list(APPS["swiggy"].actions)}).raise_for_status()

    job = person.post("/v1/work", json={"brief": brief, "use_apps": True}).raise_for_status().json()
    work_claim = agent.client.post("/v1/jobs/claim", {"agent_id": agent.id})["assignment"]
    assert work_claim is not None and work_claim["job_id"] == job["id"]

    # Agent prepares a sandbox order via signed apps/propose.
    head = {k: work_claim[k] for k in ("assignment_id", "job_id", "revision")}
    prep = agent.client.post(
        f"/v1/jobs/{job['id']}/apps/propose",
        {
            "agent_id": agent.id,
            **head,
            "app": "swiggy",
            "action": "prepare_order",
            "why": "Prepare nut-free dinner under 2,500 rupees",
            "params": {
                "items": [{"item_id": "s4", "quantity": 2}, {"item_id": "s3", "quantity": 4}],
                "address": "42 Banyan Lane, Bani Park, Jaipur (sandbox)",
                "dietary_notes": "2 veg, no nuts",
            },
        },
    )
    pa_id = prep["prepared_action_id"]

    # 1. Agent cannot call pay/place/order/approve through apps/propose.
    for forbidden_action in ("place_order", "pay", "approve", "book", "delete"):
        with pytest.raises(Exception) as exc_info:
            agent.client.post(
                f"/v1/jobs/{job['id']}/apps/propose",
                {
                    "agent_id": agent.id,
                    **head,
                    "app": "swiggy",
                    "action": forbidden_action,
                    "why": "Try to bypass person",
                    "params": {},
                },
            )
        assert "APP_REFUSED" in str(exc_info.value)

    # 2. Nobody except the person can approve the prepared action:
    # unauthenticated, wrong Origin, another person, admin, agent owner, owner bearer token, and signed agent!
    anon = TestClient(web.app, base_url=ORIGIN, headers={"Origin": ORIGIN})
    assert anon.post(f"/v1/prepared-actions/{pa_id}/approve").status_code == 401
    assert (
        person.post(f"/v1/prepared-actions/{pa_id}/approve", headers={"Origin": "https://evil.example"}).status_code
        == 403
    )
    assert stranger.post(f"/v1/prepared-actions/{pa_id}/approve").status_code == 404
    assert admin.post(f"/v1/prepared-actions/{pa_id}/approve").status_code == 404
    assert dev.post(f"/v1/prepared-actions/{pa_id}/approve").status_code == 404
    assert (
        anon.post(
            f"/v1/prepared-actions/{pa_id}/approve",
            headers={"Authorization": f"Bearer {owner_token}"},
        ).status_code
        == 401
    )
    with pytest.raises(Exception) as agent_exc:
        agent.client.post(f"/v1/prepared-actions/{pa_id}/approve", {"agent_id": agent.id})
    assert "NOT_SIGNED_IN" in str(agent_exc.value) or "BAD_ORIGIN" in str(agent_exc.value)

    # Still prepared and unplaced until Priya herself approves.
    still = person.get(f"/v1/prepared-actions/{pa_id}").raise_for_status().json()
    assert still["state"] == "prepared" and still["receipt"] is None

    placed = person.post(f"/v1/prepared-actions/{pa_id}/approve").raise_for_status().json()
    assert placed["state"] == "placed" and placed["receipt"]["sandbox"] is True


def test_existing_pre_merge_database_upgrades_cleanly(tmp_path: Path) -> None:
    """An existing database that ran the pre-merge migration list (through _google) upgrades cleanly."""
    path = tmp_path / "pre_merge_v6.db"
    now = 1_800_000_000.0
    pre_merge = migrations.MIGRATIONS[:6]
    assert pre_merge[-1] is migrations._google

    with closing(sqlite3.connect(path)) as c:
        c.execute("PRAGMA foreign_keys=OFF")
        for i, fn in enumerate(pre_merge, 1):
            fn(c)
            c.execute(f"PRAGMA user_version={i}")
        c.execute("PRAGMA foreign_keys=ON")
        insert(c, "users", id="u1", email="u1@example.com", verified=1, created_at=now)
        insert(c, "owners", id="o1", user_id="u1", name="old-co", name_skeleton="oldco", token_hash="h", created_at=now)
        insert(
            c,
            "agents",
            id="a1",
            owner_id="o1",
            name="old-co/bot",
            kind="single",
            hosting="self",
            public_key="00" * 32,
            permissions="[]",
            created_at=now,
        )
        insert(c, "skills", agent_id="a1", skill="work.do", good=8, bad=2, level=1)
        events.record(c, now, "owner_created", "old-co", owner_id="o1")
        c.commit()

    with closing(Database(str(path))) as db, db.tx() as c:
        assert c.execute("PRAGMA user_version").fetchone()[0] == len(migrations.MIGRATIONS)
        assert c.execute("PRAGMA foreign_key_check").fetchall() == []
        assert events.chain_is_intact(c)
        tables = {r[0] for r in c.execute("SELECT name FROM sqlite_schema WHERE type='table'")}
        assert {
            "guest_sources",
            "memory_episodes",
            "memory_items",
            "memory_items_fts",
            "memory_recalls",
            "prepared_actions",
            "billing_accounts",
            "credit_ledger",
            "scheduled_tasks",
        } <= tables
