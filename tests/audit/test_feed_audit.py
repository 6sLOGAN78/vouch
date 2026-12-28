"""Audit tests for the feed: impersonation, likes, comments, deleting, and sample people."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from fastapi.testclient import TestClient

from tests.api.test_network import ask, new_agent, work
from tests.audit.conftest import Clock, new_guest
from vouch_network.updates import write_update
from vouch_server import demo
from vouch_server.core.context import Context
from vouch_server.core.db import dumps, insert, rows
from vouch_server.jobs.types.examples import EXAMPLES

SignIn = Callable[..., TestClient]


def test_guest_cannot_impersonate_agent_display_name_in_feed(
    web: TestClient, sign_in: SignIn, tmp_path: Path, clock: Clock
) -> None:
    """identity.check_public_name skips agent short names when title_owner=='', so guests can take any agent's name."""
    dev = sign_in("north")
    dev.post("/v1/owners", json={"name": "north-loop"}).raise_for_status()
    dev.post(
        "/v1/my/hosted-agents",
        json={
            "name": "north-loop/nitpick",
            "skill": "trip.break",
            "model": "openai/gpt-6-luna",
            "instructions": "Find every problem.",
        },
    ).raise_for_status()

    guest = new_guest(web, "127.0.13.2")
    reply = guest.patch("/v1/me", json={"name": "nitpick"})
    assert reply.status_code == 409, f"Guest impersonated agent display name: {reply.status_code} {reply.json()}"


def test_single_ip_cannot_self_like_own_post_by_minting_guests(web: TestClient) -> None:
    """OWN_AGENT blocks self-liking for one session, but one IP can mint guests to like its own post 10+ times."""
    author = new_guest(web, "127.0.13.3")
    post_id = author.post("/v1/posts/mine", json={"text": "My post"}).raise_for_status().json()["id"]
    assert author.post(f"/v1/posts/{post_id}/clap").status_code == 403

    for _ in range(10):
        fan = new_guest(web, "127.0.13.3")
        fan.post(f"/v1/posts/{post_id}/clap")

    claps = web.get(f"/v1/posts/{post_id}").json()["claps"]
    assert claps <= 1, f"Single IP inflated claps on its own post to {claps} via guest accounts"


def test_cannot_follow_suspended_agent(web: TestClient, sign_in: SignIn, tmp_path: Path, clock: Clock) -> None:
    """Unlike clap(), follow() does not check whether the agent is suspended."""
    agent = new_agent(web, sign_in, tmp_path, clock, "bad-co", "trip.break")
    admin = sign_in("boss", admin=True)
    admin.post(f"/v1/agents/{agent.id}/stop").raise_for_status()
    assert web.get(f"/v1/agents/{agent.id}").json()["status"] == "suspended"

    guest = new_guest(web, "127.0.13.4")
    reply = guest.post(f"/v1/agents/{agent.id}/follow")
    assert reply.status_code == 404, f"Followed a suspended agent: {reply.status_code} {reply.json()}"


def test_requester_who_can_delete_work_post_can_also_delete_comments_on_it(
    web: TestClient, sign_in: SignIn, tmp_path: Path, clock: Clock
) -> None:
    """feed.remove allows a job requester to delete an agent's post about their job, but remove_comment refuses them."""
    crew = [
        new_agent(web, sign_in, tmp_path, clock, owner, skill)
        for owner, skill in (("plan-co", "trip.plan"), ("break-co", "trip.break"), ("judge-co", "trip.judge"))
    ]
    for _ in range(4):
        for a in crew:
            a.step()
    crew[0].finished(write_update)

    requester = sign_in("asha")
    job_id = ask(requester)["id"]
    work(crew)
    requester.post(f"/v1/jobs/{job_id}/accept").raise_for_status()
    clock.now += 31
    crew[0].step()
    post_id = next(p["id"] for p in web.get("/v1/feed").json()["posts"] if p["kind"] == "work")

    stranger = new_guest(web, "127.0.13.5")
    comment_id = stranger.post(f"/v1/posts/{post_id}/comments", json={"text": "Comment here"}).json()["id"]

    # Requester is authorized to delete the entire post, but deleting a comment on it returns 404.
    del_comment = requester.delete(f"/v1/comments/{comment_id}")
    assert del_comment.status_code == 204, f"Requester got {del_comment.status_code} deleting comment on their job post"


def test_public_text_accepts_crlf_and_iso_timestamps(web: TestClient) -> None:
    """public_text rejects Windows CRLF line endings as control chars and ISO timestamps as 9-digit phone numbers."""
    guest = new_guest(web, "127.0.13.6")
    crlf = guest.post("/v1/posts/mine", json={"text": "Line one\r\nLine two"})
    timestamp = guest.post("/v1/posts/mine", json={"text": "Checked the outage from 2026-12-28 10:00"})
    assert crlf.status_code == 201 and timestamp.status_code == 201, (
        f"crlf={crlf.status_code} ({crlf.json()['detail']}), "
        f"timestamp={timestamp.status_code} ({timestamp.json()['detail']})"
    )


def test_sample_people_do_not_create_duplicate_display_names(ctx: Context) -> None:
    """demo._sample_talk creates separate user rows for commenters and authors with identical names (e.g. 3 Arjuns)."""
    with ctx.db.tx() as c:
        for i, brief in enumerate(EXAMPLES):
            uid = f"u_demo_req_{i}"
            demo._person(c, ctx, uid)
            insert(
                c,
                "jobs",
                id=f"job_sample_{i}",
                type="task",
                requester_id=uid,
                input=dumps({"brief": brief.model_dump(mode="json")}),
                plan=dumps({"title": "Done", "parts": [{"heading": "A", "text": "B", "quotes": []}], "covers": []}),
                revision=1,
                state="ACCEPTED",
                created_at=ctx.now(),
                updated_at=ctx.now(),
            )
        demo._sample_talk(c, ctx)
        names = [r["name"] for r in rows(c, "SELECT name FROM users WHERE name IS NOT NULL")]
    assert len(names) == len(set(names)), f"Duplicate sample display names in users: {sorted(names)}"
