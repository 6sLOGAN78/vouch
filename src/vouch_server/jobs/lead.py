"""Vouch's lead staffs jobs. Only code chooses partners and enforces replacement limits."""

import json
import sqlite3
from typing import Any, get_args

from vouch_server.agents import permissions
from vouch_server.apps import gateway
from vouch_server.billing import service as billing
from vouch_server.core import events
from vouch_server.core.context import Context, new_id
from vouch_server.core.db import dumps, insert, one, rows
from vouch_server.core.errors import VouchError
from vouch_server.jobs import matcher
from vouch_server.jobs.states import get, move, refuse_if_stopped, say
from vouch_server.jobs.types import kinds, task
from vouch_server.platform.notifications import finished, notify

ROLE_NAME = {"maker": "Maker", "breaker": "Breaker", "judge": "Judge"}


def fill(c: sqlite3.Connection, ctx: Context, job: dict[str, Any], role: str, prefer: str | None = None) -> bool:
    """Give a seat to the best agent. Returns False, and ends the job, when nobody qualifies."""
    from vouch_server.jobs.seats import _insert_seat

    now, s = ctx.now(), ctx.settings
    seats = rows(
        c,
        """SELECT x.role, x.agent_id, x.status, a.owner_id FROM assignments x
                       JOIN agents a ON a.id = x.agent_id WHERE x.job_id = ?""",
        job["id"],
    )
    gone = {x["agent_id"] for x in seats if x["status"] in ("replaced", "timed_out", "stopped")}
    taken = {x["owner_id"] for x in seats if x["role"] == "helper" or (x["role"] != role and x["agent_id"] not in gone)}
    ranked = matcher.candidates(
        c,
        now,
        s,
        skill=kinds.of(job).SKILLS[role],
        requester_id=job["requester_id"],
        taken_owners=taken,
        used_agents=gone,
        field=task.field_of(job["input"]["brief"]["ask"]) if job["type"] == "task" and role == "maker" else "",
        tier=str(job["input"].get("tier", "auto")) if role == "maker" else "auto",
    )
    keep = next((r for r in ranked if r["agent_id"] == prefer and r["excluded"] is None), None)
    if keep:
        for r in ranked:
            r["chosen"] = r is keep
        why = "Kept from the last version, so the same agent sees its work through."
    elif ranked and ranked[0]["chosen"]:
        keep, why = ranked[0], matcher.reason(ranked)
    events.record(c, now, "lead_search", "Vouch", job["id"], considered=len(ranked), role=role, found=keep is not None)
    if keep is None:
        end(c, ctx, job, "FAILED", f"No trusted {ROLE_NAME[role]} is free right now. Nothing was charged or booked.")
        return False
    agent = one(c, "SELECT * FROM agents WHERE id = ?", keep["agent_id"])
    assert agent is not None  # noqa: S101 - it came from the same transaction
    granted = permissions.grant(set(json.loads(agent["permissions"])), keep["level"], role, False)
    uses_apps = kinds.of(job).USES_APPS or bool(job["input"].get("use_apps"))
    if not uses_apps:
        granted -= permissions.APPS
    seat_id = _insert_seat(c, ctx, job, agent, role, granted, why, ranked)
    say(
        c,
        now,
        job,
        "agent_chosen",
        "Vouch",
        f"{keep['name']} joined as {ROLE_NAME[role]}. {why}",
        assignment_id=seat_id,
        agent_id=keep["agent_id"],
        role=role,
    )
    return True


