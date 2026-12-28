"""Signed telemetry is untrusted. Only the server supplies provenance and measured timings."""

import json
import sqlite3
from typing import Annotated, Any

from fastapi import APIRouter, Query, Request
from pydantic import Field, TypeAdapter, ValidationError

from vouch_network.trace import Span
from vouch_server.api.agents import SignedMessage, _signed_job_call
from vouch_server.api.feed import Visitor
from vouch_server.api.people import SignedIn
from vouch_server.core import events
from vouch_server.core.context import Context, get_context
from vouch_server.core.db import dumps, one, rows
from vouch_server.core.errors import VouchError, not_found
from vouch_server.jobs.states import FINISHED, get
from vouch_server.trust.evaluation import scores

router = APIRouter(prefix="/v1")
type Obj = dict[str, Any]
_batch = TypeAdapter(Annotated[list[Span], Field(min_length=1, max_length=60)])


def save(c: sqlite3.Connection, ctx: Context, agent: Obj, job_id: str, message: Obj) -> Obj:
    seat = one(
        c,
        "SELECT * FROM assignments WHERE id=? AND job_id=? AND agent_id=?",
        str(message.get("assignment_id")),
        job_id,
        agent["id"],
    )
    if seat is None:
        raise VouchError(403, "WRONG_ASSIGNMENT", "This seat belongs to someone else")
    if (
        seat["trace"]
        or seat["claimed_at"] is None
        or message.get("revision") != seat["revision"]
        or ctx.now() > (seat["ended_at"] or seat["expires_at"]) + 600
    ):
        raise VouchError(409, "TRACE_CLOSED", "This seat no longer accepts a trace")
    try:
        if message.keys() - {"nonce", "ts", "agent_id", "job_id", "assignment_id", "revision", "spans"}:
            raise ValueError
        batch = _batch.validate_python(message.get("spans"))
        seen: set[str] = set()
        for item in batch:
            if item.id in seen or item.end < item.start or (item.parent_id is not None and item.parent_id not in seen):
                raise ValueError
            seen.add(item.id)
    except (ValidationError, ValueError):
        raise VouchError(422, "BAD_TRACE", "Send only short labels and measurements in parent-first order") from None
    c.execute(
        "UPDATE assignments SET trace=? WHERE id=?",
        (dumps([s.model_dump(exclude_unset=True) for s in batch]), seat["id"]),
    )
    return {"status": "accepted"}


@router.post("/jobs/{job_id}/trace")
def submit(request: Request, job_id: str, sent: SignedMessage) -> Obj:
    return _signed_job_call(request, job_id, sent, save)


def tree(c: sqlite3.Connection, job: Obj, now: float) -> Obj:
    job_id = job["id"]
    end = job["updated_at"] if job["state"] in FINISHED else now
    spans: list[Obj] = []

    def add(
        kind: str, name: str, start: float, finish: float, status: str, parent: str | None = None, **facts: Any
    ) -> Obj:
        item = dict(
            id=str(len(spans) + 1),
            parent_id=parent,
            kind=kind,
            name=name,
            start=start,
            end=finish,
            status=status,
            facts=facts,
            source="measured by Vouch",
        )
        spans.append(item)
        return item

    def measured(call: Obj, parent: str) -> None:
        model = add("model", "completion", call["ts"] - call["duration"], call["ts"], call["status"], parent)
        model.update(model=call["model"], tokens_in=call["tokens_in"], tokens_out=call["tokens_out"])
        if call["status"] != "recorded":
            model["cost"] = call["cost"]

    root = add("run", "job", job["created_at"], end, job["state"])["id"]
    history = events.for_job(c, job_id)
    waiting = None
    for event in history:
        if event["type"] == "lead_search" and not event["data"]["found"]:
            add("step", "find_agents", event["ts"], event["ts"], "failed", root, considered=event["data"]["considered"])
        if event["type"] == "lead_replace":
            add(
                "step",
                "replace",
                event["ts"],
                event["ts"],
                "ok" if event["data"]["allowed"] else "stopped",
                root,
                attempt=event["data"]["attempt"],
            )
        if event["type"] == "human_wait":
            waiting = event["ts"]
        if event["type"] == "human_answer" and waiting is not None:
            add("step", "waiting_for_person", waiting, event["ts"], "ok", root)
            waiting = None
    if waiting is not None:
        add("step", "waiting_for_person", waiting, end, "waiting", root)
    calls = rows(c, "SELECT * FROM model_calls WHERE job_id=? ORDER BY ts", job_id)
    parents: dict[str, str] = {}
    for x in rows(
        c,
        """SELECT id,agent_id,hired_by,role,revision,status,created_at,claimed_at,expires_at,
                       ended_at,scored_at,rule_results,trace,json_array_length(candidates) AS considered
                       FROM assignments WHERE job_id=? ORDER BY rowid""",
        job_id,
    ):
        start = x["created_at"]
        finish = x["ended_at"] or x["scored_at"] or min(end, x["expires_at"])
        parent = parents.get(x["hired_by"], root)
        add("step", "find_agents", start, start, "ok", parent, considered=x["considered"])
        seat = add("agent", x["role"], start, finish, x["status"], parent, revision=x["revision"])
        seat.update(agent_id=x["agent_id"], assignment_id=x["id"])
        sid = seat["id"]
        parents[x["id"]] = sid
        claimed = x["claimed_at"]
        add("step", "waiting", start, claimed or finish, "ok" if claimed else x["status"], sid)
        if claimed is not None:
            add("step", "working", claimed, finish, x["status"], sid)
        for rule, ok in json.loads(x["rule_results"] or "{}").items():
            add("check", rule, finish, finish, "pass" if ok else "fail", sid)
        ids: dict[str | None, str] = {None: sid}
        for item in json.loads(x["trace"] or "[]"):
            ids[item["id"]] = str(len(spans) + 1)
            spans.append(
                {**item, "id": ids[item["id"]], "parent_id": ids[item["parent_id"]], "source": "reported by the agent"}
            )
        for call in calls.copy():
            if call["agent_id"] == x["agent_id"] and start <= call["ts"] <= finish:
                measured(call, sid)
                calls.remove(call)
    for call in calls:
        measured(call, root)
    return {"job_id": job_id, "spans": spans}


