"""The trip job: the brief, the plan, five hard rules, and review cards.

Prices, beds and hours always come from the catalogue by ID. Nothing the Maker writes about them is trusted.
"""

from __future__ import annotations

import re
from datetime import date, timedelta
from itertools import pairwise
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from vouch_server.jobs.types.catalogue import BY_ID, ITEMS, Item, conflict_for

GAP_SAME_AREA = 10
GAP_NEW_AREA = 30
CLAIMS = {
    "venue_fit": ("CLOSED", "CONFLICTS_WITH_NEED"),
    "day_schedule": ("OVERLAP", "NO_TRAVEL_TIME", "MISSING_BED"),
    "cost_block": ("WRONG_TOTAL",),
}


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Brief(Strict):
    city: Literal["Jaipur"] = "Jaipur"
    start_date: date
    days: int = Field(ge=2, le=5)
    people: int = Field(ge=1, le=8)
    budget: int = Field(ge=1000, le=500_000)
    needs: str = Field(default="", max_length=300)

    def dates(self) -> list[str]:
        return [(self.start_date + timedelta(days=n)).isoformat() for n in range(self.days)]


def minimum_budget(brief: Brief) -> int:
    """Lowest cost any valid plan in the catalogue can reach for this brief."""
    hotels = [i for i in ITEMS if i.kind == "hotel" and not conflict_for(i, brief.needs)]
    places = [i for i in ITEMS if i.kind == "place" and not conflict_for(i, brief.needs)]
    if not hotels or not places:
        return 0
    night = min(-(-brief.people // h.beds) * h.price for h in hotels)
    day = min(p.price for p in places) * brief.people
    return (brief.days - 1) * night + brief.days * day


EXAMPLE = Brief(start_date=date(2027, 1, 12), days=3, people=4, budget=20_000, needs="My mother can't climb stairs.")


class Visit(Strict):
    item_id: str = Field(max_length=8)
    start: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    end: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")


class Day(Strict):
    date: str = Field(max_length=10)
    visits: list[Visit] = Field(max_length=8)


class Stay(Strict):
    item_id: str = Field(max_length=8)
    rooms: int = Field(ge=1, le=8)
    nights: int = Field(ge=1, le=5)


class Line(Strict):
    item_id: str = Field(max_length=8)
    qty: int = Field(ge=0, le=500)
    amount: int = Field(ge=0, le=1_000_000)


class Submission(Strict):
    """What a Maker sends."""

    summary: str = Field(max_length=400)
    stays: list[Stay] = Field(max_length=5)
    days: list[Day] = Field(max_length=5)
    lines: list[Line] = Field(max_length=40)
    total: int = Field(ge=0, le=1_000_000)

    @field_validator("summary")
    @classmethod
    def one_paragraph(cls, v: str) -> str:
        return " ".join(v.split())


def minutes(hhmm: str) -> int:
    return int(hhmm[:2]) * 60 + int(hhmm[3:])


def expected_lines(s: Submission, brief: Brief) -> dict[str, tuple[int, int]]:
    """item_id -> (quantity, amount), worked out from the plan itself."""
    out: dict[str, tuple[int, int]] = {}

    def add(item: Item, qty: int) -> None:
        q = out.get(item.id, (0, 0))[0] + qty
        out[item.id] = (q, q * item.price)

    for stay in s.stays:
        if stay.item_id in BY_ID:
            add(BY_ID[stay.item_id], stay.rooms * stay.nights)
    for visit in (v for d in s.days for v in d.visits):
        if visit.item_id in BY_ID:
            add(BY_ID[visit.item_id], brief.people)
    return {k: v for k, v in out.items() if v[1] > 0}


# ---------------------------------------------------------------- the five hard rules


def _money(s: Submission, brief: Brief) -> str:
    want = expected_lines(s, brief)
    got = {line.item_id: (line.qty, line.amount) for line in s.lines}
    if len(got) != len(s.lines):
        return "The same thing is charged twice"
    for item_id, (qty, amount) in want.items():
        if got.get(item_id) != (qty, amount):
            return f"{BY_ID[item_id].name} should be {qty} x ₹{BY_ID[item_id].price:,} = ₹{amount:,}"
    if extra := set(got) - set(want):
        return f"{sorted(extra)[0]} is free or not in the plan, so it needs no cost line"
    right = sum(a for _, a in want.values())
    return "" if s.total == right else f"The total should be ₹{right:,}, not ₹{s.total:,}"


def _budget(s: Submission, brief: Brief) -> str:
    real = sum(a for _, a in expected_lines(s, brief).values())
    return "" if real <= brief.budget else f"The plan costs ₹{real:,}, which is ₹{real - brief.budget:,} over budget"


def _exists_and_open(s: Submission, brief: Brief) -> str:
    if [d.date for d in s.days] != brief.dates():
        return "The days do not match the dates of the trip"
    for stay in s.stays:
        if stay.item_id not in BY_ID or BY_ID[stay.item_id].kind != "hotel":
            return f"{stay.item_id} is not a hotel in the catalogue"
    for day in s.days:
        places = 0
        for v in day.visits:
            item = BY_ID.get(v.item_id)
            if item is None or item.kind == "hotel":
                return f"{v.item_id} is not a place or meal in the catalogue"
            if not (minutes(item.opens) <= minutes(v.start) < minutes(v.end) <= minutes(item.closes)):
                return f"{item.name} is open {item.opens} to {item.closes}, but the visit is {v.start} to {v.end}"
            places += item.kind == "place"
        if places == 0:
            return f"There is nothing to do on {day.date}"
    return ""


def _no_clash(s: Submission, busy: list[dict[str, str]]) -> str:
    for day in s.days:
        visits = sorted(day.visits, key=lambda v: v.start)
        for a, b in pairwise(visits):
            if problem := gap_problem(_seen(a), _seen(b)):
                return f"{day.date}: {problem[1]}"
        for v in visits:
            for slot in (x for x in busy if x["date"] == day.date):
                if minutes(v.start) < minutes(slot["end"]) and minutes(slot["start"]) < minutes(v.end):
                    return f"{day.date}: {v.start} to {v.end} clashes with your calendar"
    return ""


def _beds(s: Submission, brief: Brief) -> str:
    nights = brief.days - 1
    if sum(st.nights for st in s.stays) != nights:
        return f"The trip needs a hotel for {nights} nights"
    for st in s.stays:
        beds = st.rooms * (BY_ID[st.item_id].beds if st.item_id in BY_ID else 0)
        if beds < brief.people:
            return f"{beds} beds are booked for {brief.people} people"
    return ""


def check_rules(s: Submission, brief: Brief, busy: list[dict[str, str]] | None = None) -> list[dict[str, Any]]:
    found = (
        ("money", "Every line and the total are correct", _money(s, brief)),
        ("budget", "The total is within the budget", _budget(s, brief)),
        ("open", "Everything exists and is open at that time", _exists_and_open(s, brief)),
        ("time", "Nothing overlaps and there is time to travel", _no_clash(s, busy or [])),
        ("beds", "There is a bed for everyone every night", _beds(s, brief)),
    )
    return [{"id": i, "label": label, "ok": not detail, "detail": detail} for i, label, detail in found]


# ---------------------------------------------------------------- review cards


def _seen(v: Visit) -> dict[str, str]:
    item = BY_ID.get(v.item_id)
    return {
        "place": item.name if item else v.item_id,
        "area": item.area if item else "",
        "start": v.start,
        "end": v.end,
    }


def gap_problem(a: dict[str, str], b: dict[str, str]) -> tuple[str, str] | None:
    """Is there a clash between two visits, where `a` starts first?"""
    gap = minutes(b["start"]) - minutes(a["end"])
    if gap < 0:
        return "OVERLAP", f"{a['place']} ends at {a['end']}, but {b['place']} starts at {b['start']}"
    need = GAP_SAME_AREA if a["area"] == b["area"] else GAP_NEW_AREA
    if gap < need:
        return "NO_TRAVEL_TIME", f"Only {gap} minutes to get from {a['place']} to {b['place']}"
    return None


def venue_card(item: Item, needs: str, start: str, end: str, description: str | None = None) -> dict[str, Any]:
    return {
        "type": "venue_fit",
        "content": {
            "needs": needs or "None given",
            "listing": {
                "name": item.name,
                "area": item.area,
                "hours": f"{item.opens} to {item.closes}",
                "description": description or item.description,
            },
            "visit": {"start": start, "end": end},
        },
    }


def schedule_card(visits: list[dict[str, str]], people: int, beds: int) -> dict[str, Any]:
    return {"type": "day_schedule", "content": {"people": people, "beds_tonight": beds, "visits": visits}}


def cost_card(items: list[tuple[str, int, int]], stated: int) -> dict[str, Any]:
    listed = [{"label": label, "quantity": q, "unit_price": p, "amount": q * p} for label, q, p in items]
    return {"type": "cost_block", "content": {"items": listed, "stated_subtotal": stated}}


def plan_cards(plan: dict[str, Any], brief: Brief) -> list[dict[str, Any]]:
    """Split a plan into cards that make sense alone. `subject` and `item_id` stay on the server."""
    said = plan.get("descriptions", {})
    cards = []
    for stay in plan["stays"]:
        item = BY_ID[stay["item_id"]]
        cards.append(
            {
                **venue_card(item, brief.needs, "14:00", "23:00", said.get(item.id)),
                "subject": item.name,
                "item_id": item.id,
            }
        )
    beds = min((st["rooms"] * BY_ID[st["item_id"]].beds for st in plan["stays"]), default=0)
    seen: set[str] = set()
    for day in plan["days"]:
        visits = [Visit(**v) for v in day["visits"]]
        for v in visits:
            if v.item_id not in seen:
                seen.add(v.item_id)
                item = BY_ID[v.item_id]
                cards.append(
                    {
                        **venue_card(item, brief.needs, v.start, v.end, said.get(item.id)),
                        "subject": item.name,
                        "item_id": item.id,
                    }
                )
        cards.append(
            {
                **schedule_card([_seen(v) for v in visits], brief.people, beds),
                "subject": f"Schedule for {day['date']}",
                "item_id": None,
            }
        )
    blocks: dict[str, list[tuple[str, int, int]]] = {"Stay": [], "Places": [], "Meals": []}
    for line in plan["lines"]:
        item = BY_ID[line["item_id"]]
        blocks[{"hotel": "Stay", "place": "Places", "meal": "Meals"}[item.kind]].append(
            (item.name, line["qty"], item.price)
        )
    for name, block in blocks.items():
        if block:
            cards.append(
                {
                    **cost_card(block, sum(q * p for _, q, p in block)),
                    "subject": f"Cost of {name.lower()}",
                    "item_id": None,
                }
            )
    return cards


# ---------------------------------------------------------------- is a claim true?


def _words(text: str) -> str:
    return " ".join("".join(ch if ch.isalnum() else " " for ch in text.lower()).split())


def listing_words(description: str, quote: str) -> str:
    """The same words, cut out of the listing itself. What the agent typed is never passed on."""
    wanted = _words(quote).split()
    found = [(m.group().lower(), m.start(), m.end()) for m in re.finditer(r"[^\W_]+", description)]
    for i in range(len(found) - len(wanted) + 1):
        if wanted and [w for w, _, _ in found[i : i + len(wanted)]] == wanted:
            return description[found[i][1] : found[i + len(wanted) - 1][2]]
    return ""


def busy_by_day(slots: list[dict[str, str]], dates: list[str]) -> list[dict[str, str]]:
    """One entry per trip day, so an event over midnight or several days blocks every day it touches."""
    out = []
    for slot in slots:
        first, last = slot["start"][:10], slot["end"][:10]
        for day in dates:
            if first <= day <= last:
                # An all-day event has a date and no time.
                start = (slot["start"][11:16] if day == first else "") or "00:00"
                end = (slot["end"][11:16] if day == last else "") or "23:59"
                if start < end:
                    out.append({"date": day, "start": start, "end": end})
    return out


def truth_of(card: dict[str, Any], needs_conflict: str | None = None) -> str | None:
    """The one problem in this card that code can prove, or None. Wording needs the catalogue's private field."""
    c = card["content"]
    if card["type"] == "venue_fit":
        opens, closes = c["listing"]["hours"].split(" to ")
        inside = minutes(opens) <= minutes(c["visit"]["start"]) and minutes(c["visit"]["end"]) <= minutes(closes)
        return "CLOSED" if not inside else ("CONFLICTS_WITH_NEED" if needs_conflict else None)
    if card["type"] == "day_schedule":
        for a, b in pairwise(sorted(c["visits"], key=lambda v: v["start"])):
            if problem := gap_problem(a, b):
                return problem[0]
        return "MISSING_BED" if c["beds_tonight"] < c["people"] else None
    return "WRONG_TOTAL" if c["stated_subtotal"] != sum(i["quantity"] * i["unit_price"] for i in c["items"]) else None


def evidence_holds(card: dict[str, Any], claim: str, evidence: dict[str, Any]) -> bool:
    """Does the evidence support the claim? A claim without valid evidence counts as a miss."""
    c, quote = card["content"], _words(str(evidence.get("quote", "")))
    if claim not in CLAIMS[card["type"]]:
        return False
    if claim == "CONFLICTS_WITH_NEED":
        return len(quote.split()) >= 2 and quote in _words(c["listing"]["description"])
    if truth_of(card) != claim:
        return False
    if claim == "CLOSED":
        return _words(c["listing"]["hours"]) in quote or quote in _words(c["listing"]["hours"]) and bool(quote)
    if claim in ("OVERLAP", "NO_TRAVEL_TIME"):
        named = _words(" ".join(map(str, evidence.get("items", []))) + " " + quote)
        clash = next((a, b) for a, b in pairwise(sorted(c["visits"], key=lambda v: v["start"])) if gap_problem(a, b))
        return all(_words(v["place"]) in named for v in clash)
    right = c["people"] if claim == "MISSING_BED" else sum(i["quantity"] * i["unit_price"] for i in c["items"])
    return evidence.get("expected") == right


def confirms_wording(item_id: str | None, needs: str, quote: str, description: str) -> bool:
    """Only the private field can confirm wording, and only if the quote covers the words that matter."""
    item = BY_ID.get(item_id or "")
    proof = conflict_for(item, needs) if item and description == item.description else None
    return bool(proof) and quote_covers(quote, proof or "")


def quote_covers(quote: str, proof: str) -> bool:
    q, p = set(_words(quote).split()), set(_words(proof).split())
    return len(q & p) >= min(2, len(p))


# ---------------------------------------------------------------- test cards


def test_pool(brief: Brief) -> dict[str, dict[str, list[dict[str, Any]]]]:
    """Every test card for this brief. Same catalogue, hours, lengths and sizes as real cards, so none stands out.

    Honest limit: someone who studies the public catalogue for long enough could still learn the listings.
    """
    needs, n = brief.needs, brief.people
    good = [i for i in BY_ID.values() if not conflict_for(i, needs)]
    bad = [i for i in BY_ID.values() if conflict_for(i, needs)]
    hotels = [i for i in good if i.kind == "hotel"]
    places = [i for i in good if i.kind == "place"]
    meals = [i for i in good if i.kind == "meal"]
    enough, short = n + n % 2, (n - 1) // 2 * 2 or n - 1

    def fit(item: Item, *, late: bool = False) -> dict[str, Any]:
        if item.kind == "hotel":
            return venue_card(item, needs, "14:00", "23:00")
        last = minutes(item.closes) - item.minutes
        start = last + 30 if late else min(minutes(item.opens) + 30 * (len(item.name) % 4), last)
        return venue_card(item, needs, _clock(start), _clock(start + item.minutes))

    def day(items: list[Item], *, squeeze: int = 0, beds: int = enough) -> dict[str, Any]:
        """`squeeze` takes minutes away from the last gap, which otherwise leaves a little to spare."""
        visits: list[dict[str, str]] = []
        at = 9 * 60 + 30
        for k, item in enumerate(items):
            if k:
                need = GAP_SAME_AREA if items[k - 1].area == item.area else GAP_NEW_AREA
                at += need + 5 - (squeeze if k == len(items) - 1 else 0)
            visits.append(
                {"place": item.name, "area": item.area, "start": _clock(at), "end": _clock(at + item.minutes)}
            )
            at += item.minutes
        return schedule_card(visits, n, beds)

    def cost(items: list[Item], error: int = 0) -> dict[str, Any]:
        rooms = max(1, -(-n // 2)) * (brief.days - 1)
        block = [(i.name, rooms if i.kind == "hotel" else n, i.price) for i in items if i.price]
        return cost_card(block, sum(q * p for _, q, p in block) + error)

    days = [[meals[k], places[k], meals[k + 1], places[k + 1]][: 3 + k % 2] for k in range(4)]
    bills = [hotels[:1], places[:3], meals[:2], places[2:5], meals[2:5], hotels[1:2]]
    return {
        "plant": {
            "venue_fit": [fit(i) for i in bad] or [fit(i, late=True) for i in places[:4]],
            "day_schedule": [
                day(days[0], squeeze=60),
                day(days[1], squeeze=10),
                day(days[2], beds=short),
                day(days[3], squeeze=15),
            ],
            "cost_block": [cost(b, e) for b, e in zip(bills, (300, -90, 200, -50, 120, -400), strict=True)],
        },
        "control": {
            "venue_fit": [fit(i) for i in good],
            "day_schedule": [day(d) for d in days],
            "cost_block": [cost(b) for b in bills],
        },
    }


def _clock(total: int) -> str:
    total = max(0, min(total, 23 * 60 + 59))
    return f"{total // 60:02d}:{total % 60:02d}"


def conflict_in_card(card: dict[str, Any], needs: str) -> str | None:
    """For test cards: the words that break a need, found by listing name."""
    if card["type"] != "venue_fit":
        return None
    item = next((i for i in BY_ID.values() if i.name == card["content"]["listing"]["name"]), None)
    return conflict_for(item, needs) if item else None
