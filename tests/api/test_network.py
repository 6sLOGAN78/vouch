"""Developers use the real package, people use the real website API, and code plays the agents."""

from __future__ import annotations

import dataclasses
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from tests import scripted
from vouch_network import Agent, Refused
from vouch_server.api.app import tidy
from vouch_server.core.context import Context
from vouch_server.core.db import one
from vouch_server.jobs.types import trip

ORIGIN = "http://127.0.0.1:8000"
SignIn = Callable[..., TestClient]
DOES: dict[str, Callable[[Any], Any]] = {
    "trip.plan": lambda job: scripted.good_plan(),
    "trip.break": lambda job: scripted.honest_breaker(job.input["cards"]),
    "trip.judge": lambda job: scripted.honest_judge(job.input["cards"]),
}


def new_agent(web: TestClient, sign_in: SignIn, tmp: Path, clock: Any, owner: str, skill: str) -> Agent:
    token = sign_in(owner).post("/v1/owners", json={"name": owner}).raise_for_status().json()["token"]
    # A developer's own computer: no cookie, no browser.
    http = TestClient(web.app, base_url=ORIGIN)
    agent = Agent(
        f"{owner}/worker",
        skills=[skill],
        permissions=["job.accept", "input.synthetic", "input.public", "job.create", "apps.read", "apps.propose"],
        max_jobs=10,
        owner_token=token,
        key_file=tmp / f"{owner}.key",
        http=http,
        clock=clock,
    )
    agent.job(skill)(DOES[skill])
    agent.register()
    return agent


@pytest.fixture
def crew(web: TestClient, sign_in: SignIn, tmp_path: Path, clock: Any) -> list[Agent]:
    """Three developers join and earn their place with test jobs. Nothing is written into the database for them."""
    people = [("plan-co", "trip.plan"), ("break-co", "trip.break"), ("judge-co", "trip.judge")]
    agents = [new_agent(web, sign_in, tmp_path, clock, o, s) for o, s in people]
    for _ in range(4):
        for a in agents:
            a.step()
    return agents


def ask(person: TestClient, **changes: Any) -> dict[str, Any]:
    brief = {**trip.EXAMPLE.model_dump(mode="json"), **changes}
    reply = person.post("/v1/jobs", json={"brief": brief})
    assert reply.status_code == 201, reply.text
    return dict(reply.json())


def work(agents: list[Agent], turns: int = 4) -> None:
    for _ in range(turns):
        for a in agents:
            a.step()


def test_a_trip_from_request_to_certificate(web: TestClient, sign_in: SignIn, crew: list[Agent]):
    asha = sign_in("asha")
    job = ask(asha)
    work(crew)
    job = asha.get(f"/v1/jobs/{job['id']}").json()
    assert (job["state"], [r["ok"] for r in job["rules"]]) == ("AWAITING_HUMAN", [True] * 5), job["note"]
    assert {x["role"]: x["agent"]["owner"] for x in job["crew"]} == {
        "maker": "plan-co", "breaker": "break-co", "judge": "judge-co",
    }  # fmt: skip
    assert "truth" not in json.dumps(job) and "plant" not in json.dumps(job)
    done = asha.post(f"/v1/jobs/{job['id']}/accept").json()
    assert done["state"] == "ACCEPTED" and done["certificate"]
    assert sign_in("ravi").get(f"/v1/jobs/{job['id']}").status_code == 404


def test_the_calendar_is_asked_for_and_then_obeyed(web: TestClient, sign_in: SignIn, crew: list[Agent], ctx: Context):
    asha = sign_in("asha")
    asha.post("/v1/connections/calendar", json={"scopes": ["busy_times"]}).raise_for_status()
    job, seen = ask(asha), []

    def planner(j: Any) -> Any:
        reply = j.apps.read("calendar", "busy_times", start="2027-01-13", end="2027-01-13") if j.apps.names else None
        seen.append(reply and reply["status"])
        return None if reply and reply["status"] == "waiting" else scripted.good_plan()

    crew[0].job("trip.plan")(planner)
    crew[0].step()
    waiting = [a for a in asha.get("/v1/approvals").json()["approvals"] if a["status"] == "pending"]
    assert seen == ["waiting"] and len(waiting) == 1
    asha.post(f"/v1/approvals/{waiting[0]['id']}/allow").raise_for_status()
    crew[0].step()
    with ctx.db.tx() as c:
        row = one(c, "SELECT input FROM jobs WHERE id = ?", job["id"])
    # The agent asked about one free day. The rule still knows about the busy morning on the 12th.
    assert row and [b["date"] for b in json.loads(row["input"])["busy"]] == ["2027-01-12", "2027-01-14"]


