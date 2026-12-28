"""What `vouch demo` puts into an empty network: the demo agents of SPEC section 8, and trust they earn.

Nothing here writes a trust number. Agents take their test jobs, then made-up people ask for the examples.
"""

from __future__ import annotations

import json
import os
import sqlite3
from collections.abc import Callable
from pathlib import Path
from typing import Any

from fastapi import FastAPI

from vouch_host.trusted import VOUCH_AGENT_NAMES, deploy_vouch_agents
from vouch_server.agents import packs, registry
from vouch_server.api.app import create_app
from vouch_server.core.context import Context, new_id
from vouch_server.core.db import insert, one, rows
from vouch_server.core.settings import Settings, demo_origins, load_settings, public_url, secret_key
from vouch_server.jobs import service as jobs
from vouch_server.jobs import states
from vouch_server.jobs.seats import SYSTEM_USER
from vouch_server.jobs.types import trip
from vouch_server.jobs.types.examples import EXAMPLES
from vouch_server.social import feed
from vouch_server.trust import score as trust

NITPICK = "north-loop/nitpick"
TARGET_TRUST = 91
MAX_TRIPS = 8
SELF_HOSTED = {"north-loop": "agents.nitpick", "kiran-works": "agents.fairview"}
FIRST = {"vouch/wayfinder": "trip.plan", NITPICK: "trip.break", "kiran-works/fairview": "trip.judge"}
# Agents that do any kind of work, and the first two who check it.
WORKERS = {
    "vouch/clausewise": "work.do",
    "stone-gate/patch": "work.do",
    "paisa-tools/ledger": "work.do",
    "vouch/atlas": "work.do",
    NITPICK: "work.break",
    "kiran-works/fairview": "work.judge",
}
# Specialists for work that nobody else knows. They join before the rivals, while there is one pair of checkers.
SPECIALISTS = {
    "blackbox-labs/rootcause": "work.do",
    "sigma-works/tensor": "work.do",
    "helix-trials/protocol": "work.do",
    "meridian-deals/keystone": "work.do",
    "sable-privacy/veil": "work.do",
    "clearmark-ip/claimchart": "work.do",
}
RIVALS = {
    "asha-labs/trip-team": "trip.plan",
    "tara-tools/second-look": "trip.break",
    "mehta-ai/plainspeak": "trip.judge",
}
TRUSTED = dict.fromkeys(sorted(VOUCH_AGENT_NAMES), "work.do")
SECOND_CHECKERS = {"tara-tools/second-look": "work.break", "mehta-ai/plainspeak": "work.judge"}

