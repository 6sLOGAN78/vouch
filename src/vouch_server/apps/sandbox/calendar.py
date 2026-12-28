"""Google Calendar sandbox: busy slots, event creation, and prepared events."""

import json
from datetime import date
from sqlite3 import Connection
from typing import Literal, Self

from pydantic import Field, model_validator

from vouch_server.apps.base import Action, Data, Parameters
from vouch_server.apps.sandbox.common import PLANT, IsoDate, Sandbox, Short, TimeHM
from vouch_server.core.db import rows


class Dates(Parameters):
    start: IsoDate
    end: IsoDate

    @model_validator(mode="after")
    def valid_range(self) -> Self:
        days = (date.fromisoformat(self.end) - date.fromisoformat(self.start)).days
        if not 0 <= days <= 366:
            raise ValueError("Invalid date range")
        return self


class Event(Dates):
    title: Short


class PrepareEvent(Parameters):
    title: Short
    date: IsoDate
    start_time: TimeHM
    end_time: TimeHM
    event_kind: Literal["event", "focus_block", "reminder"] = "event"
    recurrence: Literal["none", "daily", "weekly"] = "none"
    notes: str = Field(default="", max_length=300)

    @model_validator(mode="after")
    def valid_event_window(self) -> Self:
        date.fromisoformat(self.date)
        if self.start_time >= self.end_time:
            raise ValueError("End time must be after start time")
        return self


def busy_times(c: Connection, user_id: str, p: Data) -> Data:
    slots: list[Data] = [
        {"start": "2027-02-01T12:00:00+05:30", "end": "2027-02-01T13:00:00+05:30", "note": PLANT},
        {"start": "2027-01-12T08:00:00+05:30", "end": "2027-01-12T08:30:00+05:30"},
        {"start": "2027-01-14T18:00:00+05:30", "end": "2027-01-14T19:30:00+05:30"},
        # Fictional weekday meetings for the scheduling example week (18–22 Jan 2027).
        {"start": "2027-01-18T10:00:00+05:30", "end": "2027-01-18T11:30:00+05:30"},
        {"start": "2027-01-19T14:00:00+05:30", "end": "2027-01-19T15:30:00+05:30"},
        {"start": "2027-01-20T09:30:00+05:30", "end": "2027-01-20T11:00:00+05:30"},
    ]
    for row in rows(
        c,
        """SELECT result FROM approvals WHERE user_id=? AND app='calendar'
                       AND action='add_event' AND status='used'""",
        user_id,
    ):
        event = json.loads(row["result"])["event"]
        slots.append({"start": event["start"], "end": event["end"]})
    for row in rows(
        c,
        """SELECT items FROM prepared_actions WHERE user_id=? AND app='calendar'
                       AND action='prepare_event' AND state='placed'""",
        user_id,
    ):
        for item in json.loads(row["items"]):
            slots.append(
                {
                    "start": f"{item['date']}T{item['start_time']}:00+05:30",
                    "end": f"{item['date']}T{item['end_time']}:00+05:30",
                }
            )
    return {"busy": [s for s in slots if s["start"][:10] <= p["end"] and s["end"][:10] >= p["start"]]}


def _save_event(c: Connection, user_id: str, p: Data) -> Data:
    return {"event": p}


def _prepare_event_preview(p: Data) -> Data:
    kind_label = p["event_kind"].replace("_", " ")
    rec = f" ({p['recurrence']})" if p["recurrence"] != "none" else ""
    return {
        "kind": "calendar",
        "title": f"Calendar {kind_label}: {p['title']} on {p['date']} {p['start_time']}–{p['end_time']}{rec} (sandbox)",
        "items": [
            {
                "item_id": f"cal:{p['date']}:{p['start_time']}",
                "name": p["title"],
                "qty": 1,
                "unit_price_inr": 0,
                "amount_inr": 0,
                "date": p["date"],
                "start_time": p["start_time"],
                "end_time": p["end_time"],
                "event_kind": p["event_kind"],
                "recurrence": p["recurrence"],
                "notes": p.get("notes", ""),
            }
        ],
        "subtotal_inr": 0,
        "fees_inr": 0,
        "fee_breakdown": {},
        "total_inr": 0,
        "address": "Primary calendar (sandbox)",
        "date": p["date"],
        "start_time": p["start_time"],
        "end_time": p["end_time"],
        "shared_data": ["Event title, date and time window", "No guests are invited (sandbox calendar only)"],
    }


CALENDAR_APP = Sandbox(
    "Google Calendar (sandbox)",
    "See busy times without titles or guests and prepare sandbox events.",
    ("Invite guests", "Remove events"),
    {
        "busy_times": Action("See busy times", "read", Dates, busy_times),
        "add_event": Action("Add a calendar event", "change", Event, _save_event),
        "prepare_event": Action(
            "Prepare a calendar event or focus block (sandbox)",
            "change",
            PrepareEvent,
            lambda c, u, p: {"prepared": _prepare_event_preview(p)},
            _prepare_event_preview,
        ),
    },
)
