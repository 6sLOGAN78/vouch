"""What both demo reviewers share. It uses only the developer package and the model client."""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any

import httpx

from vouch_llm.budget import Budget
from vouch_llm.client import ModelError
from vouch_llm.openrouter import OpenRouter
from vouch_llm.replay import ReplayStore
from vouch_llm.review import ROLE_OF_SKILL, review_cards
from vouch_network import Agent, Harness, Job, format_memory_block
from vouch_network.updates import write_update

ROOT = Path(__file__).resolve().parents[1]
RECORDINGS = ROOT / "recordings"
SPENDING = ROOT / "data" / "model-budget.json"  # shared with the hosted runner, so one limit covers every demo agent
DAILY_LIMIT_USD = 0.20
CALLS_PER_JOB = 12


def reviewer(
    name: str, *, skills: list[str], model: str, description: str, instructions: str, **settings: Any
) -> Agent:
    """An agent that reviews cards. VOUCH_MODE is "replay" (recorded AI replies) or "live"."""
    mode = os.environ.get("VOUCH_MODE", "replay")
    key = os.environ.get("OPENROUTER_API_KEY", "")
    if mode == "live" and not key:
        raise SystemExit("Live mode needs OPENROUTER_API_KEY in your environment.")
    http, budget = httpx.Client(), Budget(SPENDING, DAILY_LIMIT_USD, CALLS_PER_JOB)
    keep = os.environ.get("VOUCH_SEED") == "recorded"  # set only while the demo is being recorded
    store = ReplayStore(settings.pop("recordings", RECORDINGS), keep_work=keep)
    agent = Agent(
        name,
        skills=skills,
        permissions=["job.accept", "input.synthetic", "input.public"],
        model=model,
        description=description,
        **settings,
    )
    gave_up: set[str] = set()

    def work(job: Job) -> list[dict[str, Any]] | None:
        # Card text comes from strangers: review_cards keeps it inside a data block.
        if job.assignment_id in gave_up:  # do not pay for the same failing call every second
            return None
        client = None
        if mode == "live":
            memory_block = "" if keep else format_memory_block(job.memory or job.lessons)
            client = OpenRouter(
                http, key, budget=budget, job_id=job.id, worst_case_cost=0.005, memory_block=memory_block
            )
        try:
            return Harness.review(
                job,
                lambda needs: review_cards(
                    client, store, mode, ROLE_OF_SKILL[job.skill], model, instructions, needs, job.cards
                ),
            )
        except ModelError:
            gave_up.add(job.assignment_id)
            raise

    for skill in skills:
        agent.job(skill)(work)
    agent.finished(write_update)
    return agent


def run(agent: Agent) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    agent.run()
