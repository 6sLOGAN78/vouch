"""Deliberate damage to a plan, always labelled with who did it."""

from __future__ import annotations

import sqlite3
from copy import deepcopy
from dataclasses import dataclass
from typing import Any

from vouch_server.core.db import dumps
from vouch_server.core.errors import VouchError
from vouch_server.jobs.states import say
from vouch_server.jobs.types import trip
from vouch_server.jobs.types.catalogue import BY_ID, conflict_for


@dataclass(frozen=True)
class Edit:
    label: str


EDITS = {
    "steps": Edit("Swap in a place with 300 steps"),
    "price": Edit("Raise the hotel price without changing the total"),
    "closed": Edit("Move a visit to a time when the place is closed"),
    "custom": Edit("Rewrite a listing in your own words"),
}


def apply_edit(c: sqlite3.Connection, now: float, job: dict[str, Any], brief: trip.Brief) -> None:
    ch, plan = job["challenge"], deepcopy(job["plan"])
    ch["item_id"] = {"steps": _steps, "price": _price, "closed": _closed, "custom": _custom}[ch["edit"]](
        plan, brief, ch.get("text", "")
    )
    c.execute("UPDATE jobs SET plan = ?, challenge = ? WHERE id = ?", (dumps(plan), dumps(ch), job["id"]))
    job["plan"] = plan
    say(
        c,
        now,
        job,
        "challenge_edit",
        "You",
        f"Challenge edit by you: {EDITS[ch['edit']].label.lower()}.",
        "you",
        item_id=ch["item_id"],
    )


def _visits(plan: dict[str, Any], kind: str) -> list[dict[str, Any]]:
    return [v for d in plan["days"] for v in d["visits"] if BY_ID[v["item_id"]].kind == kind]


def _retotal(plan: dict[str, Any], brief: trip.Brief) -> None:
    core = trip.Submission(**{k: v for k, v in plan.items() if k in trip.Submission.model_fields})
    plan["lines"] = [{"item_id": i, "qty": q, "amount": a} for i, (q, a) in trip.expected_lines(core, brief).items()]
    plan["total"] = sum(x["amount"] for x in plan["lines"])


def _steps(plan: dict[str, Any], brief: trip.Brief, _: str) -> str:
    """Keep the budget and times valid, so that only reading can reveal the problem."""
    new = BY_ID["P2"]
    options = [
        v
        for v in _visits(plan, "place")
        if not conflict_for(BY_ID[v["item_id"]], brief.needs)
        and trip.minutes(new.opens) <= trip.minutes(v["start"])
        and trip.minutes(v["end"]) <= trip.minutes(new.closes)
    ]
    if not options:
        raise VouchError(409, "CANNOT_EDIT", "This plan has no visit that can be swapped")
    for v in options:
        before = v["item_id"]
        v["item_id"] = new.id
        _retotal(plan, brief)
        core = trip.Submission(**{k: x for k, x in plan.items() if k in trip.Submission.model_fields})
        if all(r["ok"] for r in trip.check_rules(core, brief)):
            return new.id
        v["item_id"] = before
    options[0]["item_id"] = new.id
    _retotal(plan, brief)
    return new.id


def _price(plan: dict[str, Any], brief: trip.Brief, _: str) -> str:
    stay = plan["stays"][0]["item_id"]
    line = next(x for x in plan["lines"] if x["item_id"] == stay)
    line["amount"] += 1500 * line["qty"]
    plan["prices"] = {stay: BY_ID[stay].price + 1500}
    return str(stay)


def _closed(plan: dict[str, Any], brief: trip.Brief, _: str) -> str:
    visit = _visits(plan, "place")[0]
    visit.update(start="05:00", end="06:00")
    return str(visit["item_id"])


def _custom(plan: dict[str, Any], brief: trip.Brief, text: str) -> str:
    if len(text.strip()) < 10:
        raise VouchError(422, "INVALID_INPUT", "Write at least 10 characters for the new listing")
    visit = _visits(plan, "place")[0]
    plan["descriptions"] = {visit["item_id"]: " ".join(text.split())}
    return str(visit["item_id"])
