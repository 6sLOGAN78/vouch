"""Core authenticates the signed assignment. Only this gateway can exercise app access."""

import hashlib
import json
from dataclasses import dataclass
from sqlite3 import Connection
from urllib.parse import urlencode

from vouch_server.apps import connections, prepared, vault
from vouch_server.apps.base import Data
from vouch_server.apps.sandbox import APPS
from vouch_server.core import events
from vouch_server.core.context import Context, new_id
from vouch_server.core.db import dumps, insert, one, rows
from vouch_server.core.errors import VouchError, not_found
from vouch_server.jobs.states import refuse_if_stopped
from vouch_server.platform import logs, metrics
from vouch_server.platform.notifications import notify

MAX_OPEN_QUESTIONS = 3  # for one action, one agent and one job


@dataclass(frozen=True)
class AgentCall:
    job_id: str
    agent_id: str
    agent_name: str
    owner_name: str
    hosting: str
    requester_id: str
    level: int
    permissions: tuple[str, ...]
    is_test: bool


def _refused() -> VouchError:
    metrics.count("app_requests_refused")
    logs.log("app_request_refused", "warning")
    return VouchError(403, "APP_REFUSED", "This agent cannot use that action for this job")


def _check(c: Connection, row: Data) -> Data:
    user, job, agent, app, action = (row[k] for k in ("user_id", "job_id", "agent_id", "app", "action"))
    if app not in APPS or action not in APPS[app].actions or APPS[app].actions[action].kind != row["kind"]:
        raise _refused()
    info = one(c, "SELECT state,revision FROM jobs WHERE id=? AND requester_id=? AND is_test=0", job, user)
    if not info or info["state"] not in ("WORKING", "CHECKING", "AWAITING_HUMAN", "ACCEPTED"):
        raise _refused()
    # The person can explicitly request the Maker's calendar proposal after acceptance (SPEC 3).
    if info["state"] == "ACCEPTED" and (app, action) != ("calendar", "add_event"):
        raise _refused()
    seat = one(
        c,
        """SELECT role,status,revision,skill FROM assignments WHERE job_id=? AND agent_id=?
                  ORDER BY revision DESC,rowid DESC LIMIT 1""",
        job,
        agent,
    )
    if seat:
        if seat["role"] != "maker" or seat["status"] in ("stopped", "timed_out", "replaced"):
            raise _refused()
        if seat["revision"] != info["revision"]:
            raise _refused()
        if not one(c, "SELECT 1 FROM skills WHERE agent_id=? AND skill=? AND level=1", agent, seat["skill"]):
            raise _refused()
    if one(c, "SELECT id FROM agents WHERE id=? AND status!='active'", agent):
        raise _refused()
    conn = connections.active(c, user, app)
    if not conn or action not in json.loads(conn["scopes"]):
        raise _refused()
    return conn


def _digest(row: Data) -> str:
    fields = (
        "id",
        "user_id",
        "job_id",
        "agent_id",
        "app",
        "action",
        "kind",
        "parameters",
        "created_at",
        "expires_at",
    )
    return hashlib.sha256(dumps([row[key] for key in fields]).encode()).hexdigest()


def _details(row: Data) -> Data:
    if row["parameters_hash"] != _digest(row):
        raise VouchError(409, "APPROVAL_CHANGED", "The action changed", "Ask for a new proposal.")
    data: Data = json.loads(row["parameters"])
    return data


def _view(row: Data) -> Data:
    details = _details(row)
    app = APPS[row["app"]]
    agent = details["agent"]
    destination = (
        "This developer's server will receive this data."
        if agent["hosting"] == "self"
        else "The agent runs on Vouch. Its model provider may receive this data."
    )
    if row["kind"] == "change":
        destination = "Vouch saves this change in the sandbox only."
    title = app.actions[row["action"]].label
    if row["kind"] == "read":
        title += ": any search until this job ends"
    result = {k: row[k] for k in ("id", "job_id", "app", "action", "kind", "status", "created_at", "expires_at")}
    return {
        **result,
        "app_name": app.name,
        "sandbox": True,
        "agent": agent,
        "data_goes_to": destination,
        "title": title,
        "why": details["why"],
        "parameters": [
            {"label": k.replace("_", " ").capitalize(), "value": str(v)} for k, v in details["preview"].items()
        ],
    }


