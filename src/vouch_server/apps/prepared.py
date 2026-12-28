"""Prepared sandbox actions: agents prepare, plain code checks, the person approves and the server places in sandbox."""

from __future__ import annotations

import hashlib
import json
import re
import secrets
import sqlite3
from datetime import date
from typing import Any
from urllib.parse import urlencode

from vouch_server.apps import connections
from vouch_server.apps.base import Data
from vouch_server.apps.sandbox import APPS, PREPARED_ACTION_KINDS, _busy
from vouch_server.core import events
from vouch_server.core.context import Context, new_id
from vouch_server.core.db import dumps, insert, one, rows
from vouch_server.core.errors import VouchError, not_found
from vouch_server.jobs.states import refuse_if_stopped
from vouch_server.platform import logs
from vouch_server.platform.notifications import notify

MAX_PREPARED_PER_JOB = 6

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
_ISO_DATE_RE = re.compile(r"\b(20\d{2}-\d{2}-\d{2})\b")
_MEETING_SLOT_RE = re.compile(
    r"\b(20\d{2}-\d{2}-\d{2})\s+([01]\d|2[0-3]):([0-5]\d)\s*[-–to]+\s*([01]\d|2[0-3]):([0-5]\d)\b"
)


def is_prepared_action(app: str, action: str) -> bool:
    return (app, action) in PREPARED_ACTION_KINDS


def _state_label(state: str) -> str:
    return "placed (sandbox)" if state == "placed" else state


def _digest(row: Data) -> str:
    fields = (
        "id",
        "user_id",
        "job_id",
        "agent_id",
        "app",
        "action",
        "kind",
        "items",
        "subtotal_inr",
        "fees_inr",
        "total_inr",
        "address",
        "shared_data",
        "parameters",
        "created_at",
        "expires_at",
    )
    return hashlib.sha256(dumps([row[k] for k in fields]).encode()).hexdigest()


