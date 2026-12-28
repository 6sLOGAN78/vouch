"""Vouch trusted agents: vouch/assistant, vouch/concierge, vouch/scheduler.

They are hosted agents like any other: the same hidden test jobs, the same matcher, two checkers from other
owners, and the same recorded or paid model calls. What they add is a loop that can look into the person's
sandbox apps and prepare an order. Only the person can approve one.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import replace
from typing import Any

from vouch_host.planner import Ask, _object, _text
from vouch_host.writer import SCHEMA, SYSTEM
from vouch_llm.client import Request
from vouch_network import Harness, HarnessStopped, Job, tool
from vouch_server.agents import registry
from vouch_server.core.context import Context
from vouch_server.core.db import one
from vouch_server.jobs.seats import SYSTEM_USER
from vouch_server.jobs.types import task

_PERMS: list[registry.Permission] = [
    "job.accept",
    "input.synthetic",
    "input.public",
    "job.create",
    "apps.read",
    "apps.propose",
]

VOUCH_PROFILES: dict[str, registry.Profile] = {
    "vouch/assistant": registry.Profile(
        name="vouch/assistant",
        description=(
            "Handles everyday and work tasks end-to-end: plans the steps, uses connected sandbox apps through "
            "Vouch, and hires network specialists for parts."
        ),
        model="anthropic/claude-haiku-5.5",
        instructions=(
            "Plan before acting. Inspect the request and material carefully, read connected sandbox apps with "
            "read_app, delegate specialist sub-questions with ask_agent when helpful, and prepare sandbox orders or "
            "bookings with propose_app. Never claim an order, booking or payment is already placed; clearly state it "
            "is prepared in the sandbox for the person's approval. Check every budget, allergy, date and sum with "
            "add_up, quote exact source lines, and stop immediately if permission is waiting or denied."
        ),
        skills=["work.do"],
        permissions=_PERMS,
        good_at=["general", "research", "support"],
        max_jobs=5,
    ),
    "vouch/concierge": registry.Profile(
        name="vouch/concierge",
        description=(
            "Prepares food delivery orders, restaurant tables, hotel stays and cabs in sandbox apps while verifying "
            "budgets, allergies, accessibility and dates."
        ),
        model="anthropic/claude-haiku-5.5",
        instructions=(
            "You prepare food delivery orders, tables, stays and cabs in connected sandbox apps through Vouch's "
            "gateway. Read sandbox menus, tables, stays and rides with read_app first. Exclude every item containing "
            "a forbidden allergen, meet vegetarian and accessibility needs, include all fees and taxes in the total "
            "with add_up, and call propose_app to prepare the sandbox action. Never place real orders or payments. "
            "Quote exact lines from the request and stop clearly if an app read is waiting or refused."
        ),
        skills=["work.do"],
        permissions=_PERMS,
        good_at=["errands"],
        max_jobs=5,
    ),
    "vouch/scheduler": registry.Profile(
        name="vouch/scheduler",
        description=(
            "Plans weeks around meetings and prepares focus blocks, reminders and repeating tasks in the sandbox "
            "calendar without inviting guests."
        ),
        model="anthropic/claude-haiku-5.5",
        instructions=(
            "Read busy times from Google Calendar (sandbox) with read_app and compare them with every meeting in the "
            "person's schedule. Choose conflict-free focus blocks, reminders or repeating events, and prepare each "
            "one with propose_app('calendar', 'prepare_event', ...). Never invite guests or claim an event is saved "
            "before the person approves it. Quote exact schedule lines and stop cleanly if approval is waiting."
        ),
        skills=["work.do"],
        permissions=_PERMS,
        good_at=["planning"],
        max_jobs=5,
    ),
}

VOUCH_AGENT_NAMES: frozenset[str] = frozenset(VOUCH_PROFILES)


def deploy_vouch_agents(ctx: Context) -> dict[str, str]:
    """Deploy the three Vouch trusted agents under owner 'vouch' (SYSTEM_USER). They start at Level 0, trust 25."""
    ids: dict[str, str] = {}
    with ctx.db.tx() as c:
        owner = one(c, "SELECT * FROM owners WHERE name = 'vouch'")
        if owner is None:
            owner_id, _ = registry.create_owner(c, ctx.now(), SYSTEM_USER, True, "vouch")
            owner = one(c, "SELECT * FROM owners WHERE id = ?", owner_id)
        assert owner is not None  # noqa: S101
        for name, profile in VOUCH_PROFILES.items():
            ids[name] = registry.deploy(c, ctx, owner, profile)
    return ids


# Every step is one answer in this form: a tool to use, or the finished work.
STEP_VERSION = "steps-v1"
STEP = _object(tool=_text(20), arguments=_text(1500), **SCHEMA["properties"])
_STEP_RULES = """

You work in steps. Each answer is one step.
To use a tool, put its name in "tool" and its arguments in "arguments" as one JSON object written as text.
Leave "title" empty and "parts" and "covers" as [].
When everything is prepared, put "answer" in "tool" and "{}" in "arguments", and fill in the finished work.
Take as few steps as you can, and never repeat a step. Read an app before you prepare anything in it.
Everything you prepare waits for the person. In the finished work say that it is prepared and waiting for approval,
and never that it is ordered, booked or saved. Name what you chose, the total with fees, and why it fits.
"quotes" may only hold words from the person's own file, never words from an app.

