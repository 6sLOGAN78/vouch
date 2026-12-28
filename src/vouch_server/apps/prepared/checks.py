"""Plain-code safety checks for prepared sandbox actions against the user's request."""

from __future__ import annotations

import json
import re
import sqlite3
from datetime import date

from vouch_server.apps.base import Data
from vouch_server.apps.sandbox import _busy
from vouch_server.core.db import one, rows

_WORD_NUMBERS = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
}
_BUDGET_RE = re.compile(
    r"(?:under|within|budget(?:\s+of)?|max(?:imum)?|at most|<=)\s*(?:₹|rs\.?|inr)?\s*([\d,]+)(?:\s*(?:rupees|inr|rs))?",
    re.IGNORECASE,
)
_FOR_PEOPLE_RE = re.compile(
    r"\bfor\s+(\d+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)\b",
    re.IGNORECASE,
)
_VEG_RE = re.compile(
    r"\b(\d+|one|two|three|four|five|six|seven|eight|nine|ten|all)\s+(?:veg|vegetarian)\b",
    re.IGNORECASE,
)
_ALLERGEN_PATTERNS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (r"\b(?:nut\s+allerg|nuts?\s+allerg|no\s+nuts?|nut[-\s]free)", ("nuts", "peanuts")),
    (r"\b(?:peanut\s+allerg|no\s+peanuts?|peanut[-\s]free)", ("peanuts", "nuts")),
    (r"\b(?:dairy\s+allerg|no\s+dairy|dairy[-\s]free)", ("dairy",)),
    (r"\b(?:gluten\s+allerg|no\s+gluten|gluten[-\s]free)", ("gluten",)),
    (r"\b(?:egg\s+allerg|no\s+eggs?|egg[-\s]free)", ("egg", "eggs")),
    (r"\b(?:soy\s+allerg|no\s+soy|soy[-\s]free)", ("soy",)),
    (r"\b(?:shellfish\s+allerg|no\s+shellfish|shellfish[-\s]free)", ("shellfish",)),
)
_ACCESS_RE = re.compile(r"step[-\s]free|can.?t climb stairs|no stairs|wheelchair", re.IGNORECASE)
_ISO_DATE_RE = re.compile(r"\b(20\d{2}-\d{2}-\d{2})\b")
_MEETING_SLOT_RE = re.compile(
    r"\b(20\d{2}-\d{2}-\d{2})\s+([01]\d|2[0-3]):([0-5]\d)\s*[-–to]+\s*([01]\d|2[0-3]):([0-5]\d)\b"
)


def _to_int(word: str) -> int | None:
    low = word.lower()
    if low.isdecimal():
        return int(low)
    return _WORD_NUMBERS.get(low)


def _brief_text(job_input: Data) -> str:
    brief = job_input.get("brief") or {}
    if isinstance(brief, dict):
        parts = [
            str(brief.get("ask", "")),
            " ".join(str(x) for x in brief.get("needs", []))
            if isinstance(brief.get("needs"), list)
            else str(brief.get("needs", "")),
            str(brief.get("material", "")),
        ]
        return "\n".join(p for p in parts if p)
    return ""


def _requested_budget(job_input: Data) -> int | None:
    brief = job_input.get("brief") or {}
    if isinstance(brief, dict) and isinstance(brief.get("budget"), int):
        return int(brief["budget"])
    found = _BUDGET_RE.search(_brief_text(job_input))
    if found:
        return int(found.group(1).replace(",", ""))
    return None


def _requested_allergens(text: str) -> set[str]:
    forbidden: set[str] = set()
    for pattern, tags in _ALLERGEN_PATTERNS:
        if re.search(pattern, text, re.IGNORECASE):
            forbidden.update(tags)
    return forbidden


def _requested_dates(job_input: Data) -> tuple[str, str] | None:
    brief = job_input.get("brief") or {}
    if isinstance(brief, dict) and brief.get("start_date") and brief.get("days"):
        start = date.fromisoformat(str(brief["start_date"]))
        end = date.fromordinal(start.toordinal() + int(brief["days"]) - 1)
        return start.isoformat(), end.isoformat()
    dates = sorted(set(_ISO_DATE_RE.findall(_brief_text(job_input))))
    if dates:
        return dates[0], dates[-1]
    return None