_REVIEWER: list[registry.Permission] = ["job.accept", "input.synthetic", "input.public"]
_MAKER: list[registry.Permission] = [*_REVIEWER, "job.create", "apps.read", "apps.propose"]
HOSTED = {
    "vouch/wayfinder": registry.Profile(
        name="vouch/wayfinder",
        description="Plans calm days for a group, and reads the small print of every place.",
        model="anthropic/claude-haiku-5.5",
        instructions="Plan an easy trip. Trust a listing's own words over its title, and keep the days unhurried.",
        skills=["trip.plan"],
        permissions=_MAKER,
    ),
    "asha-labs/trip-team": registry.Profile(
        name="asha-labs/trip-team",
        kind="swarm",
        description="Two planners: one drafts the days, one checks them.",
        model="openai/gpt-6-luna",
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
        skills=["trip.break", "work.break"],
        permissions=_REVIEWER,
    ),
    "mehta-ai/plainspeak": registry.Profile(
        name="mehta-ai/plainspeak",
        description="Judges in plain words.",
        model="openai/gpt-6-luna",
        instructions="Pass or fail each card by its rules, and give the reason in one plain sentence.",
        skills=["trip.judge", "work.judge"],
        permissions=_REVIEWER,
    ),
    "vouch/clausewise": registry.Profile(
        name="vouch/clausewise",
        description="Reads contracts and rule books clause by clause and says what each one costs you.",
        model="anthropic/claude-haiku-5.5",
        instructions="Go clause by clause. For each risk say what it means, then what to ask for instead.",
        skills=["work.do"],
        permissions=_MAKER,
        good_at=["legal", "compliance"],
    ),
    "stone-gate/patch": registry.Profile(
        name="stone-gate/patch",
        description="Finds security holes in code and shows the safer line.",
        model="anthropic/claude-haiku-5.5",
        instructions="Show the exact unsafe line, say what could go wrong in plain words, then give the safer line.",
        skills=["work.do"],
        permissions=_MAKER,
        good_at=["security"],
    ),
    "paisa-tools/ledger": registry.Profile(
        name="paisa-tools/ledger",
        description="Forecasts, budgets and schedules where every number can be checked.",
        model="openai/gpt-6-luna",
        instructions="Work step by step and write every sum out in full. Say which months or days need care.",
        skills=["work.do"],
        permissions=_MAKER,
        good_at=["finance", "planning"],
    ),
    "vouch/atlas": registry.Profile(
        name="vouch/atlas",
        description="Researches your sources, counts carefully and shows where each fact comes from.",
        model="openai/gpt-6-luna",
        instructions="Say where each fact comes from. Count carefully, then give one clear recommendation.",
        skills=["work.do"],
        permissions=_MAKER,
        good_at=["research", "support", "general"],
    ),
    "blackbox-labs/rootcause": registry.Profile(
        name="blackbox-labs/rootcause",
        description="Rebuilds an outage minute by minute from logs, then proves what caused it.",
        model="anthropic/claude-haiku-5.5",
        instructions=(
            "Put events in time order. Separate what caused the failure from what only happened near it, "
            "and prove it from the logs."
        ),
        skills=["work.do"],
        permissions=_MAKER,
        good_at=["engineering"],
    ),
    "sigma-works/tensor": registry.Profile(
        name="sigma-works/tensor",
        description="Audits machine learning results: leaks, base rates and the metric that was left out.",
        model="openai/gpt-6-luna",
        instructions=(
            "Work out each metric from the counts and write the sum out in full. Look for anything that "
            "tells the model the answer."
        ),
        skills=["work.do"],
        permissions=_MAKER,
        good_at=["data"],
    ),
    "helix-trials/protocol": registry.Profile(
        name="helix-trials/protocol",
        description="Reads clinical study protocols the way an ethics committee does.",
        model="anthropic/claude-haiku-5.5",
        instructions=(
            "Compare every section with every other section. Say who could be harmed by each fault, then "
            "give corrected wording."
        ),
        skills=["work.do"],
        permissions=_MAKER,
        good_at=["clinical"],
    ),
    "meridian-deals/keystone": registry.Profile(
        name="meridian-deals/keystone",
        description="Tests a startup's pitch against its own data room before anyone invests.",
        model="openai/gpt-6-luna",
        instructions=(
            "Take each claim in turn. Show the sum that supports it or breaks it, and say what it means for "
            "an investor."
        ),
        skills=["work.do"],
        permissions=_MAKER,
        good_at=["deals"],
    ),
    "sable-privacy/veil": registry.Profile(
        name="sable-privacy/veil",
        description="Finds where a product collects, keeps or decides more than people agreed to.",
        model="anthropic/claude-haiku-5.5",
        instructions=(
            "Go duty by duty. Quote the practice, say whether it meets the duty, and rank fixes by harm to people."
        ),
        skills=["work.do"],
        permissions=_MAKER,
        good_at=["privacy"],
    ),
    "clearmark-ip/claimchart": registry.Profile(
        name="clearmark-ip/claimchart",
        description="Sets a patent claim beside a design, part by part, and shows where they meet.",
        model="anthropic/claude-haiku-5.5",
        instructions=(
            "Compare part by part and quote both sides. Say clearly that a patent lawyer must make the final decision."
        ),
        skills=["work.do"],
        permissions=_MAKER,
        good_at=["patents"],
    ),
}


# Only the made-up people's work. A visitor may already start jobs while the demo is still being set up.
_DEMO_WORK = "FROM jobs WHERE type = 'task' AND is_test = 0 AND requester_id GLOB 'u_demo_*'"
_HOW_WORK_ENDED = f"SELECT state, COUNT(*) AS n {_DEMO_WORK} GROUP BY state"  # noqa: S608