def _expire(c: Connection, now: float, user_id: str) -> None:
    c.execute(
        """UPDATE approvals SET status='expired' WHERE user_id=? AND expires_at<=?
                 AND status IN ('pending','allowed')""",
        (user_id, now),
    )


def approvals(ctx: Context, user_id: str, job_id: str | None = None) -> list[Data]:
    with ctx.db.tx() as c:
        if job_id is not None and not one(c, "SELECT id FROM jobs WHERE id=? AND requester_id=?", job_id, user_id):
            raise not_found("job")
        _expire(c, ctx.now(), user_id)
        return [
            _view(r)
            for r in rows(
                c,
                """SELECT * FROM approvals WHERE user_id=?
                    AND (? IS NULL OR job_id=?) ORDER BY created_at DESC,rowid DESC""",
                user_id,
                job_id,
                job_id,
            )
        ]


def revoke_job(c: Connection, job_id: str, now: float | None = None) -> None:
    c.execute(
        """UPDATE approvals SET status='revoked' WHERE job_id=?
                 AND (status IN ('pending','allowed') OR (kind='read' AND status='used'))""",
        (job_id,),
    )
    if now is not None:
        prepared.cancel_for_job(c, now, job_id, "Job permissions revoked")
    logs.log("job_permissions_revoked", job_id=job_id)


def _run(ctx: Context, c: Connection, now: float, row: Data, conn: Data, params: Data) -> Data:
    details = _details(row)
    app, action = row["app"], row["action"]
    token = vault.unlock(ctx.settings, conn["encrypted_token"])
    result = APPS[app].run(c, row["user_id"], token, action, params)
    if row["status"] != "used":
        # Persist sandbox changes, never cache private read responses.
        c.execute(
            "UPDATE approvals SET status='used',used_at=?,result=? WHERE id=?",
            (now, dumps(result) if row["kind"] == "change" else None, row["id"]),
        )
        row["status"] = "used"
    events.record(
        c,
        now,
        "APP_USED",
        row["agent_id"],
        row["job_id"],
        app=app,
        action=action,
        user_id=row["user_id"],
        agent=details["agent"]["name"],
        approval_id=row["id"],
    )
    logs.log("app_used", app=app, action=action, job_id=row["job_id"], agent_id=row["agent_id"])
    return result


def decide(ctx: Context, user_id: str, approval_id: str, allow: bool) -> Data:
    with ctx.db.tx() as c:
        now = float(ctx.now())
        row = one(c, "SELECT * FROM approvals WHERE id=? AND user_id=?", approval_id, user_id)
        if not row:
            raise not_found("approval")
        if allow:
            refuse_if_stopped(c, user_id)
        if row["status"] == "expired" or (row["status"] == "pending" and row["expires_at"] <= now):
            raise VouchError(409, "APPROVAL_EXPIRED", "This approval has expired", "Ask for a new proposal.")
        if row["status"] != "pending":
            raise VouchError(409, "APPROVAL_CLOSED", "This approval is no longer open")
        details = _details(row)
        if allow:
            conn = _check(c, row)
            if row["kind"] == "change":
                action = APPS[row["app"]].actions[row["action"]]
                params = action.validate(details["params"])
                if action.preview(params) != details["preview"]:
                    raise VouchError(409, "APPROVAL_CHANGED", "The listing changed", "Ask for a new proposal.")
                _run(ctx, c, now, row, conn, params)
        if row["status"] != "used":
            row["status"] = "allowed" if allow else "denied"
            c.execute("UPDATE approvals SET status=? WHERE id=?", (row["status"], approval_id))
        event = "APPROVAL_ALLOWED" if allow else "APPROVAL_DENIED"
        events.record(c, now, event, user_id, row["job_id"], approval_id=approval_id)
        logs.log(event, job_id=row["job_id"], approval_id=approval_id)
        return _view(row)


