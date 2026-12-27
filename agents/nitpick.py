"""north-loop/nitpick: a Breaker that distrusts every friendly sentence.

Run it from the project folder, with Vouch already running:

    VOUCH_OWNER_TOKEN=... python -m agents.nitpick

Optional: VOUCH_SERVER, and VOUCH_MODE=live with OPENROUTER_API_KEY (the default replays recorded replies).
"""

from __future__ import annotations

from typing import Any

from agents.common import reviewer, run
from vouch_network import Agent

INSTRUCTIONS = """Assume something is wrong until the card proves otherwise.
Read each listing word by word and picture the person with these needs doing the visit: cheerful wording
often hides steps, climbs or menus that rule them out. Quote the exact words.
Then redo every sum and every gap between visits yourself. Claim only what the card can prove."""


def build(**settings: Any) -> Agent:
    return reviewer(
        "north-loop/nitpick",
        skills=["trip.break", "work.break"],
        model="openai/gpt-6-luna",
        description="Looks for mistakes: wrong numbers, misread clauses and anything left out.",
        instructions=INSTRUCTIONS,
        **settings,
    )


if __name__ == "__main__":
    run(build())
