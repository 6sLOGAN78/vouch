"""The API for signed-in people: jobs, agents, developer names and Stop."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Header, Request
from pydantic import BaseModel, ConfigDict, Field

from vouch_server import billing, events, feed, identity, jobs, packs, registry, routes_feed, seats
from vouch_server.apps import gateway
from vouch_server.context import Context, get_context
from vouch_server.db import dumps, one, rows
from vouch_server.errors import VouchError, not_found
from vouch_server.jobtypes import task, trip
from vouch_server.jobtypes.examples import EXAMPLES, VOUCH_EXAMPLES, is_example, is_vouch_example
from vouch_server.platform.accounts import User, address_of, check_origin, current_user, rate_limit, source_hash
from vouch_server.settings import GUEST_OPEN_JOBS
from vouch_server.states import get, network_stopped
from vouch_server.views import AGENTS, agent_view, history, job_view, own_job, summary

router = APIRouter(prefix="/v1")
router.include_router(routes_feed.router)
router.include_router(packs.router)
CHANGES = [Depends(check_origin)]
SignedIn = Annotated[User, Depends(current_user)]
VERSION = "0.1.0"


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class NewJob(Body):
    brief: trip.Brief
    challenge: Literal["steps"] | None = None
    tier: Literal["network", "vouch"] | None = None


class NewWork(Body):
    brief: task.Brief
    tier: Literal["network", "vouch"] | None = None
    use_apps: bool | None = None


class Dismissal(Body):
    problem_id: str = Field(max_length=40)
    reason: str = Field(min_length=3, max_length=200)


class Sabotage(Body):
    edit: Literal["steps", "price", "closed", "custom"]
    text: str = Field(default="", max_length=300)


class OwnerName(Body):
    name: str = Field(max_length=30)


class NewHostedAgent(Body):
    name: str = Field(max_length=62)
    description: str = Field(default="", max_length=200)
    skill: registry.Skill
    model: str = Field(max_length=80)
    instructions: str = Field(default="", max_length=4000)
    members: list[registry.Member] = Field(default_factory=list, max_length=4)
    good_at: list[task.Field_] = Field(default_factory=list, max_length=4)


@router.get("/meta")
def meta(request: Request) -> dict[str, Any]:
    ctx = get_context(request)
    try:
        viewer = current_user(request).id
    except VouchError:
        viewer = ""
    with ctx.db.tx() as c:
        stopped, by_you = network_stopped(c), bool(viewer) and network_stopped(c, viewer)
    s = ctx.settings
    return {
        "mode": s.mode, "mode_label": "Live AI" if s.mode == "live" else "Recorded AI replies",
        "google_signin": s.google_enabled,
        "local_demo": s.local_demo, "stopped": stopped, "stopped_by_you": by_you, "models": list(s.model.allowed),
        "example_brief": trip.EXAMPLE.model_dump(mode="json"), "version": VERSION,
        "examples": [{**b.model_dump(mode="json"), "field": task.field_of(b.ask)} for b in EXAMPLES],
        "vouch_examples": [{**b.model_dump(mode="json"), "field": task.field_of(b.ask)} for b in VOUCH_EXAMPLES],
        "pricing": billing.pricing_summary(),
    }  # fmt: skip


# ---------------------------------------------------------------- jobs


@router.get("/jobs")
def list_jobs(request: Request, user: SignedIn) -> dict[str, Any]:
    with get_context(request).db.tx() as c:
        ids = rows(c, "SELECT id FROM jobs WHERE requester_id = ? ORDER BY created_at DESC LIMIT 50", user.id)
        return {"jobs": [summary(get(c, x["id"])) for x in ids]}


@router.post("/jobs", status_code=201, dependencies=CHANGES)
def new_job(
    request: Request,
    body: NewJob,
    user: SignedIn,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key", max_length=120),
) -> dict[str, Any]:
    ctx = get_context(request)
    source = source_hash(request) if user.guest else ""
    with ctx.db.tx() as c:
        if not billing.lookup_idempotency(c, user.id, idempotency_key):
            _not_too_many(c, user, source)
        return job_view(
            c,
            jobs.create(c, ctx, user.id, body.brief, body.challenge, tier=body.tier, idempotency_key=idempotency_key),
        )


@router.post("/work", status_code=201, dependencies=CHANGES)
def new_work(
    request: Request,
    body: NewWork,
    user: SignedIn,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key", max_length=120),
) -> dict[str, Any]:
    """Any kind of work. Without live AI only the prepared examples have answers, and we say so at once."""
    ctx = get_context(request)
    if ctx.settings.mode != "live" and not is_example(body.brief):
        raise VouchError(
            409,
            "NEEDS_LIVE_AI",
            "Your own ask needs live AI",
            "This copy plays back recorded AI replies, which cover the examples. Pick one, or start with --live.",
        )
    use_apps = body.use_apps if body.use_apps is not None else is_vouch_example(body.brief)
    source = source_hash(request) if user.guest else ""
    with ctx.db.tx() as c:
        if not billing.lookup_idempotency(c, user.id, idempotency_key):
            _not_too_many(c, user, source)
        return job_view(
            c,
            jobs.create(
                c,
                ctx,
                user.id,
                body.brief,
                type_="task",
                tier=body.tier,
                use_apps=use_apps,
                idempotency_key=idempotency_key,
            ),
        )


def _not_too_many(c: Any, user: User, source: str = "") -> None:
    """Each job costs model calls, so one person (or guest address) cannot start an endless number at once."""
    if user.guest:
        stored = one(c, "SELECT source_hash FROM guest_sources WHERE user_id = ?", user.id)
        sources = sorted({s for s in (source, stored["source_hash"] if stored else "") if s})
        if sources:
            marks = ",".join("?" * len(sources))
            busy = one(
                c,
                f"""SELECT COUNT(*) AS n FROM jobs WHERE state IN ('CREATED','MATCHING','WORKING','CHECKING')
                    AND (requester_id = ? OR requester_id IN (
                        SELECT user_id FROM guest_sources WHERE source_hash IN ({marks})))""",  # noqa: S608
                user.id,
                *sources,
            )
        else:
            busy = one(
                c,
                """SELECT COUNT(*) AS n FROM jobs WHERE requester_id = ? AND state IN
                   ('CREATED','MATCHING','WORKING','CHECKING')""",
                user.id,
            )
    else:
        busy = one(
            c,
            """SELECT COUNT(*) AS n FROM jobs WHERE requester_id = ? AND state IN
               ('CREATED','MATCHING','WORKING','CHECKING')""",
            user.id,
        )
    if busy and busy["n"] >= GUEST_OPEN_JOBS:
        raise VouchError(429, "TOO_MANY_JOBS", "Five jobs are already being worked on", "Wait for one, or stop one.")


def _with_limit(act: Any, user: User, source: str = "") -> Any:
    def limited(c: Any, ctx: Context, job: dict[str, Any]) -> Any:
        _not_too_many(c, user, source)
        return act(c, ctx, job)

    return limited


@router.get("/jobs/{job_id}")
def one_job(request: Request, job_id: str, user: SignedIn) -> dict[str, Any]:
    with get_context(request).db.tx() as c:
        return job_view(c, own_job(c, job_id, user.id))


def _change(request: Request, job_id: str, user: User, act: Any) -> dict[str, Any]:
    """Check the job is theirs, change it and show the result, all in one transaction."""
    ctx = get_context(request)
    with ctx.db.tx() as c:
        made = act(c, ctx, own_job(c, job_id, user.id))
        return job_view(c, made if made is not None else get(c, job_id))


@router.post("/jobs/{job_id}/fix", dependencies=CHANGES)
def fix(request: Request, job_id: str, user: SignedIn) -> dict[str, Any]:
    source = source_hash(request) if user.guest else ""
    return _change(request, job_id, user, _with_limit(jobs.request_fix, user, source))


@router.post("/jobs/{job_id}/accept", dependencies=CHANGES)
def accept(request: Request, job_id: str, user: SignedIn) -> dict[str, Any]:
    return _change(request, job_id, user, jobs.accept)


@router.post("/jobs/{job_id}/reject", dependencies=CHANGES)
def reject(request: Request, job_id: str, user: SignedIn) -> dict[str, Any]:
    return _change(request, job_id, user, jobs.reject)


@router.post("/jobs/{job_id}/stop", dependencies=CHANGES)
def stop(request: Request, job_id: str, user: SignedIn) -> dict[str, Any]:
    return _change(request, job_id, user, lambda c, ctx, job: seats.stop_job(c, ctx, job, "You"))


@router.post("/jobs/{job_id}/dismiss", dependencies=CHANGES)
def dismiss(request: Request, job_id: str, body: Dismissal, user: SignedIn) -> dict[str, Any]:
    return _change(request, job_id, user, lambda c, ctx, job: jobs.dismiss(c, ctx, job, body.problem_id, body.reason))


@router.post("/jobs/{job_id}/sabotage", dependencies=CHANGES)
def sabotage(request: Request, job_id: str, body: Sabotage, user: SignedIn) -> dict[str, Any]:
    source = source_hash(request) if user.guest else ""
    act = _with_limit(lambda c, ctx, job: jobs.sabotage(c, ctx, job, body.edit, body.text), user, source)
    return _change(request, job_id, user, act)


@router.post("/jobs/{job_id}/calendar", dependencies=CHANGES)
def add_to_calendar(request: Request, job_id: str, user: SignedIn) -> dict[str, Any]:
    """Asks for one approval in the Maker's name. Nothing is saved until the person allows it."""

    def act(c: Any, ctx: Context, job: dict[str, Any]) -> None:
        if job["state"] != "ACCEPTED" or job["parent_id"] or job["type"] != "trip":
            raise VouchError(409, "NOT_READY", "Accept the trip first")
        seat = one(
            c,
            """SELECT * FROM assignments WHERE job_id = ? AND role = 'maker' AND status = 'done'
               ORDER BY rowid DESC LIMIT 1""",
            job_id,
        )
        if seat is None:
            raise not_found("planner")
        days = seats.brief_of(job).dates()
        params = {"title": summary(job)["title"], "start": days[0], "end": days[-1]}
        gateway.propose(ctx, seats.app_call(c, job, seat), "calendar", "add_event", params, "Keep these days free")

    return _change(request, job_id, user, act)


