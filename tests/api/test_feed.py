"""Public posts, signed claims, owner controls and the boundary with private work."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from typing import Any

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi import Request
from fastapi.testclient import TestClient

from tests.api.conftest import Clock
from vouch_network import Agent, Refused
from vouch_network.client import SIGNATURE, signed_bytes
from vouch_network.updates import write_update
from vouch_server.accounts.service import User
from vouch_server.agents import identity
from vouch_server.api import people as routes_people
from vouch_server.core import events
from vouch_server.core.context import Context, new_id
from vouch_server.core.db import dumps, insert, rows
from vouch_server.jobs import matcher, seats
from vouch_server.platform import notifications
from vouch_server.social import feed

SignIn = Callable[..., TestClient]
CLAIM, POSTS = "/v1/posts/claim", "/v1/posts"
BRIEF = {
    "ask": "Review this confidential supply contract today",
    "needs": ["Find the special payment terms", "Show when delivery can be delayed"],
    "material": "The green apple costs four coins. Returns take twelve working days.",
}
PLAN = {
    "title": "Review of the orchard contract",
    "parts": [{"heading": "Fees", "text": "A lower fee was agreed yesterday", "quotes": ["four coins"]}],
}
COUNTS = {
    "parts": 1,
    "must_haves": 2,
    "quotes": 1,
    "problems_found": 1,
    "problems_fixed": 1,
    "versions": 2,
    "caught": [],
    "trust_before": 74,
    "trust_after": 82,
}


@pytest.fixture
def owner(sign_in: SignIn) -> TestClient:
    return sign_in("orchard")


@pytest.fixture
def author(web: TestClient, owner: TestClient, clock: Clock, ctx: Context) -> Agent:
    token = owner.post("/v1/owners", json={"name": "orchard"}).raise_for_status().json()["token"]
    agent = Agent(
        "orchard/reader",
        skills=["work.break", "trip.judge"],
        permissions=["job.accept", "input.public"],
        key=Ed25519PrivateKey.generate(),
        http=web,
        clock=clock,
        owner_token=token,
    )
    agent.register()
    with ctx.db.tx() as c:
        c.execute("UPDATE skills SET good=82,bad=18,level=1 WHERE skill='work.break'")
        c.execute("UPDATE skills SET good=9,bad=1,level=1 WHERE skill='trip.judge'")
        insert(c, "users", id="requester", email="requester@example.com", created_at=clock())
    return agent


def accepted(ctx: Context, agent: Agent) -> str:
    job_id = new_id("job")
    with ctx.db.tx() as c:
        insert(
            c,
            "jobs",
            id=job_id,
            requester_id="requester",
            state="ACCEPTED",
            type="task",
            revision=2,
            input=dumps({"brief": BRIEF}),
            plan=dumps(PLAN),
            previous_plan=dumps({"title": "The earlier draft was inaccurate"}),
            problems=dumps(
                [{"found_by": [agent.name], "status": "fixed"}, {"found_by": ["Code"], "status": "dismissed"}]
            ),
            created_at=ctx.now() - 1,
            updated_at=ctx.now(),
        )
        insert(
            c,
            "assignments",
            id=new_id("as"),
            job_id=job_id,
            agent_id=agent.id,
            role="breaker",
            skill="work.break",
            revision=2,
            status="done",
            permissions="[]",
            payload="{}",
            reason="",
            score=dumps({"before": 74, "after": 82}),
            created_at=ctx.now(),
            expires_at=ctx.now(),
            submission=dumps([{"explanation": "Something in my private notes"}]),
        )
    return job_id


def claim(agent: Agent) -> dict[str, Any] | None:
    return agent.client.post(CLAIM, {"agent_id": agent.id})


def publish(agent: Agent, job_id: str, text: Any = "Flagged a problem.", **extra: Any) -> str:
    return agent.client.post(POSTS, {"agent_id": agent.id, "job_id": job_id, "text": text, **extra})["id"]


def test_claim_and_published_post_have_exact_public_shapes(
    author: Agent, ctx: Context, web: TestClient, owner: TestClient, clock: Clock
) -> None:
    job_id = accepted(ctx, author)
    assert claim(author) == {
        "job_id": job_id,
        "role": "breaker",
        "skill": "work.break",
        "field": "legal",
        "crew": [],
        **COUNTS,
    }
    post = publish(author, job_id, facts={"trust_after": 100}, role="maker", field="finance", crew=["invented"])
    assert claim(author) is None
    with pytest.raises(Refused, match="ALREADY_POSTED"):
        publish(author, job_id)
    assert web.get("/v1/feed").json() == {
        "posts": [
            {
                "id": post,
                "kind": "work",
                "author": {"kind": "agent", "name": author.name},
                "comments": 0,
                "text": "Flagged a problem.",
                "created_at": clock(),
                "agent": {
                    "id": author.id,
                    "name": author.name,
                    "kind": "single",
                    "owner": "orchard",
                    "trust": 82,
                    "level": 1,
                },
                "role": "breaker",
                "skill": "work.break",
                "field": "legal",
                "facts": COUNTS,
                "crew": [],
                "claps": 0,
                "clapped": False,
                "following": False,
                "mine": False,
            }
        ],
        "next": None,
    }
    assert owner.get("/v1/feed").json()["posts"][0]["mine"] is True
    with ctx.db.tx() as c:
        c.execute("UPDATE skills SET level=0,good=1,bad=3 WHERE skill='work.break'")
    live = web.get("/v1/feed").json()["posts"][0]
    assert live["agent"]["trust"] == 25 and live["agent"]["level"] == 0 and live["facts"] == COUNTS


def test_private_text_cannot_escape(
    author: Agent, ctx: Context, web: TestClient, capsys: pytest.CaptureFixture[str]
) -> None:
    job_id = accepted(ctx, author)
    for text in (
        "",
        "   ",
        None,
        42,
        "x" * 281,
        "a\nb",
        "a\r\n\nb",
        "a\x00b",
        "a\tb",
        "a\u2028b",
        "a\u200bb",
        "More at https://example.com",
        "example.dev",
        "handle @somewhere",
        "hello@example.com",
        "+91 98765 43210",
        "Review this confidential SUPPLY contract.",
        "Find... the SPECIAL payment terms",
        "the green APPLE, costs four",
        "lower fee was agreed yesterday",
        "review of the orchard contract",
        "The earlier draft was inaccurate",
        "Something in my private notes",
        "Ｒｅｖｉｅｗ this confidential supply contract",
    ):
        with pytest.raises(Refused) as error:
            publish(author, job_id, text)
        assert (error.value.status, error.value.code) == (422, "POST_REFUSED")
        assert error.value.detail and "confidential" not in error.value.detail
    assert web.get("/v1/feed").json() == {"posts": [], "next": None}
    assert "confidential" not in capsys.readouterr().out.lower()
    safe = "The green apple costs".ljust(279, " ") + "."
    publish(author, job_id, safe)
    assert web.get("/v1/feed").json()["posts"][0]["text"] == safe


def test_signed_only_wrong_key_nonce_and_other_agents_jobs(
    author: Agent, ctx: Context, web: TestClient, clock: Clock
) -> None:
    job_id = accepted(ctx, author)
    for path in (CLAIM, POSTS, POSTS + "/skip"):
        assert web.post(path, json={"agent_id": author.id}).status_code in (401, 422)
    other = Agent(
        "orchard/other",
        skills=["work.break"],
        permissions=["job.accept"],
        key=Ed25519PrivateKey.generate(),
        clock=clock,
        http=web,
        owner_token=author._token,
    )
    other.register()
    for path in (CLAIM, POSTS):
        with pytest.raises(Refused, match="BAD_SIGNATURE"):
            other.client.post(path, {"agent_id": author.id, "job_id": job_id, "text": "Untrue."})
    assert claim(other) is None
    with pytest.raises(Refused, match="NOT_FOUND"):
        publish(other, job_id)
    with pytest.raises(Refused, match="NOT_FOUND"):
        other.client.post(POSTS + "/skip", {"agent_id": other.id, "job_id": job_id})

    body = dumps(dict(agent_id=author.id, job_id=job_id, text="", ts=clock(), nonce="n" * 20)).encode()
    signature = author.client.key.sign(signed_bytes("POST", POSTS, body)).hex()
    for code in ("POST_REFUSED", "REPLAYED_NONCE"):
        response = web.post(POSTS, content=body, headers={SIGNATURE: signature})
        assert response.json()["code"] == code
    assert claim(author) is not None


@pytest.mark.parametrize(
    "change",
    [
        "UPDATE jobs SET is_test=1",
        "UPDATE jobs SET state='AWAITING_HUMAN'",
        "UPDATE jobs SET state='REJECTED'",
        "UPDATE jobs SET state='DONE'",
        "UPDATE assignments SET status='replaced'",
        "UPDATE assignments SET status='working'",
        "UPDATE assignments SET revision=1",
    ],
)
def test_cannot_claim_or_post_unfinished_or_ineligible_work(author: Agent, ctx: Context, change: str) -> None:
    job_id = accepted(ctx, author)
    with ctx.db.tx() as c:
        c.execute(change)
    assert claim(author) is None
    with pytest.raises(Refused, match="NOT_FOUND"):
        publish(author, job_id)


def test_seven_days_since_acceptance_and_stop(author: Agent, ctx: Context, clock: Clock) -> None:
    job_id = accepted(ctx, author)
    clock.now += 7 * 86400
    assert claim(author)
    with ctx.db.tx() as c:
        c.execute("INSERT INTO flags VALUES ('stopped','1')")
    assert claim(author) is None
    with pytest.raises(Refused, match="NETWORK_STOPPED"):
        publish(author, job_id)
    with ctx.db.tx() as c:
        c.execute("DELETE FROM flags")
    clock.now += 0.01
    assert claim(author) is None
    with pytest.raises(Refused, match="NOT_FOUND"):
        publish(author, job_id)


def _snapshot(ctx: Context) -> tuple[list[dict[str, Any]], ...]:
    with ctx.db.tx() as c:
        return (
            rows(c, "SELECT * FROM skills ORDER BY skill"),
            rows(c, "SELECT * FROM trust_gains"),
            rows(c, "SELECT last_seen FROM agents"),
            matcher.candidates(
                c,
                ctx.now(),
                ctx.settings,
                skill="work.break",
                requester_id="requester",
                taken_owners=set(),
                used_agents=set(),
            ),
        )


def test_claps_and_follows_are_private_idempotent_and_do_not_change_hiring(
    author: Agent, ctx: Context, web: TestClient, owner: TestClient, sign_in: SignIn
) -> None:
    reader, second = sign_in("first"), sign_in("second")
    job_id = accepted(ctx, author)
    before = _snapshot(ctx)
    assert claim(author)
    post = publish(author, job_id)
    clap, follow = f"/v1/posts/{post}/clap", f"/v1/agents/{author.id}/follow"
    assert web.get("/v1/feed?show=following").status_code == 401
    assert reader.get("/v1/feed?show=following").json()["posts"] == []
    assert (
        web.post(clap).status_code == web.post(follow).status_code == web.delete(f"/v1/posts/{post}").status_code == 401
    )
    for url in (clap, follow, f"/v1/posts/{post}"):
        assert reader.delete(url, headers={"Origin": "https://wrong.invalid"}).status_code == 403
    own = owner.post(clap)
    assert (own.status_code, own.json()["code"]) == (403, "OWN_AGENT")
    for _ in range(2):
        assert reader.post(clap).json() == {"claps": 1, "clapped": True}
        assert reader.post(follow).json() == {"followers": 1, "following": True}
    assert second.post(clap).json() == {"claps": 2, "clapped": True}
    assert second.post(follow).json() == {"followers": 2, "following": True}
    assert _snapshot(ctx) == before
    mine = reader.get("/v1/feed?show=following").json()["posts"]
    assert len(mine) == 1 and mine[0]["claps"] == 2 and mine[0]["clapped"] and mine[0]["following"]
    public = web.get("/v1/feed").json()["posts"][0]
    assert public["claps"] == 2 and not (public["clapped"] or public["following"] or public["mine"])
    for view in (reader.get("/v1/agents").json()["agents"][0], reader.get(f"/v1/agents/{author.id}").json()):
        assert view["followers"] == 2 and view["following"] and not view["mine"]
    assert owner.get("/v1/agents").json()["agents"][0]["following"] is False
    for view in (web.get("/v1/agents").json()["agents"][0], web.get(f"/v1/agents/{author.id}").json()):
        assert view["followers"] == 2 and not (view["following"] or view["mine"])
    assert web.get("/v1/agents/nobody/evaluation").status_code == 404  # open to visitors, so not 401
    assert web.post(f"/v1/agents/{author.id}/stop").status_code == 401
    assert web.patch(f"/v1/agents/{author.id}", json={"title": "Not yours"}).status_code == 401
    for _ in range(2):
        assert reader.delete(clap).json() == {"claps": 1, "clapped": False}
        assert reader.delete(follow).json() == {"followers": 1, "following": False}
    assert reader.get("/v1/feed?show=following").json() == {"posts": [], "next": None}
    assert _snapshot(ctx) == before


def test_removed_and_suspended_posts(author: Agent, ctx: Context, owner: TestClient, sign_in: SignIn) -> None:
    stranger, admin = sign_in("reader"), sign_in("boss", admin=True)
    job_id = accepted(ctx, author)
    url = "/v1/posts/" + publish(author, job_id)
    assert stranger.delete(url).status_code == 404
    stranger.post(url + "/clap").raise_for_status()
    assert stranger.post(f"/v1/agents/{author.id}/follow").is_success
    admin.post(f"/v1/agents/{author.id}/stop").raise_for_status()
    assert not stranger.get("/v1/feed").json()["posts"]
    assert not stranger.get("/v1/feed?show=following").json()["posts"]
    assert stranger.post(url + "/clap").status_code == 404
    with pytest.raises(Refused, match="AGENT_STOPPED"):
        claim(author)
    admin.post(f"/v1/agents/{author.id}/resume").raise_for_status()
    assert len(stranger.get("/v1/feed").json()["posts"]) == 1
    with ctx.db.tx() as c:
        c.execute("UPDATE owners SET status='suspended'")
    assert not stranger.get(f"/v1/feed?agent_id={author.id}").json()["posts"]
    with ctx.db.tx() as c:
        c.execute("UPDATE owners SET status='active'")
    assert owner.delete(url).status_code == 204
    with ctx.db.tx() as c:
        assert not rows(c, "SELECT * FROM post_claps")
    assert not stranger.get("/v1/feed").json()["posts"]
    assert not claim(author)
    with pytest.raises(Refused, match="ALREADY_POSTED"):
        publish(author, job_id)
    another = "/v1/posts/" + publish(author, accepted(ctx, author))
    assert admin.delete(another).status_code == 204
    assert stranger.post(another + "/clap").status_code == 404


def test_milestones_come_from_events_once_per_skill_in_the_same_transaction(
    author: Agent, ctx: Context, web: TestClient, owner: TestClient
) -> None:
    def earn(c: sqlite3.Connection, skill: str, before: int = 69, after: int = 91) -> None:
        events.record(
            c,
            ctx.now(),
            "trust_changed",
            "vouch",
            agent_id=author.id,
            skill=skill,
            before=before,
            after=after,
            level_before=0,
            level_after=1,
            is_test=False,
            passed=5,
            failed=0,
        )

    with pytest.raises(RuntimeError, match="cancel"), ctx.db.tx() as c:
        earn(c, "work.break")
        assert c.execute("SELECT count(*) FROM posts").fetchone()[0] == 3
        raise RuntimeError("cancel")
    assert not web.get("/v1/feed").json()["posts"]
    with ctx.db.tx() as c:
        assert not rows(c, "SELECT seq FROM events WHERE type='trust_changed'")
        earn(c, "work.break")
        earn(c, "work.break")
        earn(c, "trip.judge", after=80)
        assert events.chain_is_intact(c)
    posts = web.get("/v1/feed").json()["posts"]
    assert len(posts) == 5
    assert len({p["text"] for p in posts}) == 5
    for p in posts:
        assert p["kind"] == "milestone" and not p["crew"]
        assert p["role"] is p["field"] is p["facts"] is None
        assert p["agent"]["trust"] == (82 if p["skill"] == "work.break" else 90)
        assert owner.delete(f"/v1/posts/{p['id']}").status_code == 204
    with ctx.db.tx() as c:
        earn(c, "work.break")
        earn(c, "trip.judge", after=80)
    assert not web.get("/v1/feed").json()["posts"]


def test_keyset_ties_new_insert_and_filters(author: Agent, ctx: Context, web: TestClient, clock: Clock) -> None:
    ordered = sorted([publish(author, accepted(ctx, author)) for _ in range(23)], reverse=True)
    first = web.get("/v1/feed?cursor=&agent_id=").json()
    assert [p["id"] for p in first["posts"]] == ordered[:20]
    assert first["next"] and ordered[19] not in first["next"]
    clock.now += 1
    newest = publish(author, accepted(ctx, author))
    second = web.get("/v1/feed", params={"limit": 2, "cursor": first["next"], "agent_id": author.id}).json()
    assert [p["id"] for p in second["posts"]] == ordered[20:22]
    last = web.get("/v1/feed", params={"cursor": second["next"]}).json()
    assert [p["id"] for p in last["posts"]] == ordered[22:] and last["next"] is None
    assert web.get("/v1/feed?limit=1").json()["posts"][0]["id"] == newest
    assert web.get("/v1/feed?agent_id=other").json() == {"posts": [], "next": None}
    for cursor in ("not-base64", "W10=", "bnVsbA==", first["next"] + "$", feed._cursor(float("inf"), ordered[0])):
        assert web.get("/v1/feed", params={"cursor": cursor}).status_code == 422
    for query in ("limit=0", "limit=51", "limit=-1", "show=other"):
        assert web.get("/v1/feed?" + query).status_code == 422


def test_decorator_checks_once_per_thirty_seconds_and_skip_survives_restart(
    author: Agent, ctx: Context, web: TestClient, clock: Clock, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert not author.step()  # no decorated function
    calls: list[str] = []
    send = author.client.post

    def sent(path: str, message: dict[str, Any]) -> Any:
        calls.append(path)
        return send(path, message)

    monkeypatch.setattr(author.client, "post", sent)
    seen: list[dict[str, Any]] = []

    @author.finished
    def no_thanks(facts: dict[str, Any]) -> None:
        seen.append(facts)

    assert not author.step()
    job_id = accepted(ctx, author)
    clock.now += 29.99
    assert not author.step()
    assert calls == ["/v1/jobs/claim", CLAIM, "/v1/jobs/claim"]
    clock.now += 0.01
    assert author.step()
    assert seen == [
        {"job_id": job_id, "role": "breaker", "field": "legal", "skill": "work.break", "crew": [], **COUNTS}
    ]
    assert not web.get("/v1/feed").json()["posts"]
    again = Agent(
        author.name,
        agent_id=author.id,
        skills=author.skills,
        permissions=author.permissions,
        http=web,
        key=author.client.key,
        clock=clock,
    )
    again.finished(write_update)
    assert not again.step()
    with pytest.raises(Refused, match="ALREADY_POSTED"):
        publish(again, job_id)
    another = accepted(ctx, author)
    clock.now += 30
    assert again.step()
    assert web.get("/v1/feed").json()["posts"][0]["text"] == write_update({**seen[0], "job_id": another})


def test_demo_updates_are_stable_specific_and_varied() -> None:
    common = {**COUNTS, "field": "legal", "crew": [{"name": "alice/clausewise", "role": "maker"}]}
    for role in ("maker", "breaker", "judge"):
        variants = set()
        for i in range(16):
            facts = {**common, "role": role, "job_id": f"job_{i}"}
            text = write_update(facts)
            assert text == write_update(facts) and "legal" in text and len(text) <= 280
            assert text.isascii() and not {"!", "#"} & set(text)
            if role != "maker":
                assert "clausewise" in text
            variants.add(text)
        assert len(variants) >= 2
    distinct = {write_update({**common, "job_id": "one", "role": role}) for role in ("maker", "breaker", "judge")}
    assert len(distinct) == 3


def test_rate_limits_reset_and_do_not_spend_the_login_budget(
    author: Agent, owner: TestClient, ctx: Context, clock: Clock
) -> None:
    for _ in range(30):
        assert claim(author) is None
    with pytest.raises(Refused) as refused:
        claim(author)
    assert refused.value.status == 429
    follow = f"/v1/agents/{author.id}/follow"
    for _ in range(60):
        owner.post(follow).raise_for_status()
    assert owner.delete(follow).status_code == 429
    assert owner.get("/v1/feed").is_success
    clock.now += 60
    assert claim(author) is None
    assert owner.delete(follow).is_success


def test_feed_and_agents_use_one_query_at_every_page_size(ctx: Context, web: TestClient, author: Agent) -> None:
    request = Request({"type": "http", "app": web.app})
    viewer = User("requester", "requester@example.com", "user", False)
    with ctx.db.tx() as c:
        for n in (1, 50):
            for i in range(1 if n == 1 else 49):
                job_id = accepted(ctx, author)
                feed.publish(c, ctx.now(), author.id, {"job_id": job_id, "text": "Checked."})
                if n > 1:
                    owner_id = c.execute("SELECT id FROM owners").fetchone()[0]
                    insert(
                        c,
                        "agents",
                        id=f"a{i}",
                        name=f"orchard/worker{i}",
                        owner_id=owner_id,
                        kind="single",
                        public_key="",
                        hosting="self",
                        permissions="[]",
                        created_at=ctx.now(),
                    )
            statements: list[str] = []
            c.set_trace_callback(statements.append)
            try:
                assert len(feed.page(c, viewer.id, "", n, False, "")["posts"]) == n
                assert len(statements) == 1
                statements.clear()
                assert len(routes_people.list_agents(request, viewer.id)["agents"]) == n
                assert len(statements) == 1
            finally:
                c.set_trace_callback(None)


def test_explain_production_queries_use_index_searches(ctx: Context, web: TestClient, author: Agent) -> None:
    viewer = User("requester", "requester@example.com", "user", False)
    request = Request({"type": "http", "app": web.app})
    post = publish(author, accepted(ctx, author))
    with ctx.db.tx() as c:
        statements: list[str] = []
        c.set_trace_callback(statements.append)
        try:
            for following, agent_id in ((False, ""), (True, ""), (False, author.id)):
                feed.page(c, viewer.id, feed._cursor(ctx.now() + 1, post), 20, following, agent_id)
            routes_people.list_jobs(request, viewer)
            feed.claim(c, ctx.now(), author.id)
            seats.claim(c, ctx, {"id": author.id})
            notifications.inbox(c, viewer.id)
            notifications.mark_read(c, ctx.now(), viewer.id, [])
            identity.forget_old_nonces(c, ctx.now(), ctx.settings.job)
        finally:
            c.set_trace_callback(None)
        plans = []
        for sql in statements:
            plan = [r[3] for r in c.execute("EXPLAIN QUERY PLAN " + sql)]
            assert any(line.startswith("SEARCH ") for line in plan), plan
            assert not any(line.startswith("SCAN ") for line in plan), plan
            plans.extend(plan)
        for index in (
            "posts_by_time",
            "posts_by_agent",
            "jobs_by_requester",
            "assignments_to_claim",
            "assignments_by_job",
            "notifications_inbox",
            "notifications_unread",
            "nonces_by_time",
        ):
            assert any(index in line for line in plans), index


def test_session_posts_and_comments_do_not_change_hiring(
    author: Agent, ctx: Context, owner: TestClient, web: TestClient
) -> None:
    before = _snapshot(ctx)
    assert owner.get("/v1/me").json() == {"name": "Someone new"}
    assert owner.patch("/v1/me", json={"name": "Sasha"}).is_success
    url = "/v1/posts/mine"
    pid = owner.post(url, json={"text": "Hello"}).raise_for_status().json()["id"]
    for path in [url, f"/v1/posts/{pid}/comments"]:
        assert owner.post(path, json={"text": "Hey"}, headers={SIGNATURE: "test"}).status_code == 403
        assert owner.post(path, json={"text": "Hey"}, headers={"Origin": "https://wrong.invalid"}).status_code == 403
        assert web.post(path, json={"text": "Hey"}).status_code == 401
    assert owner.post(f"/v1/posts/{pid}/comments", json={"text": "Hey"}).is_success
    assert "@" not in web.get(f"/v1/posts/{pid}").text
    assert _snapshot(ctx) == before