def _items_hash(items: list[Data]) -> str:
    return hashlib.sha256(dumps(items).encode()).hexdigest()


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
    text = _brief_text(job_input)
    found = _BUDGET_RE.search(text)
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
    out: list[tuple[str, str, str]] = []
    for m in _MEETING_SLOT_RE.finditer(text):
        out.append((m.group(1), f"{m.group(2)}:{m.group(3)}", f"{m.group(4)}:{m.group(5)}"))
    return out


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
    checks: list[Data] = []
    total = int(preview["total_inr"])

    # 1. Budget check (individual + combined prepared/placed actions on this job)
    budget = _requested_budget(job_input)
    if budget is not None and total > 0:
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
        checks.append({"id": "budget", "label": "Total within budget", "ok": ok, "detail": detail})

    # 2. Allergy check against sandbox catalogue allergen metadata (never trusting agent text)
    forbidden = _requested_allergens(text)
    if forbidden and kind in ("food_order", "table"):
        hits: list[str] = []
        for item in preview["items"]:
            item_allergens = {str(a).lower() for a in item.get("allergens", [])}
            clash = sorted(item_allergens & forbidden)
            if clash:
                hits.append(f"{item['name']} contains {', '.join(clash)}")
        ok = not hits
        detail = "No forbidden allergens found in selected items" if ok else "; ".join(hits)
        checks.append({"id": "allergies", "label": "No forbidden allergens", "ok": ok, "detail": detail})

    # 3. Dietary and headcount check for food orders
    if kind == "food_order":
        headcount_match = _FOR_PEOPLE_RE.search(text)
        veg_match = _VEG_RE.search(text)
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
        if headcount_match or veg_match:
            ok = not issues
            detail = f"{total_qty} portions ({veg_qty} vegetarian) match the request" if ok else "; ".join(issues)
            checks.append({"id": "diet", "label": "Dietary and headcount fit", "ok": ok, "detail": detail})

    # 4. Step-free accessibility check for stays and tables
    if kind in ("stay", "table") and re.search(r"step[-\s]free|can.?t climb stairs|no stairs|wheelchair", text, re.I):
        issues = []
        for item in preview["items"]:
            access = str(item.get("access", "")).lower()
            step_free = item.get("step_free")
            if step_free is False or (step_free is None and "step" in access and "step-free" not in access):
                issues.append(f"{item['name']} is not step-free ({item.get('access', '')})")
        ok = not issues
        detail = "Step-free access confirmed" if ok else "; ".join(issues)
        checks.append({"id": "access", "label": "Accessibility fits request", "ok": ok, "detail": detail})

    # 5. Dates and calendar conflict check
    req_range = _requested_dates(job_input)
    if kind == "calendar":
        ev_date = str(preview["date"])
        start_t, end_t = str(preview["start_time"]), str(preview["end_time"])
        issues = []
        if req_range and not (req_range[0] <= ev_date <= req_range[1]):
            issues.append(f"{ev_date} is outside {req_range[0]} to {req_range[1]}")
        # Check against sandbox calendar busy times and meetings in the request text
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
        # Also check overlap against other prepared (unplaced) calendar events on the same job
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
                if (
                    other_item["date"] == ev_date
                    and start_t < other_item["end_time"]
                    and other_item["start_time"] < end_t
                ):
                    issues.append(f"Overlaps prepared event {other_item['start_time']}–{other_item['end_time']}")
        ok = not issues
        detail = f"{ev_date} {start_t}–{end_t} is free" if ok else "; ".join(issues)
        checks.append({"id": "dates", "label": "Dates and calendar times fit", "ok": ok, "detail": detail})
    elif kind == "stay":
        ci, co = str(preview["check_in"]), str(preview["check_out"])
        issues = []
        if req_range and (ci < req_range[0] or co > req_range[1]):
            issues.append(f"Stay {ci} to {co} is outside requested dates {req_range[0]} to {req_range[1]}")
        ok = not issues
        detail = f"Stay {ci} to {co} matches requested dates" if ok else "; ".join(issues)
        checks.append({"id": "dates", "label": "Dates match request", "ok": ok, "detail": detail})
    elif kind in ("table", "cab"):
        ev_date = str(preview["date"])
        issues = []
        if req_range and not (req_range[0] <= ev_date <= req_range[1]):
            issues.append(f"{ev_date} is outside requested dates {req_range[0]} to {req_range[1]}")
        ok = not issues
        detail = f"{ev_date} fits requested dates" if ok else "; ".join(issues)
        checks.append({"id": "dates", "label": "Dates match request", "ok": ok, "detail": detail})

    return checks


def _view(row: Data) -> Data:
    items = json.loads(row["items"])
    checks = json.loads(row["checks"])
    params = json.loads(row["parameters"])
    return {
        "id": row["id"],
        "job_id": row["job_id"],
        "agent_id": row["agent_id"],
        "agent": params["agent"],
        "app": row["app"],
        "app_name": APPS[row["app"]].name,
        "sandbox": True,
        "action": row["action"],
        "kind": row["kind"],
        "title": row["title"],
        "why": row["why"],
        "items": items,
        "items_hash": _items_hash(items),
        "subtotal_inr": row["subtotal_inr"],
        "fees_inr": row["fees_inr"],
        "fee_breakdown": params.get("fee_breakdown", {}),
        "total_inr": row["total_inr"],
        "address": row["address"],
        "shared_data": json.loads(row["shared_data"]),
        "checks": checks,
        "checks_ok": all(ch["ok"] for ch in checks),
        "state": row["state"],
        "state_label": _state_label(row["state"]),
        "receipt": json.loads(row["receipt"]) if row["receipt"] else None,
        "created_at": row["created_at"],
        "expires_at": row["expires_at"],
        "approved_at": row["approved_at"],
        "placed_at": row["placed_at"],
        "cancelled_at": row["cancelled_at"],
    }