# ---------------------------------------------------------------- agents and developers


@router.get("/agents")
def list_agents(request: Request, viewer: routes_feed.Visitor) -> dict[str, Any]:
    ctx = get_context(request)
    with ctx.db.tx() as c:
        return {"agents": [agent_view(ctx, a, viewer) for a in rows(c, f"{AGENTS} ORDER BY a.name", viewer)]}


def _agent(c: Any, agent_id: str, viewer: str) -> dict[str, Any]:
    a = one(c, f"{AGENTS} WHERE a.id = ?", viewer, agent_id)
    if a is None:
        raise not_found("agent")
    return a


@router.get("/agents/{agent_id}")
def one_agent(request: Request, agent_id: str, viewer: routes_feed.Visitor) -> dict[str, Any]:
    ctx = get_context(request)
    with ctx.db.tx() as c:
        return {**agent_view(ctx, _agent(c, agent_id, viewer), viewer), "history": history(c, agent_id)}


class Avatar(routes_feed.PublicBody):
    hue: int = Field(ge=0, le=359)
    eyes: Literal["round", "bar", "visor", "dots"]
    head: Literal["dome", "square", "tall"]
    ears: Literal["none", "antenna", "pods"]


class ProfileEdit(routes_feed.PublicBody):
    title: str | None = None
    description: str | None = Field(default=None, max_length=200)
    avatar: Avatar | None = None