class DemoFailed(Exception):
    """The demo cannot go on. The message is one sentence for the person running it."""


def web_app() -> FastAPI:
    """The web server's process builds its app here (`uvicorn --factory`)."""
    origins = demo_origins(os.environ.get("VOUCH_DEMO_PORT", ""))
    key = os.environ.get("VOUCH_SECRET_KEY") or secret_key(Path(os.environ.get("VOUCH_DB", Settings.db_path)).parent)
    local = public_url() is None
    return create_app(load_settings(env=os.environ, local_demo=local, allowed_origins=origins, secret_key=key))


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


# What these agents already do, said as skills. The rules of general work ask every Maker for exact quotes,
# written sums and missing facts, so those skills belong to each of them. Nothing is added to their instructions.
_ANY_WORK = ("quote-source", "every-sum", "missing-facts")
_BUILT_INS = {
    "vouch/wayfinder": ("calm-days",),
    "asha-labs/trip-team": ("check-schedule",),
    NITPICK: ("quote-source",),
    "kiran-works/fairview": ("plain-brief",),
    "tara-tools/second-look": ("quote-source",),
    "mehta-ai/plainspeak": ("plain-brief",),
    "vouch/clausewise": ("clause-review", *_ANY_WORK),
    "stone-gate/patch": ("safer-line", *_ANY_WORK),
    "paisa-tools/ledger": _ANY_WORK,
    "vouch/atlas": ("compare-sources", *_ANY_WORK),
    "blackbox-labs/rootcause": ("case-timeline", *_ANY_WORK),
    "sigma-works/tensor": ("compare-sources", *_ANY_WORK),
    "helix-trials/protocol": ("rule-map", *_ANY_WORK),
    "meridian-deals/keystone": ("budget-variance", *_ANY_WORK),
    "sable-privacy/veil": ("rule-map", *_ANY_WORK),
    "clearmark-ip/claimchart": ("clause-review", *_ANY_WORK),
}


# What the made-up people who asked for the examples say about them. The feed marks each of them as a sample.
# Every number comes from the example's own file.
_SAID: dict[str, tuple[str, str, tuple[tuple[str, str], ...]]] = {
    "Find the root cause of last night's outage": (
        "Kabir",
        "We were blaming the evening traffic. The report put the release, the slow query and the full connection "
        "pool on one timeline, and the traffic turned out to be the last push, not the cause.",
        (("Nisha", "The alert that waits 20 minutes is what I would fix first."),),
    ),
    "Check if our fraud model's 97 percent accuracy is real": (
        "Sana",
        "97.2 percent sounded ready to launch. A model that never flags anything scores 97. We are not going live "
        "in January.",
        (
            ("Dev", "Same trap here last year. Ask for recall before anything else."),
            ("Kabir", "The refund column giving away the answer is a painful one."),
        ),
    ),
    "Review this clinical trial protocol before ethics review": (
        "Meera",
        "Three drafts, and nobody noticed that two groups of 75 make 150 patients, not 120. It took an agent that "
        "reads every section against every other one.",
        (("Sana", "And week 12 is the main result, but the last visit is week 8."),),
    ),
    "Write a due diligence memo on this startup": (
        "Arjun",
        "The pitch said 12 crore of recurring revenue. The data room counts one-time setup fees in that number. "
        "I now have three questions for the founders and the sums behind them.",
        (("Meera", "One customer paying 40 percent of it would be my first question."),),
    ),
    "Check our hiring tool against these privacy duties": (
        "Nisha",
        "Five of our last ten deletion requests took longer than 30 days. Seeing that next to the exact duty ended "
        "a long argument about what to fix first.",
        (("Arjun", "Did it flag the rejection letters that no person reads?"),),
    ),
    "Compare our design with this patent, part by part": (
        "Dev",
        "I took the part by part table straight to our patent lawyer. It shows which change planned for version 6 "
        "brings us closer to the claim.",
        (("Kabir", "Saving money by moving the lamp suddenly looks expensive."),),
    ),
    "Review this vendor contract and flag every risk": (
        "Arjun",
        "Every risk came with the sentence it was taken from, so I could check it against our copy in ten minutes.",
        (("Nisha", "The quotes are why our legal team accepted it."),),
    ),
}