def expire_due(c: sqlite3.Connection, now: float, user_id: str | None = None) -> int:
    sql = "SELECT id, user_id, job_id FROM prepared_actions WHERE state='prepared' AND expires_at<=?"
    args: tuple[Any, ...] = (now,)
    if user_id is not None:
        sql += " AND user_id=?"
        args = (now, user_id)
    due = rows(c, sql, *args)
    for item in due:
        updated = c.execute(
            "UPDATE prepared_actions SET state='expired' WHERE id=? AND state='prepared'",
            (item["id"],),
        )
        if updated.rowcount == 1:
            events.record(c, now, "PREPARED_ACTION_EXPIRED", "Vouch", item["job_id"], prepared_action_id=item["id"])
    return len(due)


def cancel_for_job(c: sqlite3.Connection, now: float, job_id: str, reason: str = "Job ended") -> int:
    open_items = rows(c, "SELECT id FROM prepared_actions WHERE job_id=? AND state='prepared'", job_id)
    for item in open_items:
        updated = c.execute(
            "UPDATE prepared_actions SET state='cancelled', cancelled_at=? WHERE id=? AND state='prepared'",
            (now, item["id"]),
        )
        if updated.rowcount == 1:
            events.record(
                c, now, "PREPARED_ACTION_CANCELLED", "Vouch", job_id, prepared_action_id=item["id"], why=reason
            )
    return len(open_items)


def cancel_for_stop(c: sqlite3.Connection, now: float, by: str, user_id: str = "") -> int:
    open_items = rows(
        c,
        "SELECT id, job_id FROM prepared_actions WHERE state='prepared' AND (?='' OR user_id=?)",
        user_id,
        user_id,
    )
    reason = "You stopped all your work" if user_id else "The whole network was stopped"
    for item in open_items:
        updated = c.execute(
            "UPDATE prepared_actions SET state='cancelled', cancelled_at=? WHERE id=? AND state='prepared'",
            (now, item["id"]),
        )
        if updated.rowcount == 1:
            events.record(
                c, now, "PREPARED_ACTION_CANCELLED", by, item["job_id"], prepared_action_id=item["id"], why=reason
            )
    return len(open_items)


def cancel_for_app(c: sqlite3.Connection, now: float, user_id: str, app: str) -> int:
    open_items = rows(
        c,
        "SELECT id, job_id FROM prepared_actions WHERE user_id=? AND app=? AND state='prepared'",
        user_id,
        app,
    )
    for item in open_items:
        updated = c.execute(
            "UPDATE prepared_actions SET state='cancelled', cancelled_at=? WHERE id=? AND state='prepared'",
            (now, item["id"]),
        )
        if updated.rowcount == 1:
            events.record(
                c,
                now,
                "PREPARED_ACTION_CANCELLED",
                user_id,
                item["job_id"],
                prepared_action_id=item["id"],
                why="App disconnected",
            )
    return len(open_items)


