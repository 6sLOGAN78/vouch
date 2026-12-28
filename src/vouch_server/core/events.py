"""The audit log: who did what, and why. Each event stores the hash of the one before it."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from typing import Any

from vouch_server.core.db import dumps, insert, one, rows
from vouch_server.platform import logs
from vouch_server.social import feed


def _digest(prev: str, ts: float, type_: str, actor: str, job_id: str | None, data: str) -> str:
    return hashlib.sha256(dumps([prev, ts, type_, actor, job_id, data]).encode()).hexdigest()


def record(c: sqlite3.Connection, now: float, type_: str, actor: str, job_id: str | None = None, **data: Any) -> None:
    if request_id := logs.request_id():
        data["request_id"] = request_id
    last = one(c, "SELECT hash FROM events ORDER BY seq DESC LIMIT 1")
    prev, body = last["hash"] if last else "", dumps(data)
    insert(
        c,
        "events",
        ts=now,
        type=type_,
        actor=actor,
        job_id=job_id,
        data=body,
        prev_hash=prev,
        hash=_digest(prev, now, type_, actor, job_id, body),
    )
    if type_ == "trust_changed":
        feed.milestones(c, now, data)


def chain_is_intact(c: sqlite3.Connection) -> bool:
    prev = ""
    for e in rows(c, "SELECT * FROM events ORDER BY seq"):
        if e["prev_hash"] != prev or e["hash"] != _digest(prev, e["ts"], e["type"], e["actor"], e["job_id"], e["data"]):
            return False
        prev = e["hash"]
    return True


def for_job(c: sqlite3.Connection, job_id: str) -> list[dict[str, Any]]:
    found = rows(c, "SELECT seq, ts, type, actor, data FROM events WHERE job_id = ? ORDER BY seq", job_id)
    return [{**e, "data": json.loads(e["data"])} for e in found]