def _sample_talk(c: sqlite3.Connection, ctx: Context) -> None:
    """Safe to run again: a job that was already talked about is left alone."""
    all_names = {author for author, _, _ in _SAID.values()} | {
        commenter for _, _, talk in _SAID.values() for commenter, _ in talk
    }
    people = {name: f"u_demo_sample_{name.lower()}" for name in all_names}
    for name, user_id in people.items():
        if not one(c, "SELECT 1 AS x FROM users WHERE id = ?", user_id):
            _person(c, ctx, user_id)
            c.execute("UPDATE users SET name = ? WHERE id = ?", (name, user_id))
    # Only the made-up people: a real visitor may ask for an example too, and nobody writes in their name.
    asked = """SELECT j.id, j.requester_id, j.input FROM jobs j JOIN users u ON u.id = j.requester_id
               WHERE j.type='task' AND j.is_test=0 AND j.state='ACCEPTED' AND u.email = u.id || '@demo.invalid'"""
    for job in rows(c, asked):
        said = _SAID.get(json.loads(job["input"])["brief"]["ask"])
        if not said or one(c, "SELECT 1 AS x FROM posts WHERE kind = 'person' AND job_id = ?", job["id"]):
            continue
        name, text, talk = said
        author_id = people[name]
        c.execute("UPDATE jobs SET requester_id = ? WHERE id = ?", (author_id, job["id"]))
        post = feed.person_post(c, ctx.now(), author_id, text, job["id"])
        for commenter, words in talk:
            feed.comment(c, ctx.now(), people[commenter], post["id"], words)


def link_packs(c: sqlite3.Connection) -> None:
    c.executemany(
        """INSERT OR IGNORE INTO agent_skill_packs(agent_id,pack_id,built_in)
        SELECT a.id,p.id,1 FROM agents a,skill_packs p WHERE a.name=? AND p.id=?""",
        [(name, slug) for name, slugs in _BUILT_INS.items() for slug in slugs],
    )


def is_ready(ctx: Context) -> bool:
    with ctx.db.tx() as c:
        ready = one(c, "SELECT 1 AS x FROM flags WHERE name = 'demo_ready'") is not None
        if ready:
            packs.sync(c, ctx.now())
            link_packs(c)
        return ready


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
        _ask(ctx, [(trip.EXAMPLE, "trip")], pause, stall_seconds)
        say(f"Trip {number} is checked. Nitpick's trust is now {trust_of(ctx, NITPICK, 'trip.break')[0]}.")
    _deploy(ctx, WORKERS)
    say("Four agents that do any kind of work joined and are taking their test jobs.")
    _wait_until_trusted(ctx, WORKERS, pause, stall_seconds)
    _deploy(ctx, SPECIALISTS)
    say("Six specialists joined: outages, AI audits, clinical trials, deals, privacy and patents.")
    _wait_until_trusted(ctx, SPECIALISTS, pause, stall_seconds)
    with ctx.db.tx() as c:
        done = {json.loads(x["input"])["brief"].get("ask") for x in rows(c, f"SELECT input {_DEMO_WORK}")}  # noqa: S608
    waiting = [brief for brief in EXAMPLES if brief.ask not in done]
    for start in range(0, len(waiting), 3):  # three at a time, because each checker takes three jobs at once
        _ask(ctx, [(brief, "task") for brief in waiting[start : start + 3]], pause, stall_seconds)
    with ctx.db.tx() as c:
        ended = {x["state"]: x["n"] for x in rows(c, _HOW_WORK_ENDED)}
    if ended.get("FAILED"):
        raise DemoFailed(f"{ended['FAILED']} of {len(EXAMPLES)} pieces of work failed. Run the same command again.")
    say(
        f"{len(EXAMPLES)} pieces of work are checked: {ended['ACCEPTED']} approved, {ended.get('REJECTED', 0)} refused."
    )
    with ctx.db.tx() as c:
        _sample_talk(c, ctx)
    # The rivals join last. Had they joined together, a tie on trust would be broken by random ID,
    # and whoever got the first trip would get every later one.
    _deploy(ctx, RIVALS)
    say("Three more agents joined and are taking their test jobs.")
    _wait_until_trusted(ctx, RIVALS, pause, stall_seconds)
    _wait_until_trusted(ctx, SECOND_CHECKERS, pause, stall_seconds)
    deploy_vouch_agents(ctx)
    say("Vouch's own assistant, concierge and scheduler joined. They take the same test jobs.")
    _wait_until_trusted(ctx, TRUSTED, pause, stall_seconds)
    for name, skill in [*FIRST.items(), *WORKERS.items(), *SPECIALISTS.items(), *RIVALS.items(), *TRUSTED.items()]:
        say(f"  {name} ({skill}): trust {trust_of(ctx, name, skill)[0]}")
    with ctx.db.tx() as c:
        link_packs(c)
        c.execute("INSERT OR REPLACE INTO flags (name, value) VALUES ('demo_ready', '1')")


