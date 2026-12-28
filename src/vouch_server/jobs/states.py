"""The life of a job. One table of allowed moves and one function that makes them."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from vouch_server.core import events
from vouch_server.core.db import one
from vouch_server.core.errors import VouchError, not_found
from vouch_server.platform import metrics

ALLOWED: dict[str, set[str]] = {
    "CREATED": {"MATCHING", "WORKING"},
    "MATCHING": {"WORKING"},
    "WORKING": {"CHECKING", "MATCHING"},
    "CHECKING": {"MATCHING", "WORKING", "AWAITING_HUMAN", "DONE"},
    "AWAITING_HUMAN": {"WORKING", "ACCEPTED", "REJECTED"},
}
UNFINISHED = tuple(ALLOWED)
FINISHED = ("ACCEPTED", "REJECTED", "STOPPED", "FAILED", "DONE")


def move(c: sqlite3.Connection, now: float, job: dict[str, Any], to: str, note: str = "") -> None:
    allowed = ALLOWED.get(job["state"], set()) | ({"STOPPED", "FAILED"} if job["state"] in ALLOWED else set())
    if to not in allowed:
        raise VouchError(409, "WRONG_STATE", "This job has moved on", "Refresh the page to see where it is now.")
    c.execute("UPDATE jobs SET state = ?, note = ?, updated_at = ? WHERE id = ?", (to, note, now, job["id"]))
    if to == "AWAITING_HUMAN" or job["state"] == "AWAITING_HUMAN":
        events.record(c, now, "human_wait" if to == "AWAITING_HUMAN" else "human_answer", "Vouch", job["id"])
    job.update(state=to, note=note, updated_at=now)
    if to in FINISHED:
        metrics.count("jobs_ended", state=to)


def get(c: sqlite3.Connection, job_id: str) -> dict[str, Any]:
    job = one(c, "SELECT * FROM jobs WHERE id = ?", job_id)
    if job is None:
        raise not_found("job")
    for key in ("input", "plan", "previous_plan", "problems", "rules", "challenge", "certificate"):
        job[key] = json.loads(job[key]) if job[key] else None
    return job


def say(
    c: sqlite3.Connection,
    now: float,
    job: dict[str, Any],
    type_: str,
    actor: str,
    text: str,
    tone: str = "neutral",
    **data: Any,
) -> None:
    """One line in the job's story, stored in the audit log. The text is always written by our code."""
    events.record(c, now, type_, actor, job["id"], text=text, tone=tone, **data)


def stop_flag(user_id: str = "") -> str:
    """An admin stops the whole network. Everyone else stops only their own work."""
    return f"stopped:{user_id}" if user_id else "stopped"


def network_stopped(c: sqlite3.Connection, user_id: str = "") -> bool:
    return one(c, "SELECT 1 AS x FROM flags WHERE name = ? AND value = '1'", stop_flag(user_id)) is not None


def refuse_if_stopped(c: sqlite3.Connection, user_id: str = "") -> None:
    if network_stopped(c):
        raise VouchError(
            503, "NETWORK_STOPPED", "The network is stopped", "An admin has to resume it before new work can start."
        )
    if user_id and network_stopped(c, user_id):
        raise VouchError(
            409, "YOU_STOPPED", "You stopped all your work", "Press Resume before you start something new."
        )