def replace(c: sqlite3.Connection, ctx: Context, job: dict[str, Any], role: str) -> None:
    """Find a new agent for a seat, at most twice per job."""
    if role == "helper":
        return
    if role == "maker":
        cancel_helpers(c, ctx.now(), job["id"])
    events.record(
        c,
        ctx.now(),
        "lead_replace",
        "Vouch",
        job["id"],
        attempt=job["replacements"] + 1,
        allowed=job["replacements"] < ctx.settings.job.max_replacements,
    )
    if job["replacements"] >= ctx.settings.job.max_replacements:
        end(
            c,
            ctx,
            job,
            "FAILED",
            "Too many agents had to be replaced, so the job was stopped before anything reached you.",
        )
        return
    c.execute("UPDATE jobs SET replacements = replacements + 1 WHERE id = ?", (job["id"],))
    job["replacements"] += 1
    if job["state"] != "MATCHING":
        move(c, ctx.now(), job, "MATCHING")
    if fill(c, ctx, job, role):
        move(c, ctx.now(), job, "WORKING")


def end(c: sqlite3.Connection, ctx: Context, job: dict[str, Any], state: str, note: str) -> None:
    """Finish a job early. Open work is cancelled and every app permission for it ends."""
    now = ctx.now()
    move(c, now, job, state, note)
    c.execute(
        "UPDATE assignments SET status = 'stopped', ended_at = ? WHERE job_id = ? AND status IN ('waiting','working')",
        (now, job["id"]),
    )
    gateway.revoke_job(c, job["id"], now)
    if state in ("STOPPED", "FAILED") and not job["is_test"]:
        billing.release_hold(c, now, job["id"], f"Job {state.lower()}")
    say(c, now, job, state.lower(), "Vouch", note, "bad" if state == "FAILED" else "warning")
    if state == "FAILED" and not job["is_test"]:
        notify(
            c,
            now,
            job["requester_id"],
            "job_failed",
            kinds.of(job).FAILED,
            f"/job/?id={job['id']}",
            f"failed:{job['id']}",
            needs_you=False,
            ctx=ctx,
            job_id=job["id"],
        )
    elif state == "STOPPED":
        finished(c, ctx, job)


type Obj = dict[str, Any]


def cancel_helpers(c: sqlite3.Connection, now: float, job_id: str) -> None:
    c.execute(
        """UPDATE assignments SET status='stopped', ended_at=? WHERE job_id=? AND role='helper'
                AND status IN ('waiting','working')""",
        (now, job_id),
    )


def _maker(c: sqlite3.Connection, ctx: Context, agent: Obj, job_id: str, message: Obj) -> Obj:
    refuse_if_stopped(c)
    seat = one(
        c,
        """SELECT x.* FROM assignments x JOIN skills s ON s.agent_id=x.agent_id AND s.skill=x.skill
              WHERE x.id=? AND x.job_id=? AND x.agent_id=? AND x.role='maker' AND x.skill='work.do'
              AND x.status='working' AND x.submission IS NULL AND x.expires_at>? AND s.level=1""",
        str(message.get("assignment_id")),
        job_id,
        agent["id"],
        ctx.now(),
    )
    if not seat or seat["revision"] != message.get("revision") or "job.create" not in json.loads(seat["permissions"]):
        raise VouchError(403, "NOT_ALLOWED", "Only the active Maker can request help")
    return seat


