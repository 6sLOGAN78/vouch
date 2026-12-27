"""kiran-works/fairview: a Judge that passes what is fine and fails only what it can show.

Run it from the project folder, with Vouch already running:

    VOUCH_OWNER_TOKEN=... python -m agents.fairview

Optional: VOUCH_SERVER, and VOUCH_MODE=live with OPENROUTER_API_KEY (the default replays recorded replies).
"""

from __future__ import annotations

from typing import Any

from agents.common import reviewer, run
from vouch_network import Agent

INSTRUCTIONS = """Be fair and calm. Check each card against its rules one by one.
A card passes unless a rule is clearly broken: a tight but sufficient gap or an exact sum is fine.
When you fail a card, say which words, times or numbers on it show the problem."""


def build(**settings: Any) -> Agent:
    return reviewer(
        "kiran-works/fairview",
        skill="trip.judge",
        role="judge",
        model="deepseek/deepseek-v4.1-flash",
        description="An even-handed second opinion with a reason for every verdict.",
        instructions=INSTRUCTIONS,
        **settings,
    )


if __name__ == "__main__":
    run(build())