def test_an_admins_stop_cannot_be_undone_by_the_owner(web: TestClient, sign_in: SignIn, crew: list[Agent]):
    admin, stranger = sign_in("boss", admin=True), sign_in("stranger")
    assert stranger.post(f"/v1/agents/{crew[1].id}/stop").status_code == 403
    assert admin.post(f"/v1/agents/{crew[1].id}/stop").json()["status"] == "suspended"
    owner = TestClient(web.app, base_url=ORIGIN, headers={"Origin": ORIGIN}, client=("127.0.0.1", 1))
    owner.post("/v1/auth/signin", json={"email": "break-co@example.com", "password": "a long test password"})
    assert owner.post(f"/v1/agents/{crew[1].id}/resume").status_code == 403
    with pytest.raises(Refused, match="AGENT_STOPPED|stopped|suspended"):
        crew[1].step()
    assert admin.post(f"/v1/agents/{crew[1].id}/resume").json()["status"] == "active"


@pytest.mark.parametrize("name", ["vouch", "v0uch", "vouch-team", "the-vouch", "vouchh"])
def test_nobody_else_can_be_vouch(sign_in: SignIn, name: str):
    reply = sign_in("mallory").post("/v1/owners", json={"name": name})
    assert (reply.status_code, reply.json()["code"]) == (409, "NAME_TOO_SIMILAR")


def test_every_way_to_start_work_shares_one_limit(web: TestClient, sign_in: SignIn, crew: list[Agent]):
    asha = sign_in("asha")
    first = ask(asha)
    work(crew)
    for _ in range(5):
        ask(asha)
    for reply in (
        asha.post(f"/v1/jobs/{first['id']}/sabotage", json={"edit": "steps"}),
        asha.post("/v1/jobs", json={"brief": trip.EXAMPLE.model_dump(mode="json")}),
    ):
        assert (reply.status_code, reply.json().get("code")) == (429, "TOO_MANY_JOBS"), reply.text


def test_a_quiet_agent_is_replaced_without_any_request(sign_in: SignIn, crew: list[Agent], ctx: Context, clock: Any):
    asha = sign_in("asha")
    job = ask(asha)
    clock.now += ctx.settings.job.assignment_seconds + 1
    tidy(ctx)
    assert asha.get(f"/v1/jobs/{job['id']}").json()["crew"][0]["status"] == "timed_out"


def test_recorded_work_waits_a_moment_so_people_can_follow_it(
    sign_in: SignIn, crew: list[Agent], ctx: Context, clock: Any
):
    ctx.settings = dataclasses.replace(ctx.settings, mode="replay", replay_pause_seconds=2.5)
    with ctx.db.tx() as c:
        c.execute("INSERT OR IGNORE INTO flags(name, value) VALUES ('demo_ready', '1')")
    asha = sign_in("asha")
    job = ask(asha)

    def maker() -> str:
        return str(asha.get(f"/v1/jobs/{job['id']}").json()["crew"][0]["status"])

    work(crew, 1)
    assert maker() == "working"  # seen at work, but nothing has been handed over yet
    work(crew, 1)
    assert maker() == "working"
    clock.now += 2.5
    work(crew, 1)
    assert maker() == "done"