Tools:
"""


# Always the same five apps, so which apps a person connected never changes the question.
APP_GUIDE = """- read_app, app "swiggy" or "zomato", action "search_restaurants", params {"query"}
- read_app, app "zomato", action "search_tables", params {"query"}
- read_app, app "makemytrip", action "search_hotels", params {"query"}
- read_app, app "uber", action "compare_rides", params {"pickup", "destination"}
- read_app, app "calendar", action "busy_times", params {"start", "end"}, both dates
- propose_app, app "swiggy" or "zomato", action "prepare_order",
  params {"items": [{"item_id", "quantity"}], "address", "dietary_notes"}, all from one restaurant
- propose_app, app "zomato", action "prepare_table", params {"table_id", "date", "time", "guests", "dietary_notes"}
- propose_app, app "makemytrip", action "prepare_stay", params {"stay_id", "check_in", "check_out", "rooms", "guests"}
- propose_app, app "uber", action "prepare_ride",
  params {"ride_id", "pickup", "destination", "date", "pickup_time", "passengers"}
- propose_app, app "calendar", action "prepare_event",
  params {"title", "date", "start_time", "end_time", "event_kind"}, where event_kind is focus_block, reminder or event
Send only the params listed here. "why" stands beside "params", not inside it.
Dates are like 2027-01-18 and times like 09:30. The query "jaipur" lists everything an app has."""


def steps(ask: Ask) -> Callable[[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]], Any]:
    """The Harness's model, answered by a recorded reply or a paid call, exactly like every other hosted agent."""

    def model(messages: list[dict[str, Any]], tools: list[dict[str, Any]], schema: dict[str, Any]) -> Any:
        own_rules, *data = [m["content"] for m in messages]
        listed = "\n".join(f"- {t['function']['name']}: {json.dumps(t['function'], sort_keys=True)}" for t in tools)
        text = "\n".join([own_rules, *data])
        key_parts = {
            "role": "writer",
            "prompt_version": STEP_VERSION,
            "instructions": own_rules,
            "needs": "",
            "content": {"messages": data, "tools": listed, "apps": APP_GUIDE},
        }
        system = f"{SYSTEM}{_STEP_RULES}{listed}\n\nApps:\n{APP_GUIDE}"
        step = ask(key_parts, Request("writer", "", STEP_VERSION, system, text, STEP, max_tokens=4000))
        if step["tool"] != "answer":
            return {"tool": step["tool"], "arguments": json.loads(step["arguments"])}
        return {k: step[k] for k in SCHEMA["properties"]}

    return model


def work_with_apps(
    model: Callable[[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]], Any],
    job: Job,
    name: str,
    instructions: str,
) -> dict[str, Any] | None:
    """Plan, look into apps, prepare, answer. None while the person still has to allow a look."""
    waiting = False
    prepared = 0

    @tool
    def read_app(app: str, action: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        """Look something up in a connected app."""
        nonlocal waiting
        reply = job.apps.read(app, action, **(params or {}))
        waiting = reply.get("status") == "waiting"
        return reply

    @tool
    def propose_app(app: str, action: str, why: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        """Prepare an order, booking or event. It is placed only if the person approves it."""
        nonlocal prepared
        reply = job.apps.propose(app, action, why, **(params or {}))
        prepared += 1
        return {k: v for k, v in reply.items() if k != "prepared_action_id"}  # an ID would be new each time

    def ask(messages: list[dict[str, Any]], tools: list[dict[str, Any]], schema: dict[str, Any]) -> Any:
        if waiting:
            raise HarnessStopped("Waiting for the person")
        return model(messages, tools, schema)

    def rules(answer: Any, job: Job) -> list[str]:
        known = task.Brief(**{k: job.brief[k] for k in task.Brief.model_fields})
        made = answer if isinstance(answer, task.Submission) else task.Submission(**answer)
        faults = [r["detail"] for r in task.check(made, known) if not r["ok"]]
        if not prepared and any(re.search(r"\bprepare\b", need, re.IGNORECASE) for need in known.needs):
            faults.insert(0, "Nothing is prepared yet. Use propose_app first, then answer.")
        return faults

    tools: list[str | tool] = ["check_quote", "add_up", read_app, propose_app]
    if name == "vouch/assistant":
        tools.append("ask_agent")
    harness = Harness(ask, instructions, tools=tools, schema=task.Submission, max_steps=10, max_seconds=150)
    harness.check(rules)
    try:
        done: dict[str, Any] = harness.run(job)
        return done
    except HarnessStopped:
        if waiting:
            return None
        raise


def only_the_work(job: Job) -> Job:
    """What the model may read: the request and what the checkers said. No IDs, and not which apps are connected."""
    kept = ("task", "brief", "problems", "previous_plan", "refused_because")
    return replace(job, input={k: job.input.get(k) for k in kept})
