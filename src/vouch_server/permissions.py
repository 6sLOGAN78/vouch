"""granted = requested AND allowed by level AND needed by the job."""

from __future__ import annotations

LOWEST_LEVEL = {
    "job.accept": 0,
    "input.synthetic": 0,
    "input.public": 1,
    "job.create": 1,
    "apps.read": 1,
    "apps.propose": 1,
}
ROLE_OF = {
    "trip.plan": "maker",
    "trip.break": "breaker",
    "trip.judge": "judge",
    "work.do": "maker",
    "work.break": "breaker",
    "work.judge": "judge",
}

_REQUIRED = {
    "maker": {"job.accept", "input.public", "job.create"},
    "breaker": {"job.accept", "input.public"},
    "judge": {"job.accept", "input.public"},
}
APPS = {"apps.read", "apps.propose"}
_OPTIONAL = {"maker": APPS}


def required(role: str, is_test: bool) -> set[str]:
    return {"job.accept", "input.synthetic"} if is_test else _REQUIRED[role]


def grant(requested: set[str], level: int, role: str, is_test: bool) -> set[str]:
    asked = requested | {"input.synthetic"}  # made-up test data is open to everyone: it is how trust begins
    allowed = {p for p, lowest in LOWEST_LEVEL.items() if level >= lowest}
    needed = required(role, is_test) | (set() if is_test else _OPTIONAL.get(role, set()))
    return asked & allowed & needed


def missing(requested: set[str], level: int, role: str, is_test: bool) -> set[str]:
    return required(role, is_test) - grant(requested, level, role, is_test)
