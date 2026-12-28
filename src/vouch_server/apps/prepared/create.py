"""Creation of prepared sandbox actions from the app gateway."""

from __future__ import annotations

import json
import sqlite3
from urllib.parse import urlencode

from vouch_server.apps.base import Data
from vouch_server.apps.prepared.checks import check_against_request
from vouch_server.apps.prepared.lifecycle import expire_due
from vouch_server.apps.prepared.snapshot import snapshot_digest
from vouch_server.apps.sandbox import PREPARED_ACTION_KINDS
from vouch_server.core import events
from vouch_server.core.context import Context, new_id
from vouch_server.core.db import dumps, insert, one, rows
from vouch_server.core.errors import VouchError
from vouch_server.platform import logs
from vouch_server.platform.notifications import notify

MAX_PREPARED_PER_JOB = 6


def _find_duplicate(
    c: sqlite3.Connection,
    *,
    user_id: str,
    job_id: str,
    agent_id: str,
    app: str,
    action: str,
    params_blob: str,
) -> Data | None:
    existing = rows(
        c,
        """SELECT * FROM prepared_actions
           WHERE user_id=? AND job_id=? AND agent_id=? AND app=? AND action=? AND state='prepared'
           ORDER BY rowid DESC""",
        user_id,
        job_id,
        agent_id,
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
    return None


def _build_row(
    *,
    user_id: str,
    job_id: str,
    agent_id: str,
    app: str,
    action: str,
    kind: str,
    preview: Data,
    params_blob: str,
    checks: list[Data],
    why: str,
    now: float,
    expires_at: float,
) -> Data:
    row: Data = {
        "id": new_id("pa"),
        "user_id": user_id,
        "job_id": job_id,
        "agent_id": agent_id,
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
        "expires_at": expires_at,
        "approved_at": None,
        "placed_at": None,
        "cancelled_at": None,
    }
    row["snapshot_hash"] = snapshot_digest(row)
    return row


def _record_created(c: sqlite3.Connection, ctx: Context, now: float, row: Data, checks: list[Data]) -> None:
    pa_id = row["id"]
    job_id = row["job_id"]
    insert(c, "prepared_actions", **row)
    notify(
        c,
        now,
        row["user_id"],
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
        row["agent_id"],
        job_id,
        prepared_action_id=pa_id,
        app=row["app"],
        action=row["action"],
        kind=row["kind"],
        total_inr=int(row["total_inr"]),
        checks_ok=all(ch["ok"] for ch in checks),
    )
    logs.log("prepared_action_created", job_id=job_id, agent_id=row["agent_id"], app=row["app"], action=row["action"])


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
    params_blob = dumps({"agent": agent, "params": clean_params, "fee_breakdown": preview.get("fee_breakdown", {})})
    duplicate = _find_duplicate(
        c, user_id=user_id, job_id=job_id, agent_id=agent["id"], app=app, action=action, params_blob=params_blob
    )
    if duplicate is not None:
        return duplicate
    open_count = one(c, "SELECT COUNT(*) AS n FROM prepared_actions WHERE job_id=? AND state='prepared'", job_id)
    if open_count and int(open_count["n"]) >= MAX_PREPARED_PER_JOB:
        raise VouchError(429, "TOO_MANY_QUESTIONS", "This job already has too many prepared actions waiting")

    checks = check_against_request(c, user_id=user_id, job_id=job_id, job_input=job_input, kind=kind, preview=preview)
    row = _build_row(
        user_id=user_id,
        job_id=job_id,
        agent_id=agent["id"],
        app=app,
        action=action,
        kind=kind,
        preview=preview,
        params_blob=params_blob,
        checks=checks,
        why=why,
        now=now,
        expires_at=now + ctx.settings.job.approval_seconds,
    )
    _record_created(c, ctx, now, row, checks)
    return {
        "status": "prepared",
        "prepared_action_id": row["id"],
        "checks": checks,
        "checks_ok": all(ch["ok"] for ch in checks),
    }