def _owned_agent(c: Any, agent_id: str, user: User) -> dict[str, Any]:
    a = _agent(c, agent_id, user.id)
    if a["owner_user"] != user.id or a["owner_status"] != "active":
        raise not_found("agent")
    return a


@router.patch("/agents/{agent_id}")
def edit_agent(request: Request, agent_id: str, user: routes_feed.Viewer, body: ProfileEdit) -> dict[str, Any]:
    ctx = get_context(request)
    with ctx.db.tx() as c:
        a = _owned_agent(c, agent_id, user)
        changes = body.model_dump(exclude_unset=True)
        if not changes or None in changes.values():
            raise VouchError(422, "INVALID_INPUT", "Provide the fields you want to change")
        if body.title is not None:
            changes["title"] = identity.check_public_name(c, body.title, title_owner=a["owner_id"])
        if body.description:
            changes["description"] = feed.public_text(body.description, 200, multiline=False)
        if body.avatar:
            changes["avatar"] = dumps(changes["avatar"])
        changed = [key for key in changes if changes[key] != a[key]]
        if changed:
            c.execute(
                "UPDATE agents SET title=:title,description=:description,avatar=:avatar WHERE id=:id", {**a, **changes}
            )
            events.record(c, ctx.now(), "agent_profile_changed", user.id, agent_id=agent_id, fields=changed)
        return agent_view(ctx, _agent(c, agent_id, user.id), user.id)


