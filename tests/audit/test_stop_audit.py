"""Audit tests for personal Stop (stop-all, resume-all, refuse_if_stopped)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from fastapi.testclient import TestClient

from tests.api.test_network import ask, new_agent, work
from tests.audit.conftest import Clock, new_guest
from vouch_server.core.context import Context
from vouch_server.core.db import rows

SignIn = Callable[..., TestClient]


def test_admin_can_clear_own_personal_stop_flag_with_resume_all(
    web: TestClient, sign_in: SignIn, tmp_path: Path, clock: Clock, ctx: Context
) -> None:
    """If a user stops their own work and later becomes admin, resume-all only clears 'stopped', leaving them stuck."""
    maker = new_agent(web, sign_in, tmp_path, clock, "plan-co", "trip.plan")
    for _ in range(4):
        maker.step()

    person = sign_in("promoted")
    user_id = person.get("/v1/auth/me").json()["id"]
    person.post("/v1/stop-all").raise_for_status()
    assert person.get("/v1/meta").json()["stopped_by_you"] is True

    # User is promoted to admin.
    with ctx.db.tx() as c:
        c.execute("UPDATE users SET role = 'admin' WHERE id = ?", (user_id,))

    person.post("/v1/resume-all").raise_for_status()
    assert person.get("/v1/meta").json()["stopped_by_you"] is False
    reply = person.post("/v1/jobs", json={"brief": person.get("/v1/meta").json()["example_brief"]})
    assert reply.status_code == 201, reply.text


def test_stop_all_revokes_pending_approvals_on_accepted_jobs(
    web: TestClient, sign_in: SignIn, tmp_path: Path, clock: Clock
) -> None:
    """stop-all revokes pending approvals on unfinished jobs, but leaves pending approvals on ACCEPTED jobs alive."""
    crew = [
        new_agent(web, sign_in, tmp_path, clock, owner, skill)
        for owner, skill in (("plan-co", "trip.plan"), ("break-co", "trip.break"), ("judge-co", "trip.judge"))
    ]
    for _ in range(4):
        for a in crew:
            a.step()

    person = new_guest(web, "127.0.12.2")
    person.post("/v1/connections/calendar", json={"scopes": ["busy_times", "add_event"]}).raise_for_status()
    job_id = ask(person)["id"]
    work(crew)
    person.post(f"/v1/jobs/{job_id}/accept").raise_for_status()
    person.post(f"/v1/jobs/{job_id}/calendar").raise_for_status()
    approval_id = person.get("/v1/approvals").json()["approvals"][0]["id"]

    person.post("/v1/stop-all").raise_for_status()
    assert person.post(f"/v1/approvals/{approval_id}/allow").json()["code"] == "YOU_STOPPED"

    # After resuming, the pre-stop approval should have been revoked, not left pending.
    person.post("/v1/resume-all").raise_for_status()
    after = person.get("/v1/approvals").json()["approvals"][0]
    assert after["status"] == "revoked", f"Pre-stop approval stayed {after['status']} across stop-all"


def test_personal_stop_all_refuses_new_hosted_agents_and_stops_own_agents(
    web: TestClient, sign_in: SignIn, tmp_path: Path, clock: Clock
) -> None:
    """A developer who stops all their work still has their own agent active and can deploy new hosted agents."""
    dev = sign_in("builder")
    token = dev.post("/v1/owners", json={"name": "builder-co"}).raise_for_status().json()["token"]
    agent_id = (
        dev.post(
            "/v1/my/hosted-agents",
            json={
                "name": "builder-co/first",
                "skill": "trip.break",
                "model": "openai/gpt-6-luna",
                "instructions": "Check every card carefully.",
            },
        )
        .raise_for_status()
        .json()["id"]
    )
    assert token

    dev.post("/v1/stop-all").raise_for_status()
    status = dev.get(f"/v1/agents/{agent_id}").json()["status"]
    deploy_while_stopped = dev.post(
        "/v1/my/hosted-agents",
        json={
            "name": "builder-co/second",
            "skill": "trip.break",
            "model": "openai/gpt-6-luna",
            "instructions": "Check every card carefully.",
        },
    )
    assert status == "stopped", f"Developer's own agent stayed {status} after stop-all"
    assert deploy_while_stopped.status_code == 409, "Developer deployed a new hosted agent while stopped"


def test_repeated_stop_all_does_not_flood_hash_chained_audit_log(web: TestClient, ctx: Context) -> None:
    """Calling stop-all repeatedly when already stopped has no idempotency check or rate limit, bloating events."""
    guest = new_guest(web, "127.0.12.3")
    with ctx.db.tx() as c:
        before = len(rows(c, "SELECT seq FROM events WHERE type = 'own_work_stopped'"))
    for _ in range(20):
        guest.post("/v1/stop-all").raise_for_status()
    with ctx.db.tx() as c:
        after = len(rows(c, "SELECT seq FROM events WHERE type = 'own_work_stopped'"))
    assert after - before == 1, f"Repeated stop-all wrote {after - before} duplicate audit events"