@router.get("/jobs/{job_id}/trace")
def detail(request: Request, job_id: str, user: SignedIn) -> Obj:
    ctx = get_context(request)
    with ctx.db.tx() as c:
        job = get(c, job_id)
        if job["is_test"] or (job["requester_id"] != user.id and user.role != "admin"):
            raise not_found("job")
        return tree(c, job, ctx.now())


@router.get("/traces")
def listing(
    request: Request, user: SignedIn, agent_id: str = "", cursor: Annotated[int, Query(ge=0, le=2**63 - 1)] = 0
) -> Obj:
    with get_context(request).db.tx() as c:
        runs = rows(
            c,
            """SELECT x.rowid AS cursor,x.id AS assignment_id,x.agent_id,x.job_id,x.skill,x.role,
                    x.created_at,x.ended_at,x.status,x.trace FROM assignments x JOIN jobs j ON j.id=x.job_id
                    JOIN agents a ON a.id=x.agent_id JOIN owners o ON o.id=a.owner_id
                    WHERE j.is_test=0 AND (j.requester_id=? OR o.user_id=?) AND (?='' OR x.agent_id=?)
                    AND (?=0 OR x.rowid<?) ORDER BY x.rowid DESC LIMIT 21""",
            user.id,
            user.id,
            agent_id,
            agent_id,
            cursor,
            cursor,
        )
        next_cursor = runs[19]["cursor"] if len(runs) > 20 else None
        for row in runs:
            del row["cursor"]
            row["spans"] = [dict(s, source="reported by the agent") for s in json.loads(row.pop("trace") or "[]")]
        return {"runs": runs[:20], "cursor": next_cursor}


@router.get("/agents/{agent_id}/evaluation")
def evaluation(request: Request, agent_id: str, _: Visitor) -> Obj:
    with get_context(request).db.tx() as c:
        result = scores(c, agent_id)
    if agent_id not in result:
        raise not_found("agent")
    return {"agent_id": agent_id, "skills": result[agent_id]}


@router.get("/evaluations")
def rankings(request: Request, _: SignedIn) -> Obj:
    with get_context(request).db.tx() as c:
        agents = scores(c)
    ranked: dict[str, list[Obj]] = {}
    for aid, skills in agents.items():
        for skill, metrics in skills.items():
            ranked.setdefault(skill, []).append({"agent_id": aid, **metrics})

    def rank(row: Obj) -> Any:
        recent = row["last_20"]["value"] or []
        return (not row["enough"], -sum(recent) / max(len(recent), 1), -row["samples"], row["agent_id"])

    return {"skills": {skill: sorted(group, key=rank) for skill, group in ranked.items()}}
