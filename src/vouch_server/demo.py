"""What `vouch demo` puts into an empty network: the demo agents of SPEC section 8, and trust they earn.

Nothing here writes a trust number. Agents take their test jobs, then made-up people ask for the example trip.
"""

from __future__ import annotations

import os
import sqlite3
from collections.abc import Callable
from typing import Any

from fastapi import FastAPI

from vouch_server import jobs, registry, states, trust
from vouch_server.app import create_app
from vouch_server.context import Context, new_id
from vouch_server.db import insert, one
from vouch_server.jobtypes import trip
from vouch_server.seats import SYSTEM_USER
from vouch_server.settings import load_settings

NITPICK = "north-loop/nitpick"
TARGET_TRUST = 91
MAX_TRIPS = 8
SELF_HOSTED = {"north-loop": "agents.nitpick", "kiran-works": "agents.fairview"}
FIRST = {"vouch/wayfinder": "trip.plan", NITPICK: "trip.break", "kiran-works/fairview": "trip.judge"}
RIVALS = {
    "asha-labs/trip-team": "trip.plan",
    "tara-tools/second-look": "trip.break",
    "mehta-ai/plainspeak": "trip.judge",
}

_REVIEWER: list[registry.Permission] = ["job.accept", "input.synthetic", "input.public"]
_MAKER: list[registry.Permission] = [*_REVIEWER, "job.create", "apps.read", "apps.propose"]
HOSTED = {
    "vouch/wayfinder": registry.Profile(
        name="vouch/wayfinder",
        description="Vouch's own planner for calm family trips.",
        model="anthropic/claude-haiku-5.5",
        instructions="Plan an easy trip. Trust a listing's own words over its title, and keep the days unhurried.",
        skills=["trip.plan"],
        permissions=_MAKER,
    ),
    "asha-labs/trip-team": registry.Profile(
        name="asha-labs/trip-team",
        kind="swarm",
        description="Two planners: one drafts the days, one checks them.",
        model="deepseek/deepseek-v4.1-flash",
        members=[
            registry.Member(name="drafter", instructions="Draft full but comfortable days that fit the needs."),
            registry.Member(name="checker", instructions="Check times, gaps and needs, then correct the draft."),
        ],
        skills=["trip.plan"],
        permissions=_MAKER,
    ),
    "tara-tools/second-look": registry.Profile(
        name="tara-tools/second-look",
        description="A careful second reader that looks for what a plan overlooked.",
        model="anthropic/claude-haiku-5.5",
        instructions="Check every card against its rules. Claim a problem only when the card's own words prove it.",
        skills=["trip.break"],
        permissions=_REVIEWER,
    ),
    "mehta-ai/plainspeak": registry.Profile(
        name="mehta-ai/plainspeak",
        description="Judges in plain words.",
        model="openai/gpt-6-luna",
        instructions="Pass or fail each card by its rules, and give the reason in one plain sentence.",
        skills=["trip.judge"],
        permissions=_REVIEWER,
    ),
}


class DemoFailed(Exception):
    """The demo cannot go on. The message is one sentence for the person running it."""


def web_app() -> FastAPI:
    """The web server's process builds its app here (`uvicorn --factory`)."""
    port = os.environ["VOUCH_DEMO_PORT"]
    origins = (f"http://127.0.0.1:{port}", f"http://localhost:{port}")
    return create_app(load_settings(local_demo=True, allowed_origins=origins))


def _owner(c: sqlite3.Connection, ctx: Context, name: str) -> dict[str, Any]:
    """Each demo owner is its own made-up verified person. `vouch` belongs to the system user."""
    if found := one(c, "SELECT * FROM owners WHERE name = ?", name):
        return found
    user_id = SYSTEM_USER if name == "vouch" else f"u_demo_{name}"
    if user_id != SYSTEM_USER:
        _person(c, ctx, user_id)
    owner_id, _ = registry.create_owner(c, ctx.now(), user_id, True, name)
    return {"id": owner_id, "name": name}


def _person(c: sqlite3.Connection, ctx: Context, user_id: str) -> None:
    """A made-up verified person. No password, so nobody can sign in as them."""
    insert(c, "users", id=user_id, email=f"{user_id}@demo.invalid", verified=1, created_at=ctx.now())


def owner_tokens(ctx: Context) -> dict[str, str]:
    """A new token for each self-hosted owner at every start, so no token is ever kept on disk."""
    with ctx.db.tx() as c:
        return {name: registry.replace_token(c, ctx.now(), _owner(c, ctx, name)["id"]) for name in SELF_HOSTED}


