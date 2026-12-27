"""What a person finally receives. No database here, so a test card cannot reach it even by mistake."""

from __future__ import annotations

from typing import Any

from vouch_server.jobtypes.catalogue import BY_ID

TRIP_CHECKED = [
    "Every price, line and the total",
    "The budget",
    "Opening hours and dates",
    "Overlaps and travel time",
    "A bed for everyone every night",
    "Every listing, read against your needs by two separate agents",
]
TRIP_NOT_CHECKED = [
    "Whether the listings themselves are true",
    "Weather, traffic and local closures",
    "Anything you did not mention in your needs",
    "Availability: nothing has been booked",
]


def view(plan: dict[str, Any], people: int, budget: int, previous: dict[str, Any] | None = None) -> dict[str, Any]:
    """The plan in the shape people read. Names and prices come from the catalogue."""
    before = {(d["date"], v["item_id"]) for d in previous["days"] for v in d["visits"]} if previous else None
    said = plan.get("descriptions", {})
    stays = [
        {
            "item_id": s["item_id"],
            "name": BY_ID[s["item_id"]].name,
            "area": BY_ID[s["item_id"]].area,
            "nights": s["nights"],
            "rooms": s["rooms"],
            "beds": s["rooms"] * BY_ID[s["item_id"]].beds,
            "description": said.get(s["item_id"], BY_ID[s["item_id"]].description),
        }
        for s in plan["stays"]
    ]
    days = [
        {
            "date": d["date"],
            "visits": [
                {
                    "item_id": v["item_id"],
                    "name": BY_ID[v["item_id"]].name,
                    "kind": BY_ID[v["item_id"]].kind,
                    "area": BY_ID[v["item_id"]].area,
                    "start": v["start"],
                    "end": v["end"],
                    "description": said.get(v["item_id"], BY_ID[v["item_id"]].description),
                    "changed": before is not None and (d["date"], v["item_id"]) not in before,
                }
                for v in sorted(d["visits"], key=lambda v: v["start"])
            ],
        }
        for d in plan["days"]
    ]
    lines = [
        {
            "item_id": x["item_id"],
            "label": BY_ID[x["item_id"]].name,
            "qty": x["qty"],
            "unit_price": plan.get("prices", {}).get(x["item_id"], BY_ID[x["item_id"]].price),
            "amount": x["amount"],
        }
        for x in plan["lines"]
    ]
    return {
        "summary": plan["summary"],
        "stays": stays,
        "days": days,
        "lines": lines,
        "total": plan["total"],
        "budget": budget,
        "beds": min((s["beds"] for s in stays), default=0),
        "people": people,
    }


def certificate(
    job_id: str,
    revision: int,
    accepted_at: float,
    plan: dict[str, Any],
    crew: list[dict[str, str]],
    dismissed: list[dict[str, str]],
    checked: list[str],
    not_checked: list[str],
) -> dict[str, Any]:
    return {
        "job_id": job_id,
        "revision": revision,
        "accepted_at": accepted_at,
        "total": plan.get("total"),  # only a trip has one
        "crew": crew,
        "checked": checked,
        "not_checked": not_checked,
        "dismissed": dismissed,
    }
