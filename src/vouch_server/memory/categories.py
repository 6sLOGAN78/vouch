"""Public job fields, roles and issue codes used to build lessons and search vectors."""

from __future__ import annotations

import json
from typing import get_args

from vouch_server.jobs.types import task

from .types import Row

FIELDS = (*get_args(task.Field_), "travel")
ROLES = ("maker", "breaker", "judge")
ADVICE = {
    "CLOSED": "Check opening times against each visit.",
    "CONFLICTS_WITH_NEED": "Compare every listing with the stated needs.",
    "OVERLAP": "Check for overlapping times.",
    "NO_TRAVEL_TIME": "Leave enough time between visits.",
    "MISSING_BED": "Count beds for each night.",
    "WRONG_TOTAL": "Recalculate the total from quantities and prices.",
    "BREAKS_NEED": "Check for conflicts with each requirement.",
    "MISREADS_SOURCE": "Compare each claim with its source.",
    "WRONG_SUM": "Recalculate every sum.",
    "NOT_MET": "Check that each answer addresses the requirement.",
    "MISSED": "Check for omissions in the source coverage.",
    "DOUBTED": "Recheck disputed claims against the evidence.",
    "NONE": "Repeat the checks even when no issue is apparent.",
}


def job_field(job: Row) -> str:
    if job["type"] == "trip":
        return "travel"
    brief = json.loads(job["input"])["brief"]
    return task.field_of(brief["ask"])


def lesson_text(field: str, role: str, code: str, outcome: str) -> str:
    return f"{field} / {role} ({outcome.lower()}). {ADVICE[code]}"