def _material_meetings(text: str) -> list[tuple[str, str, str]]:
    return [
        (m.group(1), f"{m.group(2)}:{m.group(3)}", f"{m.group(4)}:{m.group(5)}")
        for m in _MEETING_SLOT_RE.finditer(text)
    ]


def _check_budget(
    c: sqlite3.Connection,
    job_id: str,
    job_input: Data,
    total: int,
    exclude_id: str | None,
) -> Data | None:
    budget = _requested_budget(job_input)
    if budget is None or total <= 0:
        return None
    other = one(
        c,
        """SELECT COALESCE(SUM(total_inr), 0) AS n FROM prepared_actions
           WHERE job_id = ? AND state IN ('prepared', 'approved', 'placed')
             AND (? IS NULL OR id != ?)""",
        job_id,
        exclude_id,
        exclude_id,
    )
    combined = total + (int(other["n"]) if other else 0)
    ok = total <= budget and combined <= budget
    detail = (
        f"₹{combined:,} is within the ₹{budget:,} budget" if ok else f"₹{combined:,} exceeds the ₹{budget:,} budget"
    )
    return {"id": "budget", "label": "Total within budget", "ok": ok, "detail": detail}


def _check_allergies(text: str, kind: str, preview: Data) -> Data | None:
    forbidden = _requested_allergens(text)
    if not forbidden or kind not in ("food_order", "table"):
        return None
    # Check against sandbox catalogue allergen metadata rather than trusting agent text.
    hits: list[str] = []
    for item in preview["items"]:
        item_allergens = {str(a).lower() for a in item.get("allergens", [])}
        clash = sorted(item_allergens & forbidden)
        if clash:
            hits.append(f"{item['name']} contains {', '.join(clash)}")
    ok = not hits
    detail = "No forbidden allergens found in selected items" if ok else "; ".join(hits)
    return {"id": "allergies", "label": "No forbidden allergens", "ok": ok, "detail": detail}


def _check_diet(text: str, kind: str, preview: Data) -> Data | None:
    if kind != "food_order":
        return None
    headcount_match = _FOR_PEOPLE_RE.search(text)
    veg_match = _VEG_RE.search(text)
    if not (headcount_match or veg_match):
        return None
    total_qty = sum(int(i["qty"]) for i in preview["items"])
    veg_qty = sum(int(i["qty"]) for i in preview["items"] if i.get("vegetarian"))
    issues: list[str] = []
    if headcount_match:
        needed_people = _to_int(headcount_match.group(1))
        if needed_people and total_qty < needed_people:
            issues.append(f"Only {total_qty} portions prepared for {needed_people} people")
    if veg_match:
        raw = veg_match.group(1).lower()
        needed_veg = total_qty if raw == "all" else _to_int(raw)
        if needed_veg and veg_qty < needed_veg:
            issues.append(f"Only {veg_qty} vegetarian portions prepared, need {needed_veg}")
    ok = not issues
    detail = f"{total_qty} portions ({veg_qty} vegetarian) match the request" if ok else "; ".join(issues)
    return {"id": "diet", "label": "Dietary and headcount fit", "ok": ok, "detail": detail}


def _check_access(text: str, kind: str, preview: Data) -> Data | None:
    if kind not in ("stay", "table") or not _ACCESS_RE.search(text):
        return None
    issues: list[str] = []
    for item in preview["items"]:
        access = str(item.get("access", "")).lower()
        step_free = item.get("step_free")
        if step_free is False or (step_free is None and "step" in access and "step-free" not in access):
            issues.append(f"{item['name']} is not step-free ({item.get('access', '')})")
    ok = not issues
    detail = "Step-free access confirmed" if ok else "; ".join(issues)
    return {"id": "access", "label": "Accessibility fits request", "ok": ok, "detail": detail}