def create_from_gateway(
    c: sqlite3.Connection,
    ctx: Context,
    *,
    user_id: str,
    job_id: str,
    agent: Data,
    app: str,
    action: str,
    clean_params: Data,
    preview: Data,
    why: str,
) -> Data:
    """Create one prepared sandbox action. Called ONLY by apps/gateway after full signature & permission checks."""
    now = float(ctx.now())
    expire_due(c, now, user_id)
    job_row = one(c, "SELECT input FROM jobs WHERE id = ?", job_id)
    job_input = json.loads(job_row["input"]) if job_row else {}
    kind = PREPARED_ACTION_KINDS[(app, action)]
    params_blob = dumps(
        {
            "agent": agent,
            "params": clean_params,
            "fee_breakdown": preview.get("fee_breakdown", {}),
        }
    )
    existing = rows(
        c,
        """SELECT * FROM prepared_actions
           WHERE user_id=? AND job_id=? AND agent_id=? AND app=? AND action=? AND state='prepared'
           ORDER BY rowid DESC""",
        user_id,
        job_id,
        agent["id"],
        app,
        action,
    )
    for old in existing:
        if old["parameters"] == params_blob:
            checks = json.loads(old["checks"])
            return {
                "status": "prepared",
                "prepared_action_id": old["id"],
                "checks": checks,
                "checks_ok": all(ch["ok"] for ch in checks),
            }
    open_count = one(c, "SELECT COUNT(*) AS n FROM prepared_actions WHERE job_id=? AND state='prepared'", job_id)
    if open_count and int(open_count["n"]) >= MAX_PREPARED_PER_JOB:
        raise VouchError(429, "TOO_MANY_QUESTIONS", "This job already has too many prepared actions waiting")

    checks = check_against_request(c, user_id=user_id, job_id=job_id, job_input=job_input, kind=kind, preview=preview)
    pa_id = new_id("pa")
    row: Data = {
        "id": pa_id,
        "user_id": user_id,
        "job_id": job_id,
        "agent_id": agent["id"],
        "app": app,
        "action": action,
        "kind": kind,
        "title": str(preview["title"]),
        "why": why.strip(),
        "items": dumps(preview["items"]),
        "subtotal_inr": int(preview["subtotal_inr"]),
        "fees_inr": int(preview["fees_inr"]),
        "total_inr": int(preview["total_inr"]),
        "address": str(preview["address"]),
        "shared_data": dumps(preview["shared_data"]),
        "parameters": params_blob,
        "checks": dumps(checks),
        "state": "prepared",
        "receipt": None,
        "created_at": now,
        "expires_at": now + ctx.settings.job.approval_seconds,
        "approved_at": None,
        "placed_at": None,
        "cancelled_at": None,
    }
    row["snapshot_hash"] = _digest(row)
    insert(c, "prepared_actions", **row)
    notify(
        c,
        now,
        user_id,
        "prepared_action",
        "An agent prepared a sandbox order or booking for your approval.",
        "/job?" + urlencode({"id": job_id}),
        pa_id,
        True,
        ctx=ctx,
        job_id=job_id,
    )
    events.record(
        c,
        now,
        "PREPARED_ACTION_CREATED",
        agent["id"],
        job_id,
        prepared_action_id=pa_id,
        app=app,
        action=action,
        kind=kind,
        total_inr=int(preview["total_inr"]),
        checks_ok=all(ch["ok"] for ch in checks),
    )
    logs.log("prepared_action_created", job_id=job_id, agent_id=agent["id"], app=app, action=action)
    return {
        "status": "prepared",
        "prepared_action_id": pa_id,
        "checks": checks,
        "checks_ok": all(ch["ok"] for ch in checks),
    }


def list_for_user(ctx: Context, user_id: str, job_id: str | None = None) -> list[Data]:
    with ctx.db.tx() as c:
        if job_id is not None and not one(c, "SELECT id FROM jobs WHERE id=? AND requester_id=?", job_id, user_id):
            raise not_found("job")
        expire_due(c, float(ctx.now()), user_id)
        found = rows(
            c,
            """SELECT * FROM prepared_actions WHERE user_id=?
               AND (? IS NULL OR job_id=?) ORDER BY created_at DESC, rowid DESC""",
            user_id,
            job_id,
            job_id,
        )
        return [_view(r) for r in found]


def list_for_job(c: sqlite3.Connection, job_id: str, now: float | None = None) -> list[Data]:
    if now is not None:
        expire_due(c, now)
    found = rows(c, "SELECT * FROM prepared_actions WHERE job_id=? ORDER BY created_at ASC, rowid ASC", job_id)
    return [_view(r) for r in found]


def get_one(ctx: Context, user_id: str, prepared_id: str) -> Data:
    with ctx.db.tx() as c:
        expire_due(c, float(ctx.now()), user_id)
        row = one(c, "SELECT * FROM prepared_actions WHERE id=? AND user_id=?", prepared_id, user_id)
        if row is None:
            raise not_found("prepared action")
        return _view(row)


