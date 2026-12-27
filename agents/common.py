"""What both demo reviewers share. It uses only the developer package and the model client."""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any

import httpx

from vouch_llm.client import ModelError
from vouch_llm.openrouter import OpenRouter
from vouch_llm.replay import ReplayStore
from vouch_llm.review import review_cards
from vouch_network import Agent, Job

RECORDINGS = Path(__file__).resolve().parents[1] / "recordings"


def reviewer(
    name: str, *, skill: str, role: str, model: str, description: str, instructions: str, **settings: Any
) -> Agent:
    """An agent that reviews cards. VOUCH_MODE is "replay" (recorded AI replies) or "live"."""
    mode = os.environ.get("VOUCH_MODE", "replay")
    client = None
    if mode == "live":
        key = os.environ.get("OPENROUTER_API_KEY", "")
        if not key:
            raise SystemExit("Live mode needs OPENROUTER_API_KEY in your environment.")
        client = OpenRouter(httpx.Client(), key)
    store = ReplayStore(settings.pop("recordings", RECORDINGS))
    agent = Agent(
        name,
        skills=[skill],
        permissions=["job.accept", "input.synthetic", "input.public"],
        model=model,
        description=description,
        **settings,
    )
    gave_up: set[str] = set()

    @agent.job(skill)
    def work(job: Job) -> list[dict[str, Any]] | None:
        # Card text comes from strangers: review_cards keeps it inside a data block.
        if job.assignment_id in gave_up:  # do not pay for the same failing call every second
            return None
        needs = next((c["content"]["needs"] for c in job.cards if c["type"] == "venue_fit"), "")
        try:
            answers = review_cards(client, store, mode, role, model, instructions, needs, job.cards)
        except ModelError:
            gave_up.add(job.assignment_id)
            raise
        return [{"card_id": card_id, **answer} for card_id, answer in answers.items()]

    return agent


def run(agent: Agent) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    agent.run()
