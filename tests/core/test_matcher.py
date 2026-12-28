"""Hiring: score = 0.8 * trust/100 + 0.2 * (1 - open/max). Every excluded candidate keeps its reason."""

from __future__ import annotations

import pytest

from tests.core.conftest import Net
from vouch_server.core.context import new_id
from vouch_server.core.db import insert
from vouch_server.core.settings import Settings
from vouch_server.jobs import matcher

SETTINGS = Settings()
ASKER = "u_asha"


def rank(net: Net, *, requester: str = ASKER, taken: set[str] | None = None) -> list[dict]:
    with net.ctx.db.tx() as c:
        return matcher.candidates(
            c,
            net.time,
            SETTINGS,
            skill="trip.plan",
            requester_id=requester,
            taken_owners=taken or set(),
            used_agents=set(),
        )


def owner_id(net: Net, name: str) -> str:
    return net.row("SELECT id FROM owners WHERE name = ?", name)["id"]


def set_last_seen(net: Net, agent_id: str, ts: float) -> None:
    with net.ctx.db.tx() as c:
        c.execute("UPDATE agents SET last_seen = ? WHERE id = ?", (ts, agent_id))


def set_status(net: Net, agent_id: str, status: str) -> None:
    with net.ctx.db.tx() as c:
        c.execute("UPDATE agents SET status = ? WHERE id = ?", (status, agent_id))


def open_jobs(net: Net, agent_id: str, count: int) -> None:
    """Gives the agent `count` open assignments, each on its own job."""
    with net.ctx.db.tx() as c:
        for _ in range(count):
            job_id = new_id("job")
            insert(
                c,
                "jobs",
                id=job_id,
                type="trip",
                requester_id="u_ravi",
                input="{}",
                state="WORKING",
                created_at=net.time,
                updated_at=net.time,
            )
            insert(
                c,
                "assignments",
                id=new_id("as"),
                job_id=job_id,
                revision=0,
                agent_id=agent_id,
                role="maker",
                skill="trip.plan",
                permissions="[]",
                payload="{}",
                status="working",
                reason="",
                created_at=net.time,
                expires_at=net.time + 90,
            )


def by_name(ranked: list[dict], name: str) -> dict:
    return next(r for r in ranked if r["name"] == name)


def test_a_less_busy_agent_beats_a_more_trusted_one(net: Net) -> None:
    # A: trust 9/(9+1) = 90. Open 3 of 4, so capacity 1 - 3/4 = 0.25.
    #    score = 0.8 * 0.90 + 0.2 * 0.25 = 0.72 + 0.05 = 0.77
    # B: trust 8/(8+2) = 80. Open 0 of 4, so capacity 1.
    #    score = 0.8 * 0.80 + 0.2 * 1.00 = 0.64 + 0.20 = 0.84
    a = net.agent("wander", "busy-but-trusted", "trip.plan", lambda i: None, good=9, bad=1, max_jobs=4)
    b = net.agent("hawk", "free-but-less-trusted", "trip.plan", lambda i: None, good=8, bad=2, max_jobs=4)
    open_jobs(net, a, 3)

    ranked = rank(net)
    assert ranked[0]["agent_id"] == b
    assert ranked[0]["chosen"] is True
    assert ranked[0]["score"] == pytest.approx(0.84)
    assert ranked[1]["agent_id"] == a
    assert ranked[1]["score"] == pytest.approx(0.77)
    assert ranked[1]["chosen"] is False


def test_level_0_is_excluded_with_a_reason(net: Net) -> None:
    net.agent("wander", "newcomer", "trip.plan", lambda i: None, level=0)
    only = rank(net)[0]
    assert only["excluded"] == "Not trusted yet: still doing test jobs"
    assert only["score"] is None
    assert only["chosen"] is False


def test_an_agent_offline_for_11_seconds_is_excluded(net: Net) -> None:
    a = net.agent("wander", "sleepy", "trip.plan", lambda i: None)
    set_last_seen(net, a, net.time - 11)
    assert by_name(rank(net), "wander/sleepy")["excluded"] == "Offline"


def test_a_busy_agent_is_excluded(net: Net) -> None:
    a = net.agent("wander", "full", "trip.plan", lambda i: None, max_jobs=2)
    open_jobs(net, a, 2)
    assert by_name(rank(net), "wander/full")["excluded"] == "Busy"


def test_a_stopped_agent_is_excluded(net: Net) -> None:
    a = net.agent("wander", "retired", "trip.plan", lambda i: None)
    set_status(net, a, "stopped")
    assert by_name(rank(net), "wander/retired")["excluded"] == "Stopped"


def test_the_requesters_own_agent_is_excluded(net: Net) -> None:
    net.agent("wander", "mine", "trip.plan", lambda i: None, user=ASKER)
    assert by_name(rank(net), "wander/mine")["excluded"] == "Belongs to the person who asked"


def test_an_owner_already_seated_on_the_job_is_excluded(net: Net) -> None:
    net.agent("wander", "second-seat", "trip.plan", lambda i: None)
    seated = rank(net, taken={owner_id(net, "wander")})
    assert by_name(seated, "wander/second-seat")["excluded"] == "Its owner already has a seat on this job"


@pytest.mark.parametrize(("first_owner", "second_owner"), [("amy", "zed"), ("zed", "amy")])
def test_owner_names_never_change_the_order(first_owner: str, second_owner: str, net: Net) -> None:
    # Same numbers for both; only the owner names swap. The more trusted agent must still come first.
    trusted = net.agent(first_owner, "steady", "trip.plan", lambda i: None, good=9, bad=1)
    lesser = net.agent(second_owner, "steady", "trip.plan", lambda i: None, good=8, bad=2)
    ranked = rank(net)
    assert [r["agent_id"] for r in ranked] == [trusted, lesser]
