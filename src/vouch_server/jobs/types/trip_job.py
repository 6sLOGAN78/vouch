"""The trip as one kind of job. The rules themselves are in trip.py, and the listings in catalogue.py."""

from __future__ import annotations

import random
from typing import Any

from vouch_server.jobs import release
from vouch_server.jobs.types import trip
from vouch_server.jobs.types.catalogue import BY_ID, conflict_for, public_catalogue

USES_APPS = True
SKILLS = {"maker": "trip.plan", "breaker": "trip.break", "judge": "trip.judge"}
FAILED = "Your trip could not be finished."
PROBLEM_FOUND = "A problem was found in your trip. Choose what to do."
READY = "Your trip is checked and ready for you."
REJECTED = "You rejected this trip. Trust does not change because of an opinion."
Brief, Submission = trip.Brief, trip.Submission
TITLES = {
    "CLOSED": "Closed at that time",
    "CONFLICTS_WITH_NEED": "Does not fit your needs",
    "OVERLAP": "Two visits overlap",
    "NO_TRAVEL_TIME": "Not enough time to travel",
    "MISSING_BED": "Not enough beds",
    "WRONG_TOTAL": "A cost does not add up",
}
CHECKED, NOT_CHECKED = release.TRIP_CHECKED, release.TRIP_NOT_CHECKED


def check(s: trip.Submission, brief: trip.Brief, saved: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    return trip.check_rules(s, brief, (saved or {}).get("busy"))


cards = trip.plan_cards


def tests(
    rng: random.Random, brief: trip.Brief, real: list[dict[str, Any]], plants: int, controls: int
) -> list[tuple[dict[str, Any], str, Any]]:
    """Hidden cards from the same catalogue. A listing that is already in the plan is not dealt twice."""
    listed = {card["content"]["listing"]["name"] for card in real if card["type"] == "venue_fit"}
    pool = trip.test_pool(brief)
    out: list[tuple[dict[str, Any], str, Any]] = []
    for kind, how_many in (("plant", plants), ("control", controls)):
        shapes = [s for s in pool[kind] if pool[kind][s]]
        rng.shuffle(shapes)
        for n in range(how_many):
            options = pool[kind][shapes[n % len(shapes)]]
            fresh = [x for x in options if x["type"] != "venue_fit" or x["content"]["listing"]["name"] not in listed]
            card = rng.choice(fresh or options)
            out.append((card, kind, trip.truth_of(card, trip.conflict_in_card(card, brief.needs))))
    return out


def found_plant(card: dict[str, Any], truth: Any, claim: str | None, evidence: dict[str, Any]) -> bool:
    if claim is None or claim != truth or not trip.evidence_holds(card, claim, evidence):
        return False
    proof = trip.conflict_in_card(card, card["content"].get("needs", ""))
    return claim != "CONFLICTS_WITH_NEED" or trip.quote_covers(evidence["quote"], proof or "")


def test_brief(_: random.Random) -> trip.Brief:
    return trip.EXAMPLE


def _wording_conflicts(plan: dict[str, Any], brief: trip.Brief, not_makers_fault: str | None) -> list[str]:
    chosen = {s["item_id"] for s in plan["stays"]} | {v["item_id"] for d in plan["days"] for v in d["visits"]}
    return sorted(i for i in chosen if i in BY_ID and i != not_makers_fault and conflict_for(BY_ID[i], brief.needs))


def test_faults(plan: dict[str, Any], brief: trip.Brief) -> int:
    return len(_wording_conflicts(plan, brief, None))


def maker_faults(plan: dict[str, Any], brief: trip.Brief, _: list[dict[str, Any]], edited: str | None) -> int:
    return len(_wording_conflicts(plan, brief, edited))


def problem(
    card: dict[str, Any], claim: dict[str, Any] | None, verdict: dict[str, Any] | None, _: trip.Brief
) -> dict[str, Any] | None:
    fails = bool(verdict and verdict["verdict"] == "fail")
    if claim and claim["claim"] and trip.evidence_holds(card, claim["claim"], claim["evidence"]):
        code, said, why, by_breaker = claim["claim"], claim["evidence"]["quote"], claim["explanation"], True
    elif fails and card["type"] == "venue_fit":
        code, said, why = trip.truth_of(card) or "CONFLICTS_WITH_NEED", "", (verdict or {})["reason"]
        by_breaker = False
    else:
        return None  # code can settle sums and times by itself, so an unsupported complaint stops here
    text = card["content"].get("listing", {}).get("description", "")
    # Only words proved to be in the listing are repeated. For sums and times we show our own numbers.
    quote = (trip.listing_words(text, said) if code == "CONFLICTS_WITH_NEED" else "") or _plain_evidence(card)
    return {"code": code, "quote": quote, "explanation": why, "by_breaker": by_breaker}


def confirmed(found: dict[str, Any], brief: trip.Brief) -> bool:
    if found["code"] != "CONFLICTS_WITH_NEED":
        return True
    text = found["card"]["content"].get("listing", {}).get("description", "")
    return trip.confirms_wording(found["card"]["item_id"], brief.needs, found["quote"], text)


def _plain_evidence(card: dict[str, Any]) -> str:
    """When an agent proves something with numbers, show the numbers."""
    c = card["content"]
    if card["type"] == "day_schedule":
        ordered = sorted(c["visits"], key=lambda v: v["start"])
        clash = next((p for a, b in zip(ordered, ordered[1:], strict=False) if (p := trip.gap_problem(a, b))), None)
        return clash[1] if clash else f"{c['beds_tonight']} beds for {c['people']} people"
    if card["type"] == "cost_block":
        right = sum(i["quantity"] * i["unit_price"] for i in c["items"])
        return f"Stated ₹{c['stated_subtotal']:,}, but the lines add up to ₹{right:,}"
    return f"Open {c['listing']['hours']}, visit {c['visit']['start']} to {c['visit']['end']}"


def code_findings(job: dict[str, Any], brief: trip.Brief) -> list[dict[str, Any]]:
    """After someone tampers with a finished plan, the five rules run again on what is now there."""
    if not job["challenge"]:
        return []
    core = {k: v for k, v in job["plan"].items() if k in trip.Submission.model_fields}
    codes = {
        "money": "WRONG_TOTAL",
        "budget": "WRONG_TOTAL",
        "open": "CLOSED",
        "time": "OVERLAP",
        "beds": "MISSING_BED",
    }
    return [
        {"code": codes[r["id"]], "subject": r["label"], "quote": r["detail"]}
        for r in trip.check_rules(trip.Submission(**core), brief)
        if not r["ok"]
    ]


def title(brief: dict[str, Any]) -> str:
    return f"{brief['days']} days in {brief['city']} for {brief['people']}"


def headline(plan: dict[str, Any]) -> str:
    return f"₹{plan['total']:,}"


def for_maker(brief: trip.Brief) -> dict[str, Any]:
    return {"brief": {**brief.model_dump(mode="json"), "dates": brief.dates()}, "catalogue": public_catalogue()}


def view(plan: dict[str, Any], brief: dict[str, Any], previous: dict[str, Any] | None) -> dict[str, Any]:
    return release.view(plan, brief["people"], brief["budget"], previous)