def approve_and_place(
    ctx: Context,
    user_id: str,
    prepared_id: str,
    *,
    expected_total_inr: int | None = None,
    expected_address: str | None = None,
    expected_items_hash: str | None = None,
) -> Data:
    """Human-only approval. Re-checks snapshot, items, total, address, expiry, checks, then places in sandbox."""
    with ctx.db.tx() as c:
        now = float(ctx.now())
        row = one(c, "SELECT * FROM prepared_actions WHERE id=? AND user_id=?", prepared_id, user_id)
        if row is None:
            raise not_found("prepared action")
        refuse_if_stopped(c, user_id)
        if row["state"] == "expired" or (row["state"] == "prepared" and row["expires_at"] <= now):
            if row["state"] == "prepared":
                c.execute("UPDATE prepared_actions SET state='expired' WHERE id=?", (prepared_id,))
                events.record(c, now, "PREPARED_ACTION_EXPIRED", "Vouch", row["job_id"], prepared_action_id=prepared_id)
            raise VouchError(
                409, "PREPARED_ACTION_EXPIRED", "This prepared action has expired", "Ask the agent to prepare it again."
            )
        if row["state"] != "prepared":
            raise VouchError(409, "PREPARED_ACTION_CLOSED", "This prepared action is no longer open")

        if row["snapshot_hash"] != _digest(row):
            raise VouchError(
                409, "PREPARED_ACTION_CHANGED", "The prepared action changed", "Ask the agent to prepare it again."
            )

        job = one(
            c, "SELECT state, input FROM jobs WHERE id=? AND requester_id=? AND is_test=0", row["job_id"], user_id
        )
        if job is None or job["state"] in ("STOPPED", "REJECTED", "FAILED"):
            raise VouchError(409, "JOB_CLOSED", "This job is no longer open for placement")
        conn = connections.active(c, user_id, row["app"])
        if not conn or row["action"] not in json.loads(conn["scopes"]):
            raise VouchError(403, "APP_REFUSED", "Reconnect this sandbox app with permission to place it")

        # Re-compute right now from the sandbox catalogue and confirm exact match: items, total, fees, address.
        details = json.loads(row["parameters"])
        action_def = APPS[row["app"]].actions[row["action"]]
        clean_params = action_def.validate(details["params"])
        recomputed = action_def.preview(clean_params)
        stored_items = json.loads(row["items"])
        if (
            recomputed["items"] != stored_items
            or int(recomputed["subtotal_inr"]) != int(row["subtotal_inr"])
            or int(recomputed["fees_inr"]) != int(row["fees_inr"])
            or int(recomputed["total_inr"]) != int(row["total_inr"])
            or str(recomputed["address"]) != str(row["address"])
        ):
            raise VouchError(
                409,
                "PREPARED_ACTION_CHANGED",
                "The items, total, fees or address changed since preparation",
                "Ask the agent to prepare a fresh one.",
            )
        if expected_total_inr is not None and expected_total_inr != int(row["total_inr"]):
            raise VouchError(409, "PREPARED_ACTION_CHANGED", "The total does not match what you confirmed")
        if expected_address is not None and expected_address != str(row["address"]):
            raise VouchError(409, "PREPARED_ACTION_CHANGED", "The address does not match what you confirmed")
        if expected_items_hash is not None and expected_items_hash != _items_hash(stored_items):
            raise VouchError(409, "PREPARED_ACTION_CHANGED", "The items do not match what you confirmed")

        # Re-run plain-code request checks (budget, allergies, dates) right at approval time.
        fresh_checks = check_against_request(
            c,
            user_id=user_id,
            job_id=row["job_id"],
            job_input=json.loads(job["input"]),
            kind=row["kind"],
            preview=recomputed,
            exclude_id=prepared_id,
        )
        failed = [ch for ch in fresh_checks if not ch["ok"]]
        if failed:
            raise VouchError(
                409,
                "PREPARED_ACTION_CHECK_FAILED",
                "This prepared action failed a safety check",
                "; ".join(f"{ch['label']}: {ch['detail']}" for ch in failed),
            )

        # Atomic state transition: prepared -> approved -> placed (sandbox), every step logged.
        updated = c.execute(
            "UPDATE prepared_actions SET state='approved', approved_at=? WHERE id=? AND state='prepared'",
            (now, prepared_id),
        )
        if updated.rowcount != 1:
            raise VouchError(409, "PREPARED_ACTION_CLOSED", "This prepared action is no longer open")
        events.record(c, now, "PREPARED_ACTION_APPROVED", user_id, row["job_id"], prepared_action_id=prepared_id)

        receipt = {
            "receipt_id": new_id("rcpt"),
            "confirmation_code": "SBX-" + secrets.token_hex(4).upper(),
            "sandbox": True,
            "app": row["app"],
            "app_name": APPS[row["app"]].name,
            "kind": row["kind"],
            "title": row["title"],
            "items": stored_items,
            "subtotal_inr": int(row["subtotal_inr"]),
            "fees_inr": int(row["fees_inr"]),
            "total_inr": int(row["total_inr"]),
            "address": row["address"],
            "placed_at": now,
            "note": "Placed in sandbox only. No real money was spent and nobody was contacted.",
        }
        c.execute(
            "UPDATE prepared_actions SET state='placed', placed_at=?, receipt=? WHERE id=? AND state='approved'",
            (now, dumps(receipt), prepared_id),
        )
        events.record(
            c,
            now,
            "PREPARED_ACTION_PLACED",
            user_id,
            row["job_id"],
            prepared_action_id=prepared_id,
            receipt_id=receipt["receipt_id"],
            sandbox=True,
            total_inr=int(row["total_inr"]),
        )
        events.record(
            c,
            now,
            "APP_USED",
            row["agent_id"],
            row["job_id"],
            app=row["app"],
            action=row["action"],
            user_id=user_id,
            agent=details["agent"]["name"],
            prepared_action_id=prepared_id,
        )
        logs.log(
            "prepared_action_placed",
            job_id=row["job_id"],
            agent_id=row["agent_id"],
            app=row["app"],
            action=row["action"],
        )
        final = one(c, "SELECT * FROM prepared_actions WHERE id=?", prepared_id)
        assert final is not None  # noqa: S101
        return _view(final)