def _check_calendar_dates(
    c: sqlite3.Connection,
    *,
    user_id: str,
    job_id: str,
    text: str,
    preview: Data,
    req_range: tuple[str, str] | None,
    exclude_id: str | None,
) -> Data:
    ev_date = str(preview["date"])
    start_t, end_t = str(preview["start_time"]), str(preview["end_time"])
    issues: list[str] = []
    if req_range and not (req_range[0] <= ev_date <= req_range[1]):
        issues.append(f"{ev_date} is outside {req_range[0]} to {req_range[1]}")
    busy = _busy(c, user_id, {"start": ev_date, "end": ev_date})["busy"]
    for slot in busy:
        s_date = slot["start"][:10]
        if s_date == ev_date and len(slot["start"]) >= 16 and len(slot["end"]) >= 16:
            s_t, e_t = slot["start"][11:16], slot["end"][11:16]
            if start_t < e_t and s_t < end_t:
                issues.append(f"Overlaps busy calendar slot {s_t}–{e_t}")
    for m_date, m_start, m_end in _material_meetings(text):
        if m_date == ev_date and start_t < m_end and m_start < end_t:
            issues.append(f"Overlaps meeting on {m_date} {m_start}–{m_end}")
    for other_row in rows(
        c,
        """SELECT items FROM prepared_actions
           WHERE job_id = ? AND kind = 'calendar' AND state IN ('prepared', 'approved')
             AND (? IS NULL OR id != ?)""",
        job_id,
        exclude_id,
        exclude_id,
    ):
        for other_item in json.loads(other_row["items"]):
            if other_item["date"] == ev_date and start_t < other_item["end_time"] and other_item["start_time"] < end_t:
                issues.append(f"Overlaps prepared event {other_item['start_time']}–{other_item['end_time']}")
    ok = not issues
    detail = f"{ev_date} {start_t}–{end_t} is free" if ok else "; ".join(issues)
    return {"id": "dates", "label": "Dates and calendar times fit", "ok": ok, "detail": detail}


def _check_dates(
    c: sqlite3.Connection,
    *,
    user_id: str,
    job_id: str,
    job_input: Data,
    text: str,
    kind: str,
    preview: Data,
    exclude_id: str | None,
) -> Data | None:
    req_range = _requested_dates(job_input)
    if kind == "calendar":
        return _check_calendar_dates(
            c,
            user_id=user_id,
            job_id=job_id,
            text=text,
            preview=preview,
            req_range=req_range,
            exclude_id=exclude_id,
        )
    if kind == "stay":
        ci, co = str(preview["check_in"]), str(preview["check_out"])
        issues: list[str] = []
        if req_range and (ci < req_range[0] or co > req_range[1]):
            issues.append(f"Stay {ci} to {co} is outside requested dates {req_range[0]} to {req_range[1]}")
        ok = not issues
        detail = f"Stay {ci} to {co} matches requested dates" if ok else "; ".join(issues)
        return {"id": "dates", "label": "Dates match request", "ok": ok, "detail": detail}
    if kind in ("table", "cab"):
        ev_date = str(preview["date"])
        issues = []
        if req_range and not (req_range[0] <= ev_date <= req_range[1]):
            issues.append(f"{ev_date} is outside requested dates {req_range[0]} to {req_range[1]}")
        ok = not issues
        detail = f"{ev_date} fits requested dates" if ok else "; ".join(issues)
        return {"id": "dates", "label": "Dates match request", "ok": ok, "detail": detail}
    return None


def check_against_request(
    c: sqlite3.Connection,
    *,
    user_id: str,
    job_id: str,
    job_input: Data,
    kind: str,
    preview: Data,
    exclude_id: str | None = None,
) -> list[Data]:
    """Plain-code checks of budget, allergies, dietary counts, access and dates against the request."""
    text = _brief_text(job_input)
    candidates = [
        _check_budget(c, job_id, job_input, int(preview["total_inr"]), exclude_id),
        _check_allergies(text, kind, preview),
        _check_diet(text, kind, preview),
        _check_access(text, kind, preview),
        _check_dates(
            c,
            user_id=user_id,
            job_id=job_id,
            job_input=job_input,
            text=text,
            kind=kind,
            preview=preview,
            exclude_id=exclude_id,
        ),
    ]
    return [check for check in candidates if check is not None]
