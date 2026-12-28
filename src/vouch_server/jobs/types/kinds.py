"""What Vouch can be asked for.

`jobs/service.py` and `jobs/seats.py` tell the story of a job; a kind knows the work itself.

To add a third kind: write one module with these names, and add one line to KINDS.
"""

from __future__ import annotations

import random
from typing import Any, Protocol

from vouch_server.jobs.types import task, trip_job

Card = dict[str, Any]


class Kind(Protocol):
    USES_APPS: bool  # may its maker read a connected app
    SKILLS: dict[str, str]  # seat -> the skill it needs
    TITLES: dict[str, str]  # what each problem is called
    FAILED: str
    PROBLEM_FOUND: str
    READY: str
    REJECTED: str
    CHECKED: list[str]
    NOT_CHECKED: list[str]
    Brief: Any
    Submission: Any

    def check(self, s: Any, brief: Any, saved: dict[str, Any] | None = None, /) -> list[dict[str, Any]]: ...
    def cards(self, plan: dict[str, Any], brief: Any, /) -> list[Card]: ...
    def tests(
        self, rng: random.Random, brief: Any, real: list[Card], plants: int, controls: int, /
    ) -> list[tuple[Card, str, Any]]: ...
    def found_plant(self, card: Card, truth: Any, claim: str | None, evidence: dict[str, Any], /) -> bool: ...
    def test_brief(self, rng: random.Random, /) -> Any: ...
    def test_faults(self, plan: dict[str, Any], brief: Any, /) -> int: ...
    def maker_faults(
        self, plan: dict[str, Any], brief: Any, found: list[dict[str, Any]], edited: str | None, /
    ) -> int: ...
    def problem(
        self, card: Card, claim: dict[str, Any] | None, verdict: dict[str, Any] | None, brief: Any, /
    ) -> dict[str, Any] | None: ...
    def confirmed(self, found: dict[str, Any], brief: Any, /) -> bool: ...
    def code_findings(self, job: dict[str, Any], brief: Any, /) -> list[dict[str, Any]]: ...
    def title(self, brief: dict[str, Any], /) -> str: ...
    def headline(self, plan: dict[str, Any], /) -> str: ...
    def for_maker(self, brief: Any, /) -> dict[str, Any]: ...
    def view(
        self, plan: dict[str, Any], brief: dict[str, Any], previous: dict[str, Any] | None, /
    ) -> dict[str, Any]: ...


KINDS: dict[str, Kind] = {"trip": trip_job, "task": task}


def of(job: dict[str, Any]) -> Kind:
    return KINDS[job["type"]]


def of_skill(skill: str) -> str:
    """The name of the kind that a skill belongs to."""
    return next(name for name, kind in KINDS.items() if skill in kind.SKILLS.values())


def of_card(card: Card) -> Kind:
    return KINDS["task" if card["type"] in task.CLAIMS else "trip"]