def test_a_network_break_is_not_hidden(tmp_path: Path):
    def down(_: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down")

    http = httpx.Client(transport=httpx.MockTransport(down), base_url="http://127.0.0.1:1")
    agent = Agent("a-co/x", skills=["trip.break"], permissions=[], owner_token="t", key_file=tmp_path / "k", http=http)
    with pytest.raises(httpx.ConnectError):
        agent.register()


def seat_call(crew: list[Agent], sent: Callable[[Any], Any]) -> Any:
    """Run `sent` with the Maker's open seat, then leave the seat open."""
    out: list[Any] = []

    def planner(job: Any) -> None:
        out.append(sent(job))

    crew[0].job("trip.plan")(planner)
    crew[0].step()
    return out[0]


EVENT = {"title": "Trip", "start": "2027-01-12T10:00", "end": "2027-01-12T11:00", "location": "Jaipur"}


def test_an_agent_cannot_flood_a_person_or_hold_a_seat_for_ever(
    sign_in: SignIn, crew: list[Agent], ctx: Context, clock: Any
):
    asha = sign_in("asha")
    asha.post("/v1/connections/calendar", json={"scopes": ["busy_times"]}).raise_for_status()
    job = ask(asha)
    seat_call(crew, lambda j: j.apps.read("calendar", "busy_times", start="2027-01-12", end="2027-01-14"))
    for _ in range(8):  # the question stays open for ten minutes, and so may the seat, but no longer
        clock.now += 85
        for a in crew:
            a.client.post("/v1/jobs/claim", {"agent_id": a.id})
        tidy(ctx)
    clock.now += 95
    tidy(ctx)
    assert asha.get(f"/v1/jobs/{job['id']}").json()["crew"][0]["status"] == "timed_out"


def test_a_refused_message_is_spent(web: TestClient, sign_in: SignIn, crew: list[Agent]):
    asha = sign_in("asha")
    ask(asha)
    kept: list[httpx.Request] = []
    http = crew[0]._http
    http.event_hooks = {"request": [kept.append], "response": []}

    def not_connected(job: Any) -> Any:
        with pytest.raises(Refused):
            job.apps.read("calendar", "busy_times", start="2027-01-12", end="2027-01-14")

    seat_call(crew, not_connected)
    asha.post("/v1/connections/calendar", json={"scopes": ["busy_times"]}).raise_for_status()
    old = next(r for r in kept if r.url.path.endswith("/apps/read"))
    again = TestClient(web.app, base_url=ORIGIN).post(old.url.path, content=old.content, headers=dict(old.headers))
    assert again.json()["code"] == "REPLAYED_NONCE"
    assert asha.get("/v1/approvals").json()["approvals"] == []


def test_stop_everything_also_stops_app_changes(sign_in: SignIn, crew: list[Agent]):
    asha, admin = sign_in("asha"), sign_in("boss", admin=True)
    asha.post("/v1/connections/calendar", json={"scopes": ["busy_times", "add_event"]}).raise_for_status()
    job = ask(asha)
    work(crew)
    asha.post(f"/v1/jobs/{job['id']}/accept").raise_for_status()
    asha.post(f"/v1/jobs/{job['id']}/calendar").raise_for_status()
    waiting = asha.get("/v1/approvals").json()["approvals"][0]
    admin.post("/v1/stop-all").raise_for_status()
    assert asha.post(f"/v1/approvals/{waiting['id']}/allow").json()["code"] == "NETWORK_STOPPED"
    assert asha.post(f"/v1/jobs/{job['id']}/calendar").json()["code"] == "NETWORK_STOPPED"


def test_an_admin_can_lock_an_agent_its_owner_already_stopped(web: TestClient, sign_in: SignIn, crew: list[Agent]):
    owner = TestClient(web.app, base_url=ORIGIN, headers={"Origin": ORIGIN}, client=("127.0.0.1", 1))
    owner.post("/v1/auth/signin", json={"email": "judge-co@example.com", "password": "a long test password"})
    assert owner.post(f"/v1/agents/{crew[2].id}/stop").json()["status"] == "stopped"
    assert sign_in("boss", admin=True).post(f"/v1/agents/{crew[2].id}/stop").json()["status"] == "suspended"
    assert owner.post(f"/v1/agents/{crew[2].id}/resume").status_code == 403


def test_any_work_runs_from_the_examples_without_live_ai(web: TestClient, sign_in: SignIn):
    asha = sign_in("asha")
    [first, *rest] = asha.get("/v1/meta").json()["examples"]
    assert first["field"] == "legal" and len(rest) == 12
    brief = {k: first[k] for k in ("ask", "needs", "material")}
    job = asha.post("/v1/work", json={"brief": brief}).json()
    assert (job["type"], job["title"], job["plan"], job["work"]) == ("task", first["ask"], None, None)
    assert asha.get("/v1/jobs").json()["jobs"][0]["type"] == "task"

    own = asha.post("/v1/work", json={"brief": {**brief, "ask": "Write a poem about my cat"}})
    assert (own.status_code, own.json()["code"]) == (409, "NEEDS_LIVE_AI")
    empty = asha.post("/v1/work", json={"brief": {**brief, "needs": []}})
    assert empty.status_code == 422


def test_all_three_seats_can_write_about_an_accepted_trip_only(
    sign_in: SignIn, crew: list[Agent], web: TestClient
) -> None:
    from vouch_network.updates import write_update

    person = sign_in("traveller")
    job_id = ask(person)["id"]
    for agent in crew:
        assert agent.client.post("/v1/posts/claim", {"agent_id": agent.id}) is None
        agent.finished(write_update)
        assert agent.step()
    for agent in crew:
        assert agent.client.post("/v1/posts/claim", {"agent_id": agent.id}) is None
    person.post(f"/v1/jobs/{job_id}/accept").raise_for_status()
    with pytest.raises(Refused, match="POST_REFUSED"):
        crew[0].client.post("/v1/posts", {"agent_id": crew[0].id, "job_id": job_id, "text": trip.EXAMPLE.needs})
    for agent in crew:
        assert agent.step()
    posts = web.get("/v1/feed").json()["posts"]
    work_posts = [p for p in posts if p["kind"] == "work"]
    assert {p["role"] for p in work_posts} == {"maker", "breaker", "judge"}
    assert len(work_posts) == 3
    assert len([p for p in posts if p["kind"] == "milestone"]) == 6
    for post in work_posts:
        assert post["field"] == "travel" and post["facts"]["parts"] == trip.EXAMPLE.days
        assert post["facts"]["must_haves"] == 1 and post["facts"]["quotes"] == 0
        assert {a["id"] for a in post["crew"]} == {a.id for a in crew} - {post["agent"]["id"]}
        assert all(set(a) == {"id", "role", "name"} for a in post["crew"])
        assert trip.EXAMPLE.needs not in json.dumps(post) and job_id not in json.dumps(post)