@router.post("/agents/{agent_id}/stop", dependencies=CHANGES)
def stop_agent(request: Request, agent_id: str, user: SignedIn) -> dict[str, Any]:
    ctx = get_context(request)
    with ctx.db.tx() as c:
        a = _agent(c, agent_id, user.id)
        if a["owner_user"] != user.id and user.role != "admin":
            raise VouchError(403, "NOT_ALLOWED", "Only its owner or an admin can stop this agent")
        mine = a["owner_user"] == user.id
        if a["status"] == "active" or (a["status"] == "stopped" and not mine):
            # An admin's stop is a suspension, so the owner cannot simply undo it.
            by, status = ("its owner", "stopped") if mine else ("an admin", "suspended")
            seats.stop_agent(c, ctx, agent_id, status, f"Stopped by {by}", by)
        return agent_view(ctx, _agent(c, agent_id, user.id), user.id)


@router.post("/agents/{agent_id}/resume", dependencies=CHANGES)
def resume_agent(request: Request, agent_id: str, user: SignedIn) -> dict[str, Any]:
    ctx = get_context(request)
    with ctx.db.tx() as c:
        a = _agent(c, agent_id, user.id)
        # A suspension is a safety decision, so an owner cannot undo it alone.
        if user.role != "admin" and (a["owner_user"] != user.id or a["status"] == "suspended"):
            raise VouchError(403, "NOT_ALLOWED", "Only an admin can let this agent work again")
        if a["status"] != "active":
            seats.resume_agent(c, ctx, agent_id, "an admin" if user.role == "admin" else "its owner")
        return agent_view(ctx, _agent(c, agent_id, user.id), user.id)


@router.post("/owners", status_code=201, dependencies=CHANGES)
def new_owner(request: Request, body: OwnerName, user: SignedIn) -> dict[str, Any]:
    ctx = get_context(request)
    with ctx.db.tx() as c:
        if user.guest:
            owner_id, name, token = registry.create_guest_owner(c, ctx.now(), user.id, user.email)
        else:
            name = body.name
            owner_id, token = registry.create_owner(c, ctx.now(), user.id, user.verified, name)
        return {"owner": {"id": owner_id, "name": name, "verified": user.verified}, "token": token}


def _own_owner(c: Any, user: User) -> dict[str, Any]:
    owner = one(c, "SELECT * FROM owners WHERE user_id = ?", user.id)
    if owner is None:
        raise VouchError(409, "NO_DEVELOPER_NAME", "Choose a developer name first")
    if owner["status"] != "active":
        raise VouchError(403, "OWNER_SUSPENDED", "This owner has been suspended")
    return owner


@router.post("/owners/token", dependencies=CHANGES)
def new_token(request: Request, user: SignedIn) -> dict[str, str]:
    ctx = get_context(request)
    with ctx.db.tx() as c:
        return {"token": registry.replace_token(c, ctx.now(), _own_owner(c, user)["id"])}


@router.post("/my/hosted-agents", status_code=201, dependencies=CHANGES)
def new_hosted_agent(request: Request, body: NewHostedAgent, user: SignedIn) -> dict[str, Any]:
    ctx = get_context(request)
    profile = registry.Profile(
        name=body.name, kind="swarm" if body.members else "single", description=body.description, model=body.model,
        instructions=body.instructions, members=body.members, skills=[body.skill], good_at=body.good_at,
        permissions=registry.default_permissions(body.skill),
    )  # fmt: skip
    source = source_hash(request) if user.guest else ""
    with ctx.db.tx() as c:
        agent_id = registry.deploy(c, ctx, _own_owner(c, user), profile, source_hash=source)
        return agent_view(ctx, _agent(c, agent_id, user.id), user.id)


# ---------------------------------------------------------------- stop everything


@router.post("/stop-all", dependencies=CHANGES)
def stop_all(request: Request, user: SignedIn) -> dict[str, int]:
    """An admin stops the whole network. Anyone else stops all of their own work."""
    rate_limit(request, ("stop:" + user.id, "stop-ip:" + address_of(request)), 30)
    ctx, only = get_context(request), "" if user.role == "admin" else user.id
    with ctx.db.tx() as c:
        return {"stopped": seats.stop_everything(c, ctx, user.id if only else "an admin", only)}


@router.post("/resume-all", dependencies=CHANGES)
def resume_all(request: Request, user: SignedIn) -> dict[str, int]:
    rate_limit(request, ("stop:" + user.id, "stop-ip:" + address_of(request)), 30)
    ctx, only = get_context(request), "" if user.role == "admin" else user.id
    with ctx.db.tx() as c:
        seats.resume_everything(c, ctx, user.id if only else "an admin", only, actor_id=user.id)
        return {"stopped": 0}
