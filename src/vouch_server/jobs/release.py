"""What a person finally receives. No database here, so a test card cannot reach it even by mistake."""

from __future__ import annotations

from typing import Any

from vouch_server.jobs.types.catalogue import BY_ID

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


def gate(
    report: dict[str, Any],
    *,
    min_judge_mean: float = 0.8,
    min_judge_case: float = 0.5,
    require_enough: bool = False,
    max_false_alarms: int = 0,
) -> dict[str, Any]:
    """Release gate over an `evaluation.py` report: deterministic tests + scored judge + runtime metrics."""
    reasons: list[str] = []
    det = report.get("deterministic") or {}
    det_total = int(det.get("total", 0))
    det_passed = int(det.get("passed", 0))
    det_failed = list(det.get("failed", []))
    det_ok = bool(det.get("ok")) and det_total > 0 and det_passed == det_total and not det_failed
    if det_total <= 0:
        reasons.append("No deterministic tests were run.")
    elif not det_ok:
        reasons.append(f"Deterministic tests failed: {', '.join(det_failed) or f'{det_passed}/{det_total}'}.")

    judge = report.get("judge") or {}
    mean_m = judge.get("mean") or {}
    min_m = judge.get("min") or {}
    mean_val = mean_m.get("value")
    min_val = min_m.get("value")
    samples = int(mean_m.get("samples", 0))
    enough = bool(mean_m.get("enough", False))
    judge_ok = True
    if mean_val is None or samples <= 0:
        judge_ok = False
        reasons.append("No scored judge cases were run.")
    else:
        if float(mean_val) < min_judge_mean:
            judge_ok = False
            reasons.append(f"Judge mean score {mean_val:.2f} is below threshold {min_judge_mean:.2f}.")
        if min_val is not None and float(min_val) < min_judge_case:
            judge_ok = False
            reasons.append(f"Lowest judge case score {min_val:.2f} is below threshold {min_judge_case:.2f}.")
        if require_enough and not enough:
            judge_ok = False
            reasons.append(f"Not enough scored judge samples ({samples} < 5).")

    metrics = report.get("metrics") or {}
    false_alarms = metrics.get("false_alarms") or {}
    if false_alarms.get("samples", 0) and int(false_alarms.get("value") or 0) > max_false_alarms:
        reasons.append(f"False alarms ({false_alarms['value']}) exceeded limit ({max_false_alarms}).")
    on_time = metrics.get("on_time") or {}
    if on_time.get("samples", 0) and int(on_time.get("value") or 0) < int(on_time["samples"]):
        reasons.append(f"Timed out or failed runs ({on_time['value']}/{on_time['samples']} on time).")

    return {
        "allowed": not reasons,
        "reasons": reasons,
        "deterministic": {"passed": det_passed, "total": det_total, "ok": det_ok, "failed": det_failed},
        "judge": {
            "mean": mean_val,
            "min": min_val,
            "samples": samples,
            "enough": enough,
            "threshold": min_judge_mean,
            "min_case_threshold": min_judge_case,
            "ok": judge_ok,
        },
        "metrics": metrics,
    }