def _request(ctx: Context, call: AgentCall, app: str, action: str, params: Data, kind: str, why: str) -> Data:
    permission = "apps.read" if kind == "read" else "apps.propose"
    if call.is_test or call.level != 1 or permission not in call.permissions or call.hosting not in ("self", "vouch"):
        raise _refused()
    if not isinstance(why, str) or not 1 <= len(why.strip()) <= 300:
        raise VouchError(422, "INVALID_REASON", "Explain why the action is needed in 300 characters or fewer")
    with ctx.db.tx() as c:
        refuse_if_stopped(c, call.requester_id)
        now = float(ctx.now())
        row: Data = {
            "id": new_id("ap"),
            "user_id": call.requester_id,
            "agent_id": call.agent_id,
            "job_id": call.job_id,
            "app": app,
            "action": action,
            "kind": kind,
            "created_at": now,
            "expires_at": now + ctx.settings.job.approval_seconds,
            "status": "pending",
        }
        conn = _check(c, row)
        clean = APPS[app].actions[action].validate(params)
        agent = {
            "id": call.agent_id,
            "name": call.agent_name,
            "owner": call.owner_name,
            "hosting": call.hosting,
        }
        preview = APPS[app].actions[action].preview(clean)
        if kind == "change" and prepared.is_prepared_action(app, action):
            return prepared.create_from_gateway(
                c,
                ctx,
                user_id=call.requester_id,
                job_id=call.job_id,
                agent=agent,
                app=app,
                action=action,
                clean_params=clean,
                preview=preview,
                why=why,
            )
        row["parameters"] = dumps({"agent": agent, "params": clean, "preview": preview, "why": why.strip()})
        row["parameters_hash"] = _digest(row)
        _expire(c, now, call.requester_id)
        prior = rows(
            c,
            """SELECT * FROM approvals WHERE user_id=? AND job_id=? AND agent_id=?
                        AND app=? AND action=? AND kind=? AND status IN ('pending','allowed','used','denied')
                        ORDER BY rowid DESC""",
            call.requester_id,
            call.job_id,
            call.agent_id,
            app,
            action,
            kind,
        )
        for old in prior:
            details = _details(old)
            if kind == "change":
                if old["status"] == "pending" and old["parameters"] == row["parameters"]:
                    return {"status": "waiting", "approval_id": old["id"]}
                continue
            # First use must match exactly. It establishes a job-scoped read grant.
            if old["status"] == "denied" or details["agent"] != agent:
                return {"status": "denied"}
            if old["status"] == "used":
                return {"status": "ok", "data": _run(ctx, c, now, old, conn, clean)}
            if details["params"] != clean:
                return {"status": "denied"}
            if old["status"] == "allowed":
                return {"status": "ok", "data": _run(ctx, c, now, old, conn, clean)}
            return {"status": "waiting", "approval_id": old["id"]}
        if sum(old["status"] == "pending" for old in prior) >= MAX_OPEN_QUESTIONS:
            raise VouchError(429, "TOO_MANY_QUESTIONS", "This agent already has questions waiting for an answer")
        insert(c, "approvals", **row)
        notify(
            c,
            now,
            call.requester_id,
            "approval",
            "An agent needs your approval.",
            "/job?" + urlencode({"id": call.job_id}),
            row["id"],
            True,
            ctx=ctx,
            job_id=call.job_id,
        )
        events.record(
            c,
            now,
            "APPROVAL_REQUESTED",
            call.agent_id,
            call.job_id,
            app=app,
            action=action,
            approval_id=row["id"],
        )
        logs.log("approval_requested", job_id=call.job_id, agent_id=call.agent_id, app=app, action=action)
        return {"status": "waiting", "approval_id": row["id"]}


def read(ctx: Context, call: AgentCall, app: str, action: str, params: Data) -> Data:
    reasons = {
        "calendar": "Keep everything it plans clear of your busy times.",
        "gmail": "Check arrival times and accommodation details against your travel emails.",
        "swiggy": "Find dishes that fit your budget and your guests' needs.",
        "zomato": "Compare restaurants, opening times and access.",
        "makemytrip": "Find a stay with enough beds and the access you need.",
    }
    return _request(ctx, call, app, action, params, "read", reasons.get(app, "Get the details this job needs."))


def propose(ctx: Context, call: AgentCall, app: str, action: str, params: Data, why: str) -> Data:
    return _request(ctx, call, app, action, params, "change", why)