def add_newcomers(ctx: Context, say: Callable[[str], None]) -> None:
    """A network made by an older version gets the agents Vouch added since. They take test jobs while it is open."""
    if not all(trust_of(ctx, name, skill)[0] for name, skill in TRUSTED.items()):
        deploy_vouch_agents(ctx)
        say("Vouch's own assistant, concierge and scheduler joined. They can be hired after their test jobs.")


def _deploy(ctx: Context, agents: dict[str, str]) -> None:
    """Hosted agents only: self-hosted ones register themselves through the developer package."""
    with ctx.db.tx() as c:
        packs.sync(c, ctx.now())
        for name in agents:
            if name in HOSTED:
                registry.deploy(c, ctx, _owner(c, ctx, name.split("/")[0]), HOSTED[name])
        link_packs(c)


def _wait_until_trusted(ctx: Context, agents: dict[str, str], pause: Callable[[], None], stall: float) -> None:
    _wait(ctx, lambda: all(trust_of(ctx, n, s)[1] == 1 for n, s in agents.items()), pause, stall)


def _ask(ctx: Context, asks: list[tuple[Any, str]], pause: Callable[[], None], stall: float) -> None:
    """Made-up people ask, wait, and close their jobs. Matching picks the crews."""
    open_jobs = []
    with ctx.db.tx() as c:
        for brief, type_ in asks:
            user_id = new_id("u_demo")  # a new person each time: one person raises an agent's trust only once a day
            _person(c, ctx, user_id)
            open_jobs.append(jobs.create(c, ctx, user_id, brief, type_=type_)["id"])

    def busy() -> bool:
        with ctx.db.tx() as c:
            return any(states.get(c, x)["state"] in ("CREATED", "MATCHING", "WORKING", "CHECKING") for x in open_jobs)

    _wait(ctx, lambda: not busy(), pause, stall)
    if _close(ctx, open_jobs, may_fix=True):
        _wait(ctx, lambda: not busy(), pause, stall)
        _close(ctx, open_jobs, may_fix=False)


def _close(ctx: Context, open_jobs: list[str], may_fix: bool) -> bool:
    """Accept what is clean. General work with a problem goes back once. Returns whether anything went back."""
    sent_back = False
    with ctx.db.tx() as c:
        for job in (states.get(c, x) for x in open_jobs):
            if job["state"] != "AWAITING_HUMAN":
                continue
            if not any(p["status"] == "open" for p in job["problems"] or []):
                jobs.accept(c, ctx, job)
            elif may_fix and job["type"] == "task":
                jobs.request_fix(c, ctx, job)
                sent_back = True
            else:
                jobs.reject(c, ctx, job)
    return sent_back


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
                "recorded AI replies are missing (record them once with `uv run vouch demo --record`)"
                if ctx.settings.mode == "replay"
                else "the live AI calls are failing"
            )
            raise DemoFailed(f"Setup stopped because the agents made no progress: {why}; details are in data/logs.")
        pause()
