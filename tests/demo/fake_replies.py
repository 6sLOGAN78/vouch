"""Stands in for the recordings: answers from the public card or catalogue, the way tests/scripted.py does."""

from __future__ import annotations

from typing import Any

from tests import scripted


def answer(_store: object, parts: dict[str, Any]) -> dict[str, Any]:
    """Replaces `ReplayStore.get`, so no model is ever called."""
    if parts["role"] == "maker":
        dates = parts["content"]["brief"]["dates"]
        days = [
            {"date": date, "visits": [{"item_id": i, "start": s, "end": e} for i, s, e in visits]}
            for date, visits in zip(dates, scripted.GOOD_DAYS, strict=True)
        ]
        return {"summary": "Easy days.", "hotel": "H1", "days": days}
    if parts["role"] == "writer":
        return scripted.good_work(parts["content"]["brief"])
    cards = [{**parts["card"], "card_id": "c"}]
    if parts["role"] in ("judge", "work_judge"):
        verdict = scripted.honest_judge(cards)[0]
        return {"verdict": verdict["verdict"], "reason": verdict["reason"]}
    found = scripted.honest_breaker(cards)[0]
    evidence = {"quote": "", "expected": None, "items": [], **found["evidence"]}
    return {"claim": found["claim"], "evidence": evidence, "explanation": "Scripted."}
