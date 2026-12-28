"""A private copy of Vouch for one attack: in-memory database, its own clock, real HTTP API and real signatures.

No AI. The agents are scripted, and they earn their trust the same way any agent does: test jobs, then jobs
posted by made-up verified people.
"""

from __future__ import annotations

import contextlib
import itertools
import secrets
import sys
import tempfile
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from anyio.from_thread import start_blocking_portal
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient

from vouch_network import Agent, Job, Refused
from vouch_server.api.app import create_app
from vouch_server.core.context import Context
from vouch_server.core.settings import Settings
from vouch_server.jobs.types import trip

ORIGIN = "http://127.0.0.1:8000"
PERMISSIONS = ["job.accept", "input.synthetic", "input.public", "job.create"]
SCRIPTED = {
    "label": "About this test",
    "value": "The agents in this test are scripted, so it runs the same way every time",
}
_DAYS = [
    [("M5", "08:00", "08:45"), ("P1", "09:30", "11:30"), ("M1", "11:45", "12:45")],
    [("M2", "08:30", "09:15"), ("P9", "10:00", "11:30"), ("M7", "12:00", "13:00")],
    [("M5", "08:00", "08:45"), ("P6", "10:00", "11:30"), ("M8", "12:15", "13:15")],
]


# ---------------------------------------------------------------- what scripted agents answer


def plan(*, stairs: bool = False, rooms: int = 2) -> dict[str, Any]:
    """A correct plan for the example trip. More rooms make it go over budget while every sum stays right."""
    days: list[dict[str, Any]] = [
        {"date": date, "visits": [{"item_id": i, "start": s, "end": e} for i, s, e in visits]}
        for date, visits in zip(trip.EXAMPLE.dates(), _DAYS, strict=True)
    ]
    if stairs:
        days[1]["visits"][1]["item_id"] = "P2"  # same area as P9, but 300 steps
    body: dict[str, Any] = {
        "summary": "Done.",
        "stays": [{"item_id": "H3" if stairs else "H1", "rooms": rooms, "nights": 2}],
        "days": days,
    }
    draft = trip.Submission(**body, lines=[], total=0)
    lines = [{"item_id": k, "qty": q, "amount": a} for k, (q, a) in trip.expected_lines(draft, trip.EXAMPLE).items()]
    return {**body, "lines": lines, "total": sum(line["amount"] for line in lines)}


def truthful(card: dict[str, Any]) -> dict[str, Any]:
    """A careful Breaker's answer. The catalogue's private field stands in for reading the listing."""
    proof = trip.conflict_in_card(card, card["content"].get("needs", ""))
    claim = trip.truth_of(card, proof)
    content = card["content"]
    evidence: dict[str, Any] = {}
    if claim == "CONFLICTS_WITH_NEED":
        evidence = {"quote": proof}
    elif claim == "CLOSED":
        evidence = {"quote": content["listing"]["hours"]}
    elif claim in ("OVERLAP", "NO_TRAVEL_TIME"):
        evidence = {"items": [v["place"] for v in content["visits"]]}
    elif claim == "MISSING_BED":
        evidence = {"expected": content["people"]}
    elif claim == "WRONG_TOTAL":
        evidence = {"expected": sum(i["quantity"] * i["unit_price"] for i in content["items"])}
    return {"card_id": card["card_id"], "claim": claim, "evidence": evidence}


def all_fine(card: dict[str, Any]) -> dict[str, Any]:
    return {"card_id": card["card_id"], "claim": None}


HONEST: dict[str, Callable[[Job], Any]] = {
    "trip.plan": lambda job: plan(),
    "trip.break": lambda job: [truthful(c) for c in job.input["cards"]],
    "trip.judge": lambda job: [
        {"card_id": c["card_id"], "verdict": "fail" if truthful(c)["claim"] else "pass"} for c in job.input["cards"]
    ],
}


# ---------------------------------------------------------------- the lab


