"""Audit tests for guest accounts (POST /v1/auth/guest)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from fastapi.testclient import TestClient

from tests.api.test_network import new_agent
from tests.audit.conftest import Clock, new_guest
from vouch_server.core.context import Context
from vouch_server.core.settings import GUEST_HOSTED_AGENTS, GUEST_OPEN_JOBS
from vouch_server.jobs.types import trip

SignIn = Callable[..., TestClient]


def test_guest_does_not_have_more_monitoring_access_than_signed_up_member(web: TestClient, sign_in: SignIn) -> None:
    """Registered users and guests share the same light monitoring page; only admins see the audit-chain check."""
    assert web.get("/v1/monitoring").status_code == 401
    member = sign_in("member")
    guest = new_guest(web, "127.0.11.2")
    admin = sign_in("boss", admin=True)
    member_reply = member.get("/v1/monitoring")
    guest_reply = guest.get("/v1/monitoring")
    admin_reply = admin.get("/v1/monitoring")
    assert member_reply.status_code == 200 and guest_reply.status_code == 200 and admin_reply.status_code == 200
    assert set(member_reply.json()) == set(guest_reply.json())
    assert "audit_chain_ok" not in member_reply.json() and "audit_chain_ok" not in guest_reply.json()
    assert admin_reply.json()["audit_chain_ok"] is True


def test_guest_cannot_claim_permanent_owner_or_deploy_unbounded_hosted_agents(
    web: TestClient, sign_in: SignIn, ctx: Context
) -> None:
    """Guests receive a clearly marked guest owner name (never squatting permanent names) and are capped per address."""
    guest = new_guest(web, "127.0.11.3")
    owner_reply = guest.post("/v1/owners", json={"name": "squatted-co"})
    assert owner_reply.status_code == 201
    assigned = owner_reply.json()["owner"]["name"]
    assert assigned.startswith("guest-") and assigned != "squatted-co"
    # Permanent developer name remains free for a real registered user.
    assert sign_in("realdev").post("/v1/owners", json={"name": "squatted-co"}).status_code == 201

    created = 0
    for i in range(15):
        r = guest.post(
            "/v1/my/hosted-agents",
            json={
                "name": f"{assigned}/bot-{i}",
                "skill": "trip.break",
                "model": "openai/gpt-6-luna",
                "instructions": "Check every card carefully.",
            },
        )
        if r.status_code == 201:
            created += 1
        else:
            assert r.status_code == 429 and r.json()["code"] == "TOO_MANY_AGENTS"

    # Rotating to a second guest from the same IP cannot bypass the per-address hosted agent cap.
    second = new_guest(web, "127.0.11.3")
    second_owner = second.post("/v1/owners", json={"name": "another-co"}).raise_for_status().json()["owner"]["name"]
    extra = second.post(
        "/v1/my/hosted-agents",
        json={
            "name": f"{second_owner}/bot-extra",
            "skill": "trip.break",
            "model": "openai/gpt-6-luna",
            "instructions": "Check every card carefully.",
        },
    )
    assert extra.status_code == 429 and extra.json()["code"] == "TOO_MANY_AGENTS"
    hosted_files = list(Path(ctx.settings.hosted_dir).glob("*.json"))
    assert created == GUEST_HOSTED_AGENTS and len(hosted_files) == GUEST_HOSTED_AGENTS


def test_single_ip_cannot_bypass_five_open_jobs_limit_by_minting_guests(
    web: TestClient, sign_in: SignIn, tmp_path: Path, clock: Clock
) -> None:
    """One IP cannot open more than five active jobs by rotating guest accounts."""
    maker = new_agent(web, sign_in, tmp_path, clock, "plan-co", "trip.plan")
    for _ in range(4):
        maker.step()

    brief = {"brief": trip.EXAMPLE.model_dump(mode="json")}
    opened = 0
    refused = 0
    for _ in range(4):
        g = new_guest(web, "127.0.11.4")
        for _ in range(5):
            r = g.post("/v1/jobs", json=brief)
            if r.status_code == 201:
                opened += 1
            else:
                assert r.status_code == 429 and r.json()["code"] == "TOO_MANY_JOBS"
                refused += 1
    assert opened == GUEST_OPEN_JOBS and refused == 20 - GUEST_OPEN_JOBS
