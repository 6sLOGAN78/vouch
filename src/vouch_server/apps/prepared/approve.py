"""Human-only approval, verification, and sandbox placement of prepared actions."""

from __future__ import annotations

import json
import secrets
import sqlite3

from vouch_server.apps import connections
from vouch_server.apps.base import Data
from vouch_server.apps.prepared.checks import check_against_request
from vouch_server.apps.prepared.snapshot import items_hash, snapshot_digest, to_view
from vouch_server.apps.sandbox import APPS
from vouch_server.core import events
from vouch_server.core.context import Context, new_id
from vouch_server.core.db import dumps, one
from vouch_server.core.errors import VouchError, not_found
from vouch_server.jobs.states import refuse_if_stopped
from vouch_server.platform import logs


def _load_approvable(c: sqlite3.Connection, now: float, user_id: str, prepared_id: str) -> tuple[Data, Data]:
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
    if row["snapshot_hash"] != snapshot_digest(row):
        raise VouchError(
            409, "PREPARED_ACTION_CHANGED", "The prepared action changed", "Ask the agent to prepare it again."
        )
    job = one(c, "SELECT state, input FROM jobs WHERE id=? AND requester_id=? AND is_test=0", row["job_id"], user_id)
    if job is None or job["state"] in ("STOPPED", "REJECTED", "FAILED"):
        raise VouchError(409, "JOB_CLOSED", "This job is no longer open for placement")
    conn = connections.active(c, user_id, row["app"])
    if not conn or row["action"] not in json.loads(conn["scopes"]):
        raise VouchError(403, "APP_REFUSED", "Reconnect this sandbox app with permission to place it")
    return row, job


def _verify_against_catalogue(
    row: Data,
    details: Data,
    *,
    expected_total_inr: int | None,
    expected_address: str | None,
    expected_items_hash: str | None,
) -> tuple[Data, list[Data]]:
    # Re-compute right now from the sandbox catalogue and confirm exact match: items, total, fees, address.
    action_def = APPS[row["app"]].actions[row["action"]]
    recomputed = action_def.preview(action_def.validate(details["params"]))
    stored_items: list[Data] = json.loads(row["items"])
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
    if expected_items_hash is not None and expected_items_hash != items_hash(stored_items):
        raise VouchError(409, "PREPARED_ACTION_CHANGED", "The items do not match what you confirmed")
    return recomputed, stored_items


def _build_receipt(now: float, row: Data, stored_items: list[Data]) -> Data:
    return {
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


def _place_in_sandbox(
    c: sqlite3.Connection,
    now: float,
    user_id: str,
    row: Data,
    details: Data,
    stored_items: list[Data],
) -> Data:
    prepared_id = row["id"]
    # Atomic state transition: prepared -> approved -> placed (sandbox), every step logged.
    updated = c.execute(
        "UPDATE prepared_actions SET state='approved', approved_at=? WHERE id=? AND state='prepared'",
        (now, prepared_id),
    )
    if updated.rowcount != 1:
        raise VouchError(409, "PREPARED_ACTION_CLOSED", "This prepared action is no longer open")
    events.record(c, now, "PREPARED_ACTION_APPROVED", user_id, row["job_id"], prepared_action_id=prepared_id)

    receipt = _build_receipt(now, row, stored_items)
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
    return to_view(final)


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
        row, job = _load_approvable(c, now, user_id, prepared_id)
        details: Data = json.loads(row["parameters"])
        recomputed, stored_items = _verify_against_catalogue(
            row,
            details,
            expected_total_inr=expected_total_inr,
            expected_address=expected_address,
            expected_items_hash=expected_items_hash,
        )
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
        return _place_in_sandbox(c, now, user_id, row, details, stored_items)
