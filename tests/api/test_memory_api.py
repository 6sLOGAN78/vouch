"""HTTP API tests for reading agent memory by kind/status, visibility rules, last recall, reflect, and forgetting."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from tests.api.test_network import ask, new_agent, work
from vouch_network import Agent
from vouch_server.api.app import tidy
from vouch_server.core.context import Context
from vouch_server.core.db import insert, one
from vouch_server.jobs.types import trip

SignIn = Callable[..., TestClient]


def _setup_crew(web: TestClient, sign_in: SignIn, tmp_path: Path, clock: Any) -> tuple[list[Agent], TestClient]:
    owner_maker = sign_in("plan-co")
    token_m = owner_maker.post("/v1/owners", json={"name": "plan-co"}).raise_for_status().json()["token"]
    http = TestClient(web.app, base_url="http://127.0.0.1:8000")
    from tests.api.test_network import DOES

    maker = Agent(
        "plan-co/worker",
        skills=["trip.plan"],
        permissions=["job.accept", "input.synthetic", "input.public", "job.create", "apps.read", "apps.propose"],
        max_jobs=10,
        owner_token=token_m,
        key_file=tmp_path / "plan-co.key",
        http=http,
        clock=clock,
    )
    maker.job("trip.plan")(DOES["trip.plan"])
    maker.register()

    breaker = new_agent(web, sign_in, tmp_path, clock, "break-co", "trip.break")
    judge = new_agent(web, sign_in, tmp_path, clock, "judge-co", "trip.judge")
    crew = [maker, breaker, judge]
    for _ in range(4):
        for a in crew:
            a.step()
    return crew, owner_maker


def test_memory_routes_by_kind_status_privacy_recall_and_forget(
    web: TestClient, sign_in: SignIn, tmp_path: Path, clock: Any, ctx: Context
):
    crew, owner_maker = _setup_crew(web, sign_in, tmp_path, clock)
    maker = crew[0]
    asha = sign_in("asha")
    ravi = sign_in("ravi")

    # Attach a procedural skill pack to the maker so procedural memory is present.
    with ctx.db.tx() as c:
        insert(c, "agent_skill_packs", agent_id=maker.id, pack_id="calm-days", built_in=1)

    # Job 1 for Asha: completes and is accepted in replay mode -> still writes episodes and semantic facts!
    job1 = ask(asha, needs="My mother cannot climb stairs.")
    work(crew)
    asha.post(f"/v1/jobs/{job1['id']}/accept").raise_for_status()
    tidy(ctx)
    for worker in ctx.exports:
        worker.pending.join()

    # Job 2 for Asha with a DIFFERENT need -> supersedes Asha's person:need:travel fact (retiring the first one)!
    clock.now += 10
    job2 = ask(asha, needs="Prefer quiet ground-floor courtyards.")
    work(crew)
    asha.post(f"/v1/jobs/{job2['id']}/accept").raise_for_status()
    tidy(ctx)
    for worker in ctx.exports:
        worker.pending.join()

    # Job 3 in live mode triggers recall so `last_recall` is populated with why it recalled.
    ctx.settings = replace(ctx.settings, mode="live")
    clock.now += 10
    job3 = ask(asha, needs="Looking for quiet courtyard stops.")
    maker.step()

    # 1. Public visitor (no cookie): sees ONLY general lessons, NEVER Asha's person facts!
    pub = web.get(f"/v1/agents/{maker.id}/memory")
    assert pub.status_code == 200
    pub_data = pub.json()
    assert pub_data["agent_id"] == maker.id
    assert len(pub_data["procedural"]) == 1 and pub_data["procedural"][0]["slug"] == "calm-days"
    assert len(pub_data["episodic"]) == 2
    assert all(ep["source_job_id"] in {job1["id"], job2["id"]} for ep in pub_data["episodic"])
    assert pub_data["semantic"] and all(m["scope"] == "agent" for m in pub_data["semantic"])
    assert all("courtyards" not in m["summary"] and "stairs" not in m["summary"] for m in pub_data["semantic"])
    assert pub_data["last_recall"] is not None
    assert pub_data["last_recall"]["needed"] is True
    assert pub_data["last_recall"]["matched_skill"] == "calm-days"
    assert all(item["scope"] == "agent" for item in pub_data["last_recall"]["items"])
    assert "courtyards" not in str(pub_data["last_recall"])

    # 2. Ravi (another signed-in person): also NEVER sees Asha's person facts!
    ravi_data = ravi.get(f"/v1/agents/{maker.id}/memory").json()
    assert all(m["scope"] == "agent" for m in ravi_data["semantic"])
    assert all("courtyards" not in m["summary"] for m in ravi_data["semantic"])

    # 3. Agent owner: sees general lessons (can_forget=True), NEVER another person's private facts!
    owner_data = owner_maker.get(f"/v1/agents/{maker.id}/memory").json()
    assert all(m["scope"] == "agent" for m in owner_data["semantic"])
    assert all(m["can_forget"] is True for m in owner_data["semantic"])

    # 4. Asha (the person it is about): sees general lessons + her own current AND retired person facts!
    asha_all = asha.get(f"/v1/agents/{maker.id}/memory").json()
    person_facts = [m for m in asha_all["semantic"] if m["scope"] == "person"]
    current_person = [m for m in person_facts if m["status"] == "current"]
    retired_person = [m for m in person_facts if m["status"] == "retired"]
    assert len(current_person) == 1 and "courtyards" in current_person[0]["summary"]
    assert current_person[0]["source_job_id"] == job2["id"]
    assert len(retired_person) == 1 and "stairs" in retired_person[0]["summary"]
    assert retired_person[0]["retired_at"] is not None and retired_person[0]["superseded_by"] == current_person[0]["id"]
    assert asha_all["last_recall"]["job_id"] == job3["id"]
    assert any(
        item["scope"] == "person" and "courtyards" in item["summary"] for item in asha_all["last_recall"]["items"]
    )

    # 5. Kind and status query filters work accurately.
    only_proc = asha.get(f"/v1/agents/{maker.id}/memory?kind=procedural").json()
    assert only_proc["procedural"] and only_proc["semantic"] == [] and only_proc["episodic"] == []
    only_retired = asha.get(f"/v1/agents/{maker.id}/memory?kind=semantic&status=retired").json()
    assert only_retired["semantic"] and all(m["status"] == "retired" for m in only_retired["semantic"])
    only_current = asha.get(f"/v1/agents/{maker.id}/memory?kind=semantic&status=current").json()
    assert only_current["semantic"] and all(m["status"] == "current" for m in only_current["semantic"])

    # 6. Forgetting authorization:
    general_id = owner_data["semantic"][0]["id"]
    person_current_id = current_person[0]["id"]
    person_retired_id = retired_person[0]["id"]

    # Stranger (Ravi) cannot forget general item (403) or Asha's person item (404 so existence isn't leaked).
    assert ravi.delete(f"/v1/agents/{maker.id}/memory/{general_id}").status_code == 403
    assert ravi.delete(f"/v1/agents/{maker.id}/memory/{person_current_id}").status_code == 404

    # Asha can forget her own person item (204), and it is scrubbed from last_recall too!
    assert asha.delete(f"/v1/agents/{maker.id}/memory/{person_current_id}").status_code == 204
    after_asha = asha.get(f"/v1/agents/{maker.id}/memory").json()
    assert all(m["id"] != person_current_id for m in after_asha["semantic"])
    assert all(i["memory_id"] != person_current_id for i in after_asha["last_recall"]["items"])

    # Owner can forget a person item (when given ID) and a general item (204).
    assert owner_maker.delete(f"/v1/agents/{maker.id}/memory/{person_retired_id}").status_code == 204
    assert owner_maker.delete(f"/v1/agents/{maker.id}/memory/{general_id}").status_code == 204
    assert owner_maker.delete(f"/v1/agents/{maker.id}/memory/{general_id}").status_code == 404

    # 7. DELETE /v1/me/memory forgets all of the signed-in user's person facts at once.
    with ctx.db.tx() as c:
        asha_uid = one(c, "SELECT id FROM users WHERE email='asha@example.com'")["id"]
    assert ctx.memory is not None
    ctx.memory.add_fact(
        agent_id=maker.id,
        scope="person",
        user_id=asha_uid,
        fact_key="person:extra",
        summary="Asha likes early morning museum slots.",
        field="travel",
    )
    del_me = asha.delete("/v1/me/memory")
    assert del_me.status_code == 200 and del_me.json() == {"deleted": 1}
    assert all(m["scope"] == "agent" for m in asha.get(f"/v1/agents/{maker.id}/memory").json()["semantic"])

    # A recall alone, with no stored fact, is forgotten too.
    with ctx.db.tx() as c:
        c.execute(
            """INSERT INTO memory_recalls(id,agent_id,assignment_id,job_id,user_id,role,field,needed,gate_reason,
                   keywords,matched_skill,recalled,created_at)
               SELECT 'rec_only',agent_id,id,job_id,?,role,'travel',1,'','["museum"]','','[]',1
               FROM assignments WHERE agent_id=? LIMIT 1""",
            (asha_uid, maker.id),
        )
        assert one(c, "SELECT 1 AS x FROM memory_recalls WHERE id='rec_only'")
    assert asha.delete("/v1/me/memory").json() == {"deleted": 0}
    with ctx.db.tx() as c:
        assert one(c, "SELECT 1 AS x FROM memory_recalls WHERE user_id=?", asha_uid) is None

    # 8. Reflection endpoint: forbidden for stranger, allowed for owner.
    assert ravi.post(f"/v1/agents/{maker.id}/memory/reflect").status_code == 403
    ref = owner_maker.post(f"/v1/agents/{maker.id}/memory/reflect")
    assert ref.status_code == 200 and ref.json()["agent_id"] == maker.id

    # 9. Missing agent returns 404.
    assert web.get("/v1/agents/ag_doesnotexist/memory").status_code == 404
    assert trip.EXAMPLE.city == "Jaipur"
