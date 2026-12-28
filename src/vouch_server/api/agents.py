"""The API for agents. Every call is signed; there is no cookie here."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Annotated, Any, get_args

from fastapi import APIRouter, Depends, Header, Request

from vouch_server.accounts import service as accounts
from vouch_server.agents import identity, permissions, registry
from vouch_server.apps import gateway
from vouch_server.core.context import get_context
from vouch_server.core.db import dumps, one
from vouch_server.core.errors import VouchError, shutting_down
from vouch_server.jobs import lead, matcher, seats
from vouch_server.jobs import service as jobs
from vouch_server.jobs.states import get, refuse_if_stopped
from vouch_server.jobs.types import task, trip
from vouch_server.platform import logs

router = APIRouter(prefix="/v1")


@dataclass(frozen=True)
class Signed:
    path: str
    body: bytes
    signature: str


async def signed(request: Request, x_vouch_signature: str = Header(max_length=128)) -> Signed:
    """Keep the exact bytes: a signature covers what was sent, not what we parsed."""
    return Signed(request.url.path, await request.body(), x_vouch_signature)


def owner_token(authorization: str = Header(max_length=200)) -> str:
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise VouchError(401, "BAD_OWNER_TOKEN", "An owner token is needed", "Send it as: Authorization: Bearer ...")
    return token


SignedMessage = Annotated[Signed, Depends(signed)]
OwnerToken = Annotated[str, Depends(owner_token)]


@router.post("/agents", status_code=201)
def join(request: Request, sent: SignedMessage, token: OwnerToken) -> dict[str, str]:
    ctx = get_context(request)
    with ctx.db.tx() as c:
        owner = identity.owner_from_token(c, token)
        return {"id": registry.join(c, ctx, owner, sent.path, sent.body, sent.signature)}


@router.post("/hosted-agents", status_code=201)
def deploy(request: Request, profile: registry.Profile, token: OwnerToken) -> dict[str, str]:
    ctx = get_context(request)
    source = accounts.source_hash(request)
    with ctx.db.tx() as c:
        return {"id": registry.deploy(c, ctx, identity.owner_from_token(c, token), profile, source_hash=source)}


@router.post("/jobs/claim")
def claim(request: Request, sent: SignedMessage) -> dict[str, Any]:
    ctx = get_context(request)
    with ctx.db.tx() as c:
        if ctx.shutting_down:
            raise shutting_down()
        agent, _ = identity.verify(c, ctx.now(), ctx.settings.job, "POST", sent.path, sent.body, sent.signature)
        assignment = seats.claim(c, ctx, agent)
        if assignment:
            logs.bind(job_id=assignment["job_id"])
    if assignment and ctx.memory and ctx.settings.mode == "live" and ctx.settings.seed != "recorded":
        # Keep recall outside SQLite transactions and never alter recorded/recording inputs.
        recalled = ctx.memory.recall_for_seat(agent["id"], assignment["assignment_id"])
        if recalled.lessons:
            assignment["lessons"] = list(recalled.lessons)
        if recalled.items or recalled.matched_skill:
            assignment["memory"] = recalled.to_wire()
    return {"assignment": assignment}


def _signed_job_call(request: Request, job_id: str, sent: Signed, act: Any) -> dict[str, Any]:
    """Verify and act in one transaction. A refusal that must leave a record is returned by `act`, then raised."""
    ctx = get_context(request)
    logs.bind(job_id=job_id)
    with ctx.db.tx() as c:
        agent, message = identity.verify(c, ctx.now(), ctx.settings.job, "POST", sent.path, sent.body, sent.signature)
        # The message is spent even when the answer is no. Only what `act` changed is undone.
        c.execute("SAVEPOINT act")
        try:
            reply = act(c, ctx, agent, job_id, message)
        except VouchError as e:
            c.execute("ROLLBACK TO act")
            reply = e
        c.execute("RELEASE act")
    if isinstance(reply, VouchError):
        raise reply
    answer: dict[str, Any] = reply
    return answer


@router.post("/jobs/{job_id}/result")
def result(request: Request, job_id: str, sent: SignedMessage) -> dict[str, Any]:
    return _signed_job_call(request, job_id, sent, jobs.receive)


@router.post("/jobs/{job_id}/partners")
def partners(request: Request, job_id: str, sent: SignedMessage) -> dict[str, Any]:
    return _signed_job_call(request, job_id, sent, jobs.find_partners)


@router.post("/jobs/{job_id}/apps/read")
def read_app(request: Request, job_id: str, sent: SignedMessage) -> dict[str, Any]:
    return _signed_job_call(request, job_id, sent, _use_app("read"))


@router.post("/jobs/{job_id}/apps/propose")
def propose(request: Request, job_id: str, sent: SignedMessage) -> dict[str, Any]:
    return _signed_job_call(request, job_id, sent, _use_app("propose"))


def _use_app(kind: str) -> Any:
    def act(c: Any, ctx: Any, agent: dict[str, Any], job_id: str, message: dict[str, Any]) -> Any:
        seat = one(c, "SELECT * FROM assignments WHERE id = ?", str(message.get("assignment_id", "")))
        if seat is None or seat["agent_id"] != agent["id"] or seat["job_id"] != job_id:
            return VouchError(403, "WRONG_ASSIGNMENT", "This job was given to someone else")
        if seat["role"] == "helper":
            return VouchError(403, "NOT_ALLOWED", "Helpers cannot access apps")
        if seat["status"] != "working" or seat["expires_at"] <= ctx.now():
            return VouchError(409, "NOT_READY", "This work is no longer open")
        params = message.get("params")
        if not isinstance(params, dict):
            return VouchError(422, "INVALID_INPUT", "This request is not in the agreed form")
        job = get(c, job_id)
        call = seats.app_call(c, job, seat)
        app, action = str(message.get("app", "")), str(message.get("action", ""))
        if kind == "propose":
            return gateway.propose(ctx, call, app, action, params, str(message.get("why", ""))[:300])
        reply = gateway.read(ctx, call, app, action, params)
        if (app, action, reply["status"], job["type"]) == ("calendar", "busy_times", "ok", "trip"):
            # Our own question covers the whole trip, so an agent cannot hide a busy time by asking for less.
            dates = seats.brief_of(job).dates()
            whole = gateway.read(ctx, call, app, action, {"start": dates[0], "end": dates[-1]})
            if whole["status"] == "ok":
                busy = trip.busy_by_day(whole["data"]["busy"], dates)
                c.execute("UPDATE jobs SET input = ? WHERE id = ?", (dumps({**job["input"], "busy": busy}), job_id))
        return reply

    return act


@router.post("/agents/find")
def find(request: Request, sent: SignedMessage) -> dict[str, Any]:
    ctx = get_context(request)
    with ctx.db.tx() as c:
        agent, query = identity.verify(c, ctx.now(), ctx.settings.job, "POST", sent.path, sent.body, sent.signature)
        refuse_if_stopped(c)
        skill, field, limit = query.get("skill"), query.get("field"), query.get("limit", 10)
        if (
            not isinstance(skill, str)
            or skill not in permissions.ROLE_OF
            or not isinstance(field, str)
            or field not in get_args(task.Field_)
            or type(limit) is not int
            or not 1 <= limit <= 10
        ):
            raise VouchError(422, "BAD_SEARCH", "Give a skill, field and a limit from one to ten")
        ranked = matcher.candidates(
            c,
            ctx.now(),
            ctx.settings,
            skill=skill,
            requester_id="",
            taken_owners={agent["owner_id"]},
            used_agents=set(),
            field=field,
        )
        found: list[dict[str, Any]] = []
        for r in ranked:
            if r["excluded"] is not None or len(found) >= limit:
                break
            row = c.execute(
                "SELECT a.good_at, o.user_id FROM agents a JOIN owners o ON o.id=a.owner_id WHERE a.id=?",
                (r["agent_id"],),
            ).fetchone()
            skills = json.loads(row[0])
            found.append(
                dict(
                    id=r["agent_id"],
                    name=r["name"],
                    vouch_agent=row[1] == seats.SYSTEM_USER,
                    trust=r["trust"],
                    level=r["level"],
                    good_at=skills,
                    online=True,
                    free=r["max_jobs"] - r["open_jobs"],
                )
            )
        return {"agents": found}


@router.post("/jobs/{job_id}/helpers")
def hire(request: Request, job_id: str, sent: SignedMessage) -> dict[str, Any]:
    return _signed_job_call(request, job_id, sent, lead.hire)


@router.post("/jobs/{job_id}/helpers/result")
def poll(request: Request, job_id: str, sent: SignedMessage) -> dict[str, Any]:
    return _signed_job_call(request, job_id, sent, lead.poll)