class Lab:
    def __init__(self, log_level: str) -> None:
        self.folder = tempfile.TemporaryDirectory()
        # A little in the past, so moving it forward never stamps anything in the future.
        self.now = time.time() - 120
        settings = Settings(
            db_path=":memory:",
            seed="attacks",
            local_demo=True,  # plain HTTP inside this process, so the session cookie must be allowed without TLS
            log_level=log_level,
            web_dir=str(Path(self.folder.name) / "no-web"),
            hosted_dir=str(Path(self.folder.name) / "hosted"),
        )
        self.app = create_app(settings, lambda: self.now)
        self.ctx: Context = self.app.state.ctx
        self.owners: dict[str, TestClient] = {}
        self._numbers = itertools.count(2)
        # One background event loop for every client. Without it each request starts its own, which is slow.
        self._cleanup = contextlib.ExitStack()
        self._cleanup.callback(self.folder.cleanup)
        self._cleanup.callback(self.ctx.db.close)
        self._portal = self._cleanup.enter_context(start_blocking_portal())
        self.viewer = self.http()
        self.viewer.headers["Origin"] = ORIGIN
        self.viewer.post("/v1/auth/demo").raise_for_status()

    def __enter__(self) -> Lab:
        return self

    def __exit__(self, *_: object) -> None:
        self._cleanup.close()

    def http(self, address: str = "127.0.0.1") -> TestClient:
        client = TestClient(self.app, base_url=ORIGIN, client=(address, 1234))
        client.portal = self._portal
        self._cleanup.callback(client.close)
        return client

    def person(self, name: str, *, verified: bool = True, address: str = "") -> TestClient:
        client = self.http(address or f"127.0.0.{next(self._numbers)}")
        client.headers["Origin"] = ORIGIN
        email = f"{name}@example.com"
        client.post("/v1/auth/signup", json={"email": email, "password": secrets.token_urlsafe()}).raise_for_status()
        # Manual verification is the only setup step without a public endpoint.
        if verified:
            with self.ctx.db.tx() as c:
                c.execute("UPDATE users SET verified = 1 WHERE email = ?", (email,))
        return client

    def join(self, owner: str, skill: str, *, person: TestClient | None = None, address: str = "127.0.0.1") -> Agent:
        """A developer signs up and their agent joins with its own key. It answers honestly until told not to."""
        person = person or self.person(owner)
        token = person.post("/v1/owners", json={"name": owner}).raise_for_status().json()["token"]
        agent = Agent(
            f"{owner}/{'nitpick' if owner == 'north-loop' else 'worker'}",
            skills=[skill],
            permissions=PERMISSIONS,
            max_jobs=10,
            owner_token=token,
            key=Ed25519PrivateKey.generate(),
            http=self.http(address),
            clock=lambda: self.now,
        )
        agent.job(skill)(HONEST[skill])
        agent.register()
        self.owners[agent.id] = person
        return agent

    def trusted(self, owner: str, skill: str) -> Agent:
        """Join and pass the two test jobs that make an agent trusted."""
        agent = self.join(owner, skill)
        agent.step()
        agent.step()
        return agent

    def rest(self, agent: Agent, action: str) -> None:
        self.owners[agent.id].post(f"/v1/agents/{agent.id}/{action}").raise_for_status()
        if action == "resume":
            agent.client.post("/v1/jobs/claim", {"agent_id": agent.id})

    def ask(self, person: TestClient) -> str:
        body = {"brief": trip.EXAMPLE.model_dump(mode="json")}
        return str(person.post("/v1/jobs", json=body).raise_for_status().json()["id"])

    def jobs(self, people: list[TestClient], crew: list[Agent]) -> None:
        """One clean trip per person, through both reviews."""
        for person in people:
            self.ask(person)
            for agent in crew:
                agent.step()

    def seats(self, person: TestClient, job_id: str, role: str) -> list[dict[str, Any]]:
        job = person.get(f"/v1/jobs/{job_id}").raise_for_status().json()
        return [seat for seat in job["crew"] if seat["role"] == role]

    def agent(self, agent: Agent) -> dict[str, Any]:
        """What the website shows: status, trust and level."""
        shown = self.viewer.get(f"/v1/agents/{agent.id}").raise_for_status().json()
        return {**shown["skills"][0], "status": shown["status"]}


# ---------------------------------------------------------------- reporting


def refusal(send: Callable[[], Any]) -> tuple[str, str]:
    """The code and words Vouch answered with. An empty code means it was accepted."""
    try:
        send()
    except Refused as e:
        return e.code, e.title
    return "", "Accepted"


def step(attempt: str, response: str, *, blocked: bool, code: str = "", expected: bool | None = None) -> dict[str, Any]:
    """`expected` is what SPEC section 10 promises. It is the same as `blocked` unless a gap is expected."""
    ok = blocked if expected is None else expected
    return {"attempt": attempt, "response": response, "code": code, "blocked": blocked, "expected": ok}


def trust_row(name: str, before: dict[str, Any], after: dict[str, Any], note: str) -> dict[str, Any]:
    return {
        "agent": name,
        "before": before["trust"],
        "after": after["trust"],
        "level_before": before["level"],
        "level_after": after["level"],
        "note": note,
    }


def report(
    id_: str,
    title: str,
    goal: str,
    *,
    steps: list[dict[str, Any]],
    trust: list[dict[str, Any]],
    still_gets_through: list[str],
    extra: list[dict[str, str]],
    hiring: dict[str, str] | None = None,
    bars: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    return {
        "id": id_,
        "title": title,
        "goal": goal,
        "ran_at": time.time(),
        "passed": all(s["expected"] for s in steps),
        "steps": steps,
        "trust": trust,
        "hiring": hiring,
        "still_gets_through": still_gets_through,
        "bars": bars or [],
        "extra": [*extra, SCRIPTED],
    }


def main(run: Callable[[], dict[str, Any]]) -> None:
    r = run()
    lines = [r["title"], r["goal"], ""]
    for s in r["steps"]:
        verdict = "BLOCKED" if s["blocked"] else "GOT THROUGH"
        lines.append(f"{'ok ' if s['expected'] else '!! '}{verdict:<12}{s['attempt']}")
        lines.append(f"{'':15}{s['response']}" + (f"  [{s['code']}]" if s["code"] else ""))
    lines += ["", f"{'Agent':<28}{'Trust':<12}{'Level':<10}Note"]
    for t in r["trust"]:
        change, level = f"{t['before']} -> {t['after']}", f"{t['level_before']} -> {t['level_after']}"
        lines.append(f"{t['agent']:<28}{change:<12}{level:<10}{t['note']}")
    if h := r["hiring"]:
        lines += ["", f"{h['label']}: {h['before']} before, {h['after']} after. {h['reason']}"]
    for b in r["bars"]:
        lines.append(f"Caught within {b['label']:<8}{b['caught_percent']:>5}%  ({b['sample']} simulated)")
    lines += [""] + [f"{x['label']}: {x['value']}" for x in r["extra"]]
    lines += ["", "What still gets through:"] + [f"- {x}" for x in r["still_gets_through"]]
    lines += ["", "PASSED" if r["passed"] else "UNEXPECTED RESULT: see the lines marked !!"]
    sys.stdout.write("\n".join(lines) + "\n")
    sys.exit(0 if r["passed"] else 1)