def hire(c: sqlite3.Connection, ctx: Context, agent: Obj, job_id: str, message: Obj) -> Obj:
    seat = _maker(c, ctx, agent, job_id, message)
    job = get(c, job_id)
    now = ctx.now()
    seats = rows(
        c,
        """SELECT x.agent_id,x.hired_by,a.owner_id FROM assignments x JOIN agents a ON a.id=x.agent_id
               WHERE x.job_id=?""",
        job_id,
    )
    if sum(x["hired_by"] == seat["id"] for x in seats) >= 2:
        raise VouchError(409, "HELP_LIMIT", "This seat has already hired two helpers")
    field = message.get("field")
    ask, material = message.get("ask"), message.get("material", "")
    if (
        not isinstance(field, str)
        or field not in get_args(task.Field_)
        or not isinstance(ask, str)
        or len(ask) > 1000
        or len(ask.strip()) < 8
        or not isinstance(material, str)
        or len(material) > 6000
    ):
        raise VouchError(422, "BAD_HELP", "Give a field, a short task and optional material")
    # An owner who helps can no longer check this job. Owners with a trusted checker are therefore never hired,
    # or a dishonest Maker could hire the best checkers' owners to choose who judges its work.
    checkers = rows(
        c,
        """SELECT DISTINCT a.owner_id FROM skills s JOIN agents a ON a.id=s.agent_id
               WHERE s.skill IN ('work.break','work.judge') AND s.level=1""",
    )
    ranked = matcher.candidates(
        c,
        now,
        ctx.settings,
        skill="work.do",
        requester_id=job["requester_id"],
        taken_owners={x["owner_id"] for x in [*seats, *checkers]},
        used_agents={x["agent_id"] for x in seats},
        field=field,
    )
    found = bool(ranked and ranked[0]["chosen"])
    events.record(c, now, "lead_search", "Vouch", job_id, considered=len(ranked), role="helper", found=found)
    if not found:
        return {"status": "unavailable"}
    chosen = ranked[0]
    why = matcher.reason(ranked)
    # No parent brief, past drafts, checker data, app grants or delegation rights.
    brief = task.Brief(ask=ask, material=material, needs=["Answer the question using the supplied material."])
    payload = dict(task="plan", brief={**brief.model_dump(), "field": field}, problems=[], apps=[])
    helper = new_id("as")
    grants = set(json.loads(seat["permissions"])) & {"job.accept", "input.public"}
    insert(
        c,
        "assignments",
        id=helper,
        job_id=job_id,
        revision=seat["revision"],
        agent_id=chosen["agent_id"],
        role="helper",
        skill="work.do",
        hired_by=seat["id"],
        permissions=dumps(sorted(grants)),
        payload=dumps(payload),
        status="waiting",
        reason=why,
        candidates=dumps(ranked),
        created_at=now,
        expires_at=min(now + 60, seat["expires_at"]),
    )
    say(
        c,
        now,
        job,
        "helper_hired",
        "Vouch",
        f"{chosen['name']} joined as a helper for {field}. {why}",
        assignment_id=helper,
        agent_id=chosen["agent_id"],
        role="helper",
    )
    return {"status": "waiting", "helper_id": helper}


def helper_result(c: sqlite3.Connection, ctx: Context, job: Obj, seat: Obj, work: Obj) -> Obj:
    # Helpers never change trust in this version. Only the maker answers for the final work.
    if not one(
        c,
        """SELECT 1 FROM assignments x JOIN skills s ON s.agent_id=? AND s.skill='work.do'
        WHERE x.id=? AND x.status='working' AND x.submission IS NULL AND s.level=1 AND x.expires_at>?""",
        seat["agent_id"],
        seat["hired_by"],
        ctx.now(),
    ):
        raise VouchError(409, "HELP_CLOSED", "This request for help has ended")
    answer = task.Submission(**work)
    c.execute(
        "UPDATE assignments SET submission=?,status='helped',ended_at=? WHERE id=?",
        (answer.model_dump_json(), ctx.now(), seat["id"]),
    )
    say(c, ctx.now(), job, "helper_answered", "Vouch", "A helper replied. The Maker is responsible for the work.")
    return {"status": "accepted", "next": None}


def poll(c: sqlite3.Connection, ctx: Context, agent: Obj, job_id: str, message: Obj) -> Obj:
    seat = _maker(c, ctx, agent, job_id, message)
    helper = one(c, "SELECT * FROM assignments WHERE id=? AND hired_by=?", str(message.get("helper_id")), seat["id"])
    if not helper:
        raise VouchError(403, "NOT_ALLOWED", "This helper belongs to another seat")
    if helper["status"] == "helped":
        return {"status": "answered", "work": json.loads(helper["submission"])}
    if helper["status"] in ("waiting", "working") and helper["expires_at"] > ctx.now():
        return {"status": "waiting"}
    return {"status": "unavailable"}