def is_ready(ctx: Context) -> bool:
    with ctx.db.tx() as c:
        return one(c, "SELECT 1 AS x FROM flags WHERE name = 'demo_ready'") is not None


def trust_of(ctx: Context, name: str, skill: str) -> tuple[int, int]:
    """Trust and level as they are now, or zeros while the agent has not joined yet."""
    with ctx.db.tx() as c:
        agent = one(c, "SELECT id FROM agents WHERE name = ?", name)
        if agent is None:
            return 0, 0
        found = trust.of(c, agent["id"], skill)
    return found["trust"], found["level"]


def fill(ctx: Context, pause: Callable[[], None], stall_seconds: float, say: Callable[[str], None]) -> None:
    """`pause` is called while waiting for the agents. Safe to run again after an interrupted setup."""
    _deploy(ctx, FIRST)
    say("Wayfinder, Nitpick and Fairview are taking their test jobs.")
    _wait_until_trusted(ctx, FIRST, pause, stall_seconds)
    say("They passed. Made-up verified people now ask for the example trip.")
    for number in range(1, MAX_TRIPS + 1):
        if trust_of(ctx, NITPICK, "trip.break")[0] >= TARGET_TRUST:
            break
        _one_trip(ctx, pause, stall_seconds)
        say(f"Trip {number} is checked. Nitpick's trust is now {trust_of(ctx, NITPICK, 'trip.break')[0]}.")
    # The rivals join last. Had they joined together, a tie on trust would be broken by random ID,
    # and whoever got the first trip would get every later one.
    _deploy(ctx, RIVALS)
    say("Three more agents joined and are taking their test jobs.")
    _wait_until_trusted(ctx, RIVALS, pause, stall_seconds)
    for name, skill in {**FIRST, **RIVALS}.items():
        say(f"  {name}: trust {trust_of(ctx, name, skill)[0]}")
    with ctx.db.tx() as c:
        c.execute("INSERT OR REPLACE INTO flags (name, value) VALUES ('demo_ready', '1')")


def _deploy(ctx: Context, agents: dict[str, str]) -> None:
    """Hosted agents only: self-hosted ones register themselves through the developer package."""
    with ctx.db.tx() as c:
        for name in agents:
            if name in HOSTED:
                registry.deploy(c, ctx, _owner(c, ctx, name.split("/")[0]), HOSTED[name])


def _wait_until_trusted(ctx: Context, agents: dict[str, str], pause: Callable[[], None], stall: float) -> None:
    _wait(ctx, lambda: all(trust_of(ctx, n, s)[1] == 1 for n, s in agents.items()), pause, stall)


def _one_trip(ctx: Context, pause: Callable[[], None], stall: float) -> None:
    """One made-up person asks for the example trip, waits, and closes it. Matching picks the crew."""
    user_id = new_id("u_demo")  # a new person each time: one person can raise an agent's trust only once a day
    with ctx.db.tx() as c:
        _person(c, ctx, user_id)
        job_id = jobs.create(c, ctx, user_id, trip.EXAMPLE)["id"]

    def state() -> str:
        with ctx.db.tx() as c:
            return str(states.get(c, job_id)["state"])

    _wait(ctx, lambda: state() not in ("CREATED", "MATCHING", "WORKING", "CHECKING"), pause, stall)
    with ctx.db.tx() as c:
        job = states.get(c, job_id)
        if job["state"] == "AWAITING_HUMAN":
            open_problem = any(p["status"] == "open" for p in job["problems"] or [])
            (jobs.reject if open_problem else jobs.accept)(c, ctx, job)


def _wait(ctx: Context, done: Callable[[], bool], pause: Callable[[], None], stall: float) -> None:
    """Wait for `done`, but give up when no work has been scored for `stall` seconds."""
    scored, since = -1, ctx.now()
    while not done():
        with ctx.db.tx() as c:
            row = one(c, "SELECT COUNT(*) AS n FROM assignments WHERE scored_at IS NOT NULL")
        if row and row["n"] != scored:
            scored, since = row["n"], ctx.now()
        elif ctx.now() - since > stall:
            why = (
                "recorded AI replies are missing (record them once with `uv run vouch demo --live --fresh`)"
                if ctx.settings.mode == "replay"
                else "the live AI calls are failing"
            )
            raise DemoFailed(f"Setup stopped because the agents made no progress: {why}; details are in data/logs.")
        pause()
