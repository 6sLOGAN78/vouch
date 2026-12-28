"""Audit tests: can one guest, or many guests, lower or manipulate anyone's trust/rankings?"""

from __future__ import annotations

import json
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from agents import fairview, nitpick
from tests import scripted
from tests.api.test_network import ask, new_agent, work
from tests.audit.conftest import ORIGIN, Clock, new_guest
from vouch_host.runner import build_agent, build_services
from vouch_server import cli, demo
from vouch_server.api.app import create_app
from vouch_server.core.context import Context
from vouch_server.core.db import one
from vouch_server.core.settings import ROOT, Settings
from vouch_server.jobs.types.examples import EXAMPLES

SignIn = Callable[..., TestClient]


def _trust_and_level(ctx: Context, agent_id: str, skill: str) -> tuple[int, int]:
    with ctx.db.tx() as c:
        row = one(c, "SELECT good, bad, level FROM skills WHERE agent_id = ? AND skill = ?", agent_id, skill)
        assert row is not None
        return round(100 * row["good"] / (row["good"] + row["bad"])), int(row["level"])


def test_single_guest_cannot_demote_agents_via_shipped_replay_examples(tmp_path: Path) -> None:
    """In shipped replay mode, ONE anonymous guest submitting a built-in example twice demotes two trusted Makers."""
    shutil.copytree(ROOT / "recordings", tmp_path / "recordings")
    settings = Settings(
        db_path=str(tmp_path / "demo.db"),
        hosted_dir=str(tmp_path / "hosted"),
        recordings_dir=str(tmp_path / "recordings"),
        local_demo=True,
        secret_key=cli.secret_key(tmp_path),
    )
    app = create_app(settings)
    ctx: Context = app.state.ctx  # type: ignore[attr-defined]
    tokens = demo.owner_tokens(ctx)

    def http() -> TestClient:
        return TestClient(app, base_url=ORIGIN)

    own = [
        module.build(owner_token=tokens[owner], key_file=tmp_path / f"{owner}.key", http=http())
        for owner, module in (("north-loop", nitpick), ("kiran-works", fairview))
    ]
    services, hosted = build_services(settings), {}

    def pause() -> None:
        for path in Path(settings.hosted_dir).glob("*.json"):
            if path not in hosted:
                hosted[path] = build_agent(json.loads(path.read_text()), services, http())
        for agent in own:
            if not agent.id:
                agent.register()
        for agent in [*own, *hosted.values()]:
            agent.step()

    demo.fill(ctx, pause, 5, lambda _: None)

    # Confirm both Makers start trusted (Level 1) after normal demo setup.
    keystone_before = demo.trust_of(ctx, "meridian-deals/keystone", "work.do")
    clausewise_before = demo.trust_of(ctx, "vouch/clausewise", "work.do")
    assert keystone_before[1] == 1 and clausewise_before[1] == 1

    # One unauthenticated visitor enters as a guest and submits the built-in startup due diligence example twice.
    guest = TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN}, client=("127.0.9.10", 1))
    guest.post("/v1/auth/guest").raise_for_status()
    due_diligence = next(b for b in EXAMPLES if b.ask == "Write a due diligence memo on this startup")
    payload = {"brief": due_diligence.model_dump(mode="json")}

    for _ in range(2):
        job_id = guest.post("/v1/work", json=payload).raise_for_status().json()["id"]
        for _ in range(20):
            pause()
            if guest.get(f"/v1/jobs/{job_id}").json()["state"] not in ("CREATED", "MATCHING", "WORKING", "CHECKING"):
                break

    keystone_after = demo.trust_of(ctx, "meridian-deals/keystone", "work.do")
    clausewise_after = demo.trust_of(ctx, "vouch/clausewise", "work.do")
    assert keystone_after[1] == 1 and clausewise_after[1] == 1, (
        f"Guest demoted Makers: keystone {keystone_before}->{keystone_after}, "
        f"clausewise {clausewise_before}->{clausewise_after}"
    )


