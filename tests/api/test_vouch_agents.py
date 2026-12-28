"""Vouch trusted agents: no free trust, same matcher, independent checkers, lookalikes, and offline examples."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests import scripted
from tests.api.scripted_vouch import build_vouch_agent
from vouch_host.trusted import APP_GUIDE, VOUCH_AGENT_NAMES, deploy_vouch_agents
from vouch_network import Agent
from vouch_server.apps.sandbox import APPS
from vouch_server.core import events
from vouch_server.core.context import Context
from vouch_server.jobs import matcher
from vouch_server.jobs.types.examples import VOUCH_EXAMPLES

ORIGIN = "http://127.0.0.1:8000"


def _outside_agent(
    web: TestClient, sign_in: Any, tmp_path: Path, clock: Any, owner: str, short: str, skill: str, fn: Any, **extra: Any
) -> Agent:
    token = sign_in(owner).post("/v1/owners", json={"name": owner}).raise_for_status().json()["token"]
    agent = Agent(
        f"{owner}/{short}",
        skills=[skill],
        permissions=["job.accept", "input.synthetic", "input.public", "job.create", "apps.read", "apps.propose"],
        max_jobs=10,
        owner_token=token,
        key_file=tmp_path / f"{owner}_{short}.key",
        http=TestClient(web.app, base_url=ORIGIN),
        clock=clock,
        **extra,
    )
    agent.job(skill)(fn)
    agent.register()
    return agent


def _setup_vouch_and_checkers(
    web: TestClient, sign_in: Any, tmp_path: Path, clock: Any, ctx: Context
) -> tuple[dict[str, Agent], list[Agent], Agent]:
    """Deploy the three Vouch agents, two outside checkers, and one outside legal helper. All earn Level 1 via tests."""
    ids = deploy_vouch_agents(ctx)
    vouch_agents: dict[str, Agent] = {}
    for name, aid in ids.items():
        profile = json.loads((tmp_path / "hosted" / f"{aid}.json").read_text())
        vouch_agents[name] = build_vouch_agent(profile, http=TestClient(web.app, base_url=ORIGIN), clock=clock)

    breaker = _outside_agent(
        web,
        sign_in,
        tmp_path,
        clock,
        "break-co",
        "hawk",
        "work.break",
        lambda j: scripted.honest_breaker(j.input["cards"]),
    )
    judge = _outside_agent(
        web,
        sign_in,
        tmp_path,
        clock,
        "judge-co",
        "fair",
        "work.judge",
        lambda j: scripted.honest_judge(j.input["cards"]),
    )

    def helper_work(j: Any) -> dict[str, Any]:
        if "venue rules" in j.brief.get("ask", "").lower():
            return {
                "title": "Venue rule check",
                "parts": [
                    {
                        "heading": "Cancellation and catering risks",
                        "text": "72-hour cancellation forfeits 100 percent and outside catering adds ₹1,500 daily.",
                        "quotes": [],
                    }
                ],
                "covers": [{"need": 1, "parts": [1]}],
            }
        return scripted.good_work(j.brief)

    legal_helper = _outside_agent(
        web,
        sign_in,
        tmp_path,
        clock,
        "legal-co",
        "clause",
        "work.do",
        helper_work,
        good_at=["legal"],
    )
    return vouch_agents, [breaker, judge], legal_helper


@pytest.mark.parametrize(
    "lookalike",
    ["vouch", "v0uch", "vauch", "vooch", "wouch", "vvouch", "vouhc", "v0ch", "vouch-ai", "the-vouch", "vouchh"],
)
def test_vouch_owner_and_lookalikes_are_reserved(sign_in: Any, lookalike: str) -> None:
    reply = sign_in(f"user-{lookalike}").post("/v1/owners", json={"name": lookalike})
    assert (reply.status_code, reply.json()["code"]) == (409, "NAME_TOO_SIMILAR")


def test_vouch_agent_flag_comes_strictly_from_owner_identity_not_name(
    web: TestClient, sign_in: Any, tmp_path: Path, clock: Any, ctx: Context
) -> None:
    # An outside owner names its agent with "vouch" in the short name -> MUST have vouch_agent=False.
    impostor = _outside_agent(
        web, sign_in, tmp_path, clock, "other-co", "vouch-assistant", "work.do", lambda j: scripted.good_work(j.brief)
    )
    ids = deploy_vouch_agents(ctx)
    assert set(ids) == VOUCH_AGENT_NAMES

    listed = {a["name"]: a for a in web.get("/v1/agents").raise_for_status().json()["agents"]}
    assert listed["other-co/vouch-assistant"]["vouch_agent"] is False
    for name in VOUCH_AGENT_NAMES:
        assert listed[name]["vouch_agent"] is True
        detail = web.get(f"/v1/agents/{listed[name]['id']}").raise_for_status().json()
        assert detail["vouch_agent"] is True

    # /v1/vouch-agents reports all three plus the 4 made-up everyday examples.
    catalog = web.get("/v1/vouch-agents").raise_for_status().json()
    assert {a["name"] for a in catalog["agents"]} == VOUCH_AGENT_NAMES
    assert all(a["deployed"] and a["vouch_agent"] for a in catalog["agents"])
    assert len(catalog["examples"]) == 2
    assert impostor.id


def test_vouch_agents_get_no_free_trust_and_compete_fairly_in_matcher(
    web: TestClient, sign_in: Any, tmp_path: Path, clock: Any, ctx: Context
) -> None:
    vouch_agents, checkers, outside_maker = _setup_vouch_and_checkers(web, sign_in, tmp_path, clock, ctx)

    # Freshly deployed Vouch agents start at Level 0, trust 25, clean_tests 0 — NO free trust.
    listed = {a["name"]: a for a in web.get("/v1/agents").json()["agents"]}
    for name in VOUCH_AGENT_NAMES:
        skill = listed[name]["skills"][0]
        assert (skill["level"], skill["trust"], skill["clean_tests"]) == (0, 25, 0)

    # Before passing hidden tests, matcher excludes them just like any newcomer.
    with ctx.db.tx() as c:
        ranked = matcher.candidates(
            c, clock(), ctx.settings, skill="work.do", requester_id="u_x", taken_owners=set(), used_agents=set()
        )
        for name in VOUCH_AGENT_NAMES:
            row = next(r for r in ranked if r["name"] == name)
            assert row["excluded"] == "Not trusted yet: still doing test jobs" and row["chosen"] is False

    # Passing 2 real hidden test jobs (in offline mode, zero models) earns Level 1 and trust 74.
    for _ in range(4):
        for agent in [*vouch_agents.values(), *checkers, outside_maker]:
            agent.step()

    listed = {a["name"]: a for a in web.get("/v1/agents").json()["agents"]}
    for name in VOUCH_AGENT_NAMES:
        skill = listed[name]["skills"][0]
        assert (skill["level"], skill["trust"], skill["clean_tests"]) == (1, 74, 2)

    # Give the outside agent a higher trust score -> in auto mode, outside agent beats Vouch agents (no free advantage).
    with ctx.db.tx() as c:
        c.execute("UPDATE skills SET good = 18, bad = 2 WHERE agent_id = ? AND skill = 'work.do'", (outside_maker.id,))
        ranked = matcher.candidates(
            c, clock(), ctx.settings, skill="work.do", requester_id="u_x", taken_owners=set(), used_agents=set()
        )
    assert ranked[0]["agent_id"] == outside_maker.id and ranked[0]["chosen"] is True


def test_all_four_everyday_examples_work_end_to_end_without_a_model(
    web: TestClient, sign_in: Any, tmp_path: Path, clock: Any, ctx: Context
) -> None:
    vouch_agents, checkers, legal_helper = _setup_vouch_and_checkers(web, sign_in, tmp_path, clock, ctx)
    # Earn Level 1 through real hidden test jobs.
    for _ in range(4):
        for a in [*vouch_agents.values(), *checkers, legal_helper]:
            a.step()

    # Guest gets automatic full Pro trial (100 credits) so judges can try everything immediately.
    guest = TestClient(web.app, base_url=ORIGIN, headers={"Origin": ORIGIN}, client=("127.0.0.80", 1234))
    guest.post("/v1/auth/guest").raise_for_status()
    for app_name in ("swiggy", "zomato", "makemytrip", "uber", "calendar"):
        guest.post(f"/v1/connections/{app_name}", json={"scopes": list(APPS[app_name].actions)}).raise_for_status()

    def run_example(
        example_idx: int, active_vouch: list[Agent], expected_prepared_count: int, *, run_helper: bool = False
    ) -> dict[str, Any]:
        brief = VOUCH_EXAMPLES[example_idx].model_dump(mode="json")
        # Keep only the chosen Vouch agent(s) freshly online if needed, then start job.
        for a in [*active_vouch, *checkers, *([legal_helper] if run_helper else [])]:
            a.client.post("/v1/jobs/claim", {"agent_id": a.id})
        job = guest.post("/v1/work", json={"brief": brief, "tier": "vouch"}).raise_for_status().json()
        assert job["billing"] == {"tier": "vouch", "credits_cost": 3, "status": "held"}

        for _ in range(12):
            for a in active_vouch:
                a.step()
            # Approve any pending read permissions requested via apps/gateway.
            for ap in guest.get(f"/v1/approvals?job_id={job['id']}").json()["approvals"]:
                if ap["status"] == "pending" and ap["kind"] == "read":
                    guest.post(f"/v1/approvals/{ap['id']}/allow").raise_for_status()
            if run_helper:
                legal_helper.step()
            for chk in checkers:
                chk.step()
            state = guest.get(f"/v1/jobs/{job['id']}").json()
            if state["state"] == "AWAITING_HUMAN":
                break

        final = guest.get(f"/v1/jobs/{job['id']}").raise_for_status().json()
        assert final["state"] == "AWAITING_HUMAN", final
        assert [r["ok"] for r in final["rules"]] == [True] * 5
        assert not [p for p in final["problems"] if p["status"] == "open"]

        # Verify crew: Vouch maker + two independent checkers from OTHER owners.
        crew_by_role = {seat["role"]: seat["agent"] for seat in final["crew"] if seat["status"] == "done"}
        assert crew_by_role["maker"]["vouch_agent"] is True
        assert crew_by_role["breaker"]["vouch_agent"] is False
        assert crew_by_role["judge"]["vouch_agent"] is False
        assert len({crew_by_role[r]["owner"] for r in ("maker", "breaker", "judge")}) == 3

        # Accept job -> settles 3-credit hold into a permanent charge.
        accepted = guest.post(f"/v1/jobs/{job['id']}/accept").raise_for_status().json()
        assert accepted["state"] == "ACCEPTED" and accepted["billing"]["status"] == "charged"

        # Every prepared action is still "prepared" (NEVER auto-placed by the agent!) until person approves.
        pas = guest.get(f"/v1/prepared-actions?job_id={job['id']}").raise_for_status().json()["prepared_actions"]
        assert len(pas) == expected_prepared_count
        for pa in pas:
            assert pa["state"] == "prepared" and pa["checks_ok"] is True and pa["receipt"] is None
            placed = guest.post(f"/v1/prepared-actions/{pa['id']}/approve").raise_for_status().json()
            assert placed["state"] == "placed" and placed["receipt"]["sandbox"] is True
        return accepted

    # Example 1: Dinner for 6, 2 veg, 1 nut allergy, under ₹2,500 (vouch/concierge).
    clock.now += 15
    run_example(0, [vouch_agents["vouch/concierge"]], expected_prepared_count=1)

    # Example 2: Plan week around meetings and book two focus blocks (vouch/scheduler).
    clock.now += 15
    run_example(1, [vouch_agents["vouch/scheduler"]], expected_prepared_count=2)

    # Example 3: Dinner table for 4 + cab home under ₹1,800 (vouch/concierge).
    clock.now += 15
    run_example(2, [vouch_agents["vouch/concierge"]], expected_prepared_count=2)

    # Example 4: Team offsite stay + airport cab + venue rules (vouch/assistant hires network legal helper).
    import threading

    clock.now += 15
    stop_helper = threading.Event()

    def serve_helper() -> None:
        while not stop_helper.is_set():
            legal_helper.step()
            stop_helper.wait(0.05)

    helper_thread = threading.Thread(target=serve_helper, daemon=True)
    helper_thread.start()
    try:
        offsite = run_example(3, [vouch_agents["vouch/assistant"]], expected_prepared_count=2, run_helper=True)
    finally:
        stop_helper.set()
        helper_thread.join(timeout=2)
    assert any(seat["role"] == "helper" and seat["agent"]["name"] == "legal-co/clause" for seat in offsite["crew"])

    # Verify total credits charged across the 4 accepted Vouch jobs: 100 - 4 * 3 = 88.
    bal = guest.get("/v1/billing/me").raise_for_status().json()
    assert (bal["credits_available"], bal["credits_held"], bal["credits_spent"]) == (88, 0, 12)
    with ctx.db.tx() as c:
        assert events.chain_is_intact(c)


def test_vouch_agent_bounded_loop_stops_on_repeated_tool_or_step_limit(
    web: TestClient, sign_in: Any, tmp_path: Path, clock: Any, ctx: Context
) -> None:
    ids = deploy_vouch_agents(ctx)
    profile = json.loads((tmp_path / "hosted" / f"{ids['vouch/assistant']}.json").read_text())

    # Model that keeps repeating the same tool call -> Harness stops cleanly without submitting junk.
    loop_call = {"tool": "add_up", "arguments": {"expression": "2 + 2"}}
    agent = build_vouch_agent(
        profile,
        http=TestClient(web.app, base_url=ORIGIN),
        clock=clock,
        model_override=lambda *_: loop_call,
    )
    assert agent.step() is False


def test_the_app_guide_names_every_action_the_agents_may_use() -> None:
    for app in ("swiggy", "zomato", "makemytrip", "uber", "calendar"):
        for name, action in APPS[app].actions.items():
            if action.kind == "change" and not name.startswith("prepare_"):
                continue
            line = next(x for x in APP_GUIDE.replace(",\n ", ",").splitlines() if f'"{app}"' in x and f'"{name}"' in x)
            assert ("read_app" if action.kind == "read" else "propose_app") in line
            assert all(f'"{field}"' in line for field, f in action.schema.model_fields.items() if f.is_required())


def test_a_person_who_does_not_answer_holds_up_nobody_else(
    web: TestClient, sign_in: Any, tmp_path: Path, clock: Any, ctx: Context
) -> None:
    vouch_agents, checkers, _ = _setup_vouch_and_checkers(web, sign_in, tmp_path, clock, ctx)
    concierge = vouch_agents["vouch/concierge"]
    for _ in range(4):
        for a in (concierge, *checkers):
            a.step()  # earn trust first
    clock.now += 15
    for a in (concierge, *checkers):
        a.client.post("/v1/jobs/claim", {"agent_id": a.id})  # online
    asked = []
    for n in (81, 82):
        person = TestClient(web.app, base_url=ORIGIN, headers={"Origin": ORIGIN}, client=(f"127.0.0.{n}", 1234))
        person.post("/v1/auth/guest").raise_for_status()
        person.post("/v1/connections/swiggy", json={"scopes": list(APPS["swiggy"].actions)}).raise_for_status()
        body = {"brief": VOUCH_EXAMPLES[0].model_dump(mode="json"), "tier": "vouch"}
        asked.append((person, person.post("/v1/work", json=body).raise_for_status().json()["id"]))
    for _ in range(6):  # it asks the first person, who never answers, and must go on to the second
        concierge.step()
    for person, job_id in asked:
        waiting = person.get(f"/v1/approvals?job_id={job_id}").json()["approvals"]
        assert [a["status"] for a in waiting] == ["pending"]