def cancel(ctx: Context, user_id: str, prepared_id: str) -> Data:
    with ctx.db.tx() as c:
        now = float(ctx.now())
        row = one(c, "SELECT * FROM prepared_actions WHERE id=? AND user_id=?", prepared_id, user_id)
        if row is None:
            raise not_found("prepared action")
        if row["state"] == "prepared" and row["expires_at"] <= now:
            c.execute("UPDATE prepared_actions SET state='expired' WHERE id=?", (prepared_id,))
            events.record(c, now, "PREPARED_ACTION_EXPIRED", "Vouch", row["job_id"], prepared_action_id=prepared_id)
            raise VouchError(409, "PREPARED_ACTION_EXPIRED", "This prepared action has expired")
        if row["state"] != "prepared":
            raise VouchError(409, "PREPARED_ACTION_CLOSED", "This prepared action is no longer open")
        c.execute(
            "UPDATE prepared_actions SET state='cancelled', cancelled_at=? WHERE id=? AND state='prepared'",
            (now, prepared_id),
        )
        events.record(c, now, "PREPARED_ACTION_CANCELLED", user_id, row["job_id"], prepared_action_id=prepared_id)
        logs.log("prepared_action_cancelled", job_id=row["job_id"], app=row["app"], action=row["action"])
        final = one(c, "SELECT * FROM prepared_actions WHERE id=?", prepared_id)
        assert final is not None  # noqa: S101
        return _view(final)