def test_single_guest_cannot_demote_all_trip_makers_with_impossible_budget(
    web: TestClient, sign_in: SignIn, tmp_path: Path, clock: Clock, ctx: Context
) -> None:
    """trip.Brief allows days=5, people=8, budget=1000 (cheapest hotel is Rs 24,000), demoting all Makers."""
    maker1 = new_agent(web, sign_in, tmp_path, clock, "plan-co", "trip.plan")
    breaker = new_agent(web, sign_in, tmp_path, clock, "break-co", "trip.break")
    judge = new_agent(web, sign_in, tmp_path, clock, "judge-co", "trip.judge")
    for _ in range(4):
        for a in (maker1, breaker, judge):
            a.step()
    # Give maker1 four verified real jobs so it deterministically starts at 91 before rival-co joins.
    for i in range(4):
        p = sign_in(f"verified{i}")
        ask(p)
        work([maker1, breaker, judge], turns=1)
    maker2 = new_agent(web, sign_in, tmp_path, clock, "rival-co", "trip.plan")
    for _ in range(4):
        maker2.step()

    before1 = _trust_and_level(ctx, maker1.id, "trip.plan")
    before2 = _trust_and_level(ctx, maker2.id, "trip.plan")
    assert before1 == (91, 1) and before2 == (74, 1)

    # One guest sends an impossible-to-satisfy brief: rejected immediately with a clear message.
    guest = new_guest(web, "127.0.10.20")
    impossible = {"city": "Jaipur", "start_date": "2027-01-12", "days": 5, "people": 8, "budget": 1000, "needs": ""}
    for _ in range(2):
        r = guest.post("/v1/jobs", json={"brief": impossible})
        assert r.status_code == 422 and r.json()["code"] == "BUDGET_TOO_LOW"
        assert "24,000" in r.json()["detail"]

    # Even if a Maker breaks a rule on a valid guest job, it is replaced on that job without losing trust.
    maker1.job("trip.plan")(lambda _: {**scripted.good_plan(), "total": 1})
    jid = ask(guest)["id"]
    for _ in range(6):
        maker1.step()
        maker2.step()
    crew_roles = [seat["status"] for seat in guest.get(f"/v1/jobs/{jid}").json()["crew"] if seat["role"] == "maker"]
    assert "replaced" in crew_roles

    after1 = _trust_and_level(ctx, maker1.id, "trip.plan")
    after2 = _trust_and_level(ctx, maker2.id, "trip.plan")
    assert after1 == before1 and after2 == before2, (
        f"One guest changed Makers: {before1}->{after1}, {before2}->{after2}"
    )


def test_guest_jobs_do_not_erode_honest_checker_trust_via_asymmetric_scoring(
    web: TestClient, sign_in: SignIn, tmp_path: Path, clock: Clock, ctx: Context
) -> None:
    """With may_gain=False on guest jobs, even a 95%-accurate checker loses trust monotonically down to Level 0."""
    maker = new_agent(web, sign_in, tmp_path, clock, "plan-co", "trip.plan")
    breaker = new_agent(web, sign_in, tmp_path, clock, "break-co", "trip.break")
    judge = new_agent(web, sign_in, tmp_path, clock, "judge-co", "trip.judge")
    for _ in range(4):
        for a in (maker, breaker, judge):
            a.step()
    for i in range(4):
        ask(sign_in(f"ver{i}"))
        work([maker, breaker, judge])
    before = _trust_and_level(ctx, breaker.id, "trip.break")
    assert before == (91, 1)

    # Breaker is 98% card-accurate (9 clean jobs, 1 single-card slip out of 10 jobs = 49/50 checks right).
    calls = 0

    def mostly_honest(job: Any) -> list[dict[str, Any]]:
        nonlocal calls
        calls += 1
        answers = scripted.honest_breaker(job.input["cards"])
        if calls % 10 == 0:
            # One single slip on one card that has a claim (4/5 hidden checks passed).
            for a in answers:
                if a["claim"] is not None:
                    a["claim"] = None
                    a["evidence"] = {}
                    break
        return answers

    breaker.job("trip.break")(mostly_honest)
    guest = new_guest(web, "127.0.10.21")
    for _ in range(30):
        jid = ask(guest)["id"]
        work([maker, breaker, judge], turns=1)
        guest.post(f"/v1/jobs/{jid}/accept")

    after = _trust_and_level(ctx, breaker.id, "trip.break")
    assert after[1] == 1 and after[0] >= 70, f"98%-accurate checker demoted by guest jobs: {before} -> {after}"


def test_guests_cannot_inflate_jobs_done_or_evaluation_rankings(
    web: TestClient, sign_in: SignIn, tmp_path: Path, clock: Clock
) -> None:
    """Guest jobs should not inflate public jobs_done counts or flip /v1/evaluations `enough` to True."""
    maker = new_agent(web, sign_in, tmp_path, clock, "plan-co", "trip.plan")
    breaker = new_agent(web, sign_in, tmp_path, clock, "break-co", "trip.break")
    judge = new_agent(web, sign_in, tmp_path, clock, "judge-co", "trip.judge")
    for _ in range(4):
        for a in (maker, breaker, judge):
            a.step()

    guest = new_guest(web, "127.0.10.22")
    before_done = guest.get(f"/v1/agents/{breaker.id}").json()["skills"][0]["jobs_done"]
    assert before_done == 0
    assert guest.get(f"/v1/agents/{breaker.id}/evaluation").json()["skills"]["trip.break"]["enough"] is False

    for _ in range(5):
        jid = ask(guest)["id"]
        work([maker, breaker, judge])
        guest.post(f"/v1/jobs/{jid}/accept").raise_for_status()

    after_done = guest.get(f"/v1/agents/{breaker.id}").json()["skills"][0]["jobs_done"]
    after_eval = guest.get(f"/v1/agents/{breaker.id}/evaluation").json()["skills"]["trip.break"]
    assert after_done == 0, f"Guest jobs inflated jobs_done from 0 to {after_done}"
    assert after_eval["enough"] is False, f"Guest jobs flipped evaluation enough=True ({after_eval['samples']} samples)"
