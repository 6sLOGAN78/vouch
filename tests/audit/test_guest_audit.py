"""Audit tests for guest accounts (POST /v1/auth/guest)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from fastapi.testclient import TestClient

from tests.api.test_network import ask, new_agent
from tests.audit.conftest import Clock, new_guest
from vouch_server.context import Context

SignIn = Callable[..., TestClient]


def test_guest_does_not_have_more_monitoring_access_than_signed_up_member(
    web: TestClient, sign_in: SignIn
) -> None:
    """Authorization inversion: a signed-up user gets 403 ADMIN_ONLY, while an unauthenticated guest gets 200."""
    member = sign_in("member")
    guest = new_guest(web, "127.0.11.2")
    assert member.get("/v1/monitoring").status_code == 403
    assert guest.get("/v1/monitoring").status_code == 403


def test_guest_cannot_claim_permanent_owner_or_deploy_unbounded_hosted_agents(
    web: TestClient, ctx: Context
) -> None:
    """A single ephemeral guest can squat an owner name forever and write unbounded hosted agent files on disk."""
    guest = new_guest(web, "127.0.11.3")
    owner_reply = guest.post("/v1/owners", json={"name": "squatted-co"})
    if owner_reply.status_code == 201:
        created = 0
        for i in range(15):
            r = guest.post(
                "/v1/my/hosted-agents",
                json={
                    "name": f"squatted-co/bot-{i}",
                    "skill": "trip.break",
                    "model": "openai/gpt-6-luna",
                    "instructions": "Check every card carefully.",
                },
            )
            if r.status_code == 201:
                created += 1
        hosted_files = list(Path(ctx.settings.hosted_dir).glob("*.json"))
        assert created < 15, f"Guest deployed {created} hosted agents ({len(hosted_files)} files on disk) with no cap"
    assert owner_reply.status_code in (403, 409)


def test_single_ip_cannot_bypass_five_open_jobs_limit_by_minting_guests(
    web: TestClient, sign_in: SignIn, tmp_path: Path, clock: Clock
) -> None:
    """_not_too_many limits one user to 5 active jobs, but one IP can mint 4 guests to open 20 concurrent jobs."""
    maker = new_agent(web, sign_in, tmp_path, clock, "plan-co", "trip.plan")
    for _ in range(4):
        maker.step()

    opened = 0
    for _ in range(4):
        g = new_guest(web, "127.0.11.4")
        for _ in range(5):
            if ask(g).get("id"):
                opened += 1
    assert opened <= 5, f"Single IP opened {opened} concurrent jobs by rotating guest accounts"
