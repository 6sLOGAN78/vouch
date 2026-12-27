"""A whole small network without HTTP or AI: scripted agents that answer from the public card, like a person would."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

import pytest

from vouch_server import identity, jobs, seats, states, trust
from vouch_server.context import Context, new_id
from vouch_server.db import Database, dumps, insert, one, rows
from vouch_server.jobtypes import trip
from vouch_server.settings import Settings

ALL = ["job.accept", "input.synthetic", "input.public", "job.create", "apps.read", "apps.propose"]
GOOD_DAYS = [
    [("M5", "08:00", "08:45"), ("P1", "09:30", "11:30"), ("M1", "11:45", "12:45")],
    [("M2", "08:30", "09:15"), ("P9", "10:00", "11:30"), ("M7", "12:00", "13:00")],
    [("M5", "08:00", "08:45"), ("P6", "10:00", "11:30"), ("M8", "12:15", "13:15")],
]


def good_plan(brief: trip.Brief = trip.EXAMPLE, **changes: Any) -> dict[str, Any]:
    days = [
        {"date": d, "visits": [{"item_id": i, "start": s, "end": e} for i, s, e in v]}
        for d, v in zip(brief.dates(), GOOD_DAYS, strict=True)
    ]
    plan = {"summary": "Easy days.", "stays": [{"item_id": "H1", "rooms": 2, "nights": 2}], "days": days}
    s = trip.Submission(**{**plan, **changes, "lines": [], "total": 0})
    lines = [{"item_id": k, "qty": q, "amount": a} for k, (q, a) in trip.expected_lines(s, brief).items()]
    return {**s.model_dump(), "lines": lines, "total": sum(x["amount"] for x in lines)}


def honest_breaker(cards: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Finds every mistake. Uses the catalogue's private field only as a stand-in for careful reading."""
    out = []
    for card in cards:
        proof = trip.conflict_in_card(card, card["content"].get("needs", ""))
        claim = trip.truth_of(card, proof)
        evidence: dict[str, Any] = {}
        if claim == "CONFLICTS_WITH_NEED":
            evidence = {"quote": proof}
        elif claim == "CLOSED":
            evidence = {"quote": card["content"]["listing"]["hours"]}
        elif claim in ("OVERLAP", "NO_TRAVEL_TIME"):
            evidence = {"items": [v["place"] for v in card["content"]["visits"]]}
        elif claim == "MISSING_BED":
            evidence = {"expected": card["content"]["people"]}
        elif claim == "WRONG_TOTAL":
            evidence = {"expected": sum(i["quantity"] * i["unit_price"] for i in card["content"]["items"])}
        out.append({"card_id": card["card_id"], "claim": claim, "evidence": evidence, "explanation": ""})
    return out


def honest_judge(cards: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {"card_id": x["card_id"], "verdict": "fail" if x["claim"] else "pass", "reason": "Read it"}
        for x in honest_breaker(cards)
    ]


def lazy_breaker(cards: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{"card_id": c["card_id"], "claim": None} for c in cards]


class Net:
    def __init__(self) -> None:
        self.time = 1_798_700_000.0
        self.ctx = Context(Settings(db_path=":memory:", seed="test"), Database(":memory:"), lambda: self.time)
        self.behaviour: dict[str, Callable[..., Any]] = {}
        with self.ctx.db.tx() as c:
            for user in (seats.SYSTEM_USER, "u_asha", "u_ravi"):
                insert(c, "users", id=user, email=f"{user}@example.com", verified=1, created_at=self.time)

    def agent(
        self,
        owner: str,
        name: str,
        skill: str,
        behaviour: Callable[..., Any],
        *,
        level: int = 1,
        good: float = 8.54,
        bad: float = 3.0,
        user: str | None = None,
        verified: int = 1,
        permissions: list[str] | None = None,
        max_jobs: int = 3,
    ) -> str:
        with self.ctx.db.tx() as c:
            o = one(c, "SELECT id FROM owners WHERE name = ?", owner)
            owner_id = o["id"] if o else new_id("own")
            if o is None:
                insert(
                    c,
                    "owners",
                    id=owner_id,
                    name=owner,
                    name_skeleton=identity.skeleton(owner),
                    user_id=user,
                    token_hash="x",
                    verified=verified,
                    created_at=self.time,
                )
            agent_id = new_id("ag")
            insert(
                c,
                "agents",
                id=agent_id,
                owner_id=owner_id,
                name=f"{owner}/{name}",
                kind="single",
                hosting="external",
                public_key="00",
                permissions=dumps(permissions or ALL),
                max_jobs=max_jobs,
                last_seen=self.time,
                created_at=self.time,
            )
            insert(c, "skills", agent_id=agent_id, skill=skill, good=good, bad=bad, level=level, clean_tests=2 * level)
        self.behaviour[agent_id] = behaviour
        return agent_id

    def row(self, sql: str, *args: Any) -> dict[str, Any]:
        with self.ctx.db.tx() as c:
            found = one(c, sql, *args)
        assert found is not None, sql
        return found

    def all(self, sql: str, *args: Any) -> list[dict[str, Any]]:
        with self.ctx.db.tx() as c:
            return rows(c, sql, *args)

    def job(self, job_id: str) -> dict[str, Any]:
        with self.ctx.db.tx() as c:
            return states.get(c, job_id)

    def trust(self, agent_id: str, skill: str) -> int:
        with self.ctx.db.tx() as c:
            return trust.of(c, agent_id, skill)["trust"]

    def step(self, agent_id: str) -> Any:
        """One turn of one agent: claim, work, send, and ask for partners if told to."""
        with self.ctx.db.tx() as c:
            agent = one(c, "SELECT * FROM agents WHERE id = ?", agent_id)
            assert agent is not None
            if agent["status"] != "active":
                return None
            c.execute("UPDATE agents SET last_seen = ? WHERE id = ?", (self.time, agent_id))
            work = seats.claim(c, self.ctx, agent)
        if work is None:
            return None
        made = self.behaviour[agent_id](work["input"])
        if made is None:
            return None
        result = made if work["skill"] == "trip.plan" else {"cards": made}
        return self.send(agent, work, result)

    def send(self, agent: dict[str, Any], work: dict[str, Any], result: dict[str, Any]) -> Any:
        head = {"assignment_id": work["assignment_id"], "revision": work["revision"]}
        with self.ctx.db.tx() as c:
            reply = jobs.receive(c, self.ctx, agent, work["job_id"], {**head, "work": result})
        if isinstance(reply, dict) and reply.get("next") == "partners":
            with self.ctx.db.tx() as c:
                jobs.find_partners(c, self.ctx, agent, work["job_id"], {**head, "needs": reply["needs"]})
        return reply

    def run(self, turns: int = 12) -> None:
        for _ in range(turns):
            for agent_id in self.behaviour:
                self.step(agent_id)

    def ask(self, user: str = "u_asha", challenge: str | None = None) -> str:
        with self.ctx.db.tx() as c:
            return str(jobs.create(c, self.ctx, user, trip.EXAMPLE, challenge)["id"])


@pytest.fixture
def net() -> Net:
    return Net()


@pytest.fixture
def crew(net: Net) -> dict[str, str]:
    return {
        "maker": net.agent("wander", "planner", "trip.plan", lambda i: fix_or_plan(i)),
        "breaker": net.agent("hawk", "eye", "trip.break", lambda i: honest_breaker(i["cards"])),
        "judge": net.agent("fair", "read", "trip.judge", lambda i: honest_judge(i["cards"])),
    }


def fix_or_plan(work: dict[str, Any]) -> dict[str, Any]:
    return good_plan()


def text_of(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)
