"""Browser API. Signed agent endpoints live in core."""

import contextlib
import sqlite3
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from vouch_server.accounts import service as accounts
from vouch_server.accounts.service import User, check_origin, current_user
from vouch_server.apps import connections, gateway
from vouch_server.apps.sandbox import APPS
from vouch_server.core import errors
from vouch_server.core.context import Context, get_context
from vouch_server.core.migrations import MIGRATIONS
from vouch_server.core.settings import BadSetup
from vouch_server.platform import metrics, notifications, reminders

router = APIRouter()
Ctx = Annotated[Context, Depends(get_context)]
SignedIn = Annotated[User, Depends(current_user)]
Origin = [Depends(check_origin)]
Id = Annotated[str, Field(min_length=1, max_length=100)]


class Body(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")


class Credentials(Body):
    email: str = Field(max_length=254)
    password: str = Field(max_length=256)


class Access(Body):
    scopes: list[Id] = Field(min_length=1, max_length=20)


class NewReminder(Body):
    text: str = Field(min_length=1, max_length=200, pattern=r"^\S[^\x00-\x1f\x7f\u2028\u2029]*$")
    due_at: float = Field(allow_inf_nan=False)
    job_id: Id | None = None


class ReadIds(Body):
    ids: list[Id] = Field(max_length=500)


@router.get("/v1/auth/me")
def me(user: SignedIn) -> User:
    return user


@router.post("/v1/auth/signup")
def signup(request: Request, response: Response, body: Credentials) -> User:
    return accounts.signup(request, response, body.email, body.password)


@router.post("/v1/auth/signin")
def signin(request: Request, response: Response, body: Credentials) -> User:
    return accounts.signin(request, response, body.email, body.password)


@router.post("/v1/auth/demo")
def demo(request: Request, response: Response) -> User:
    return accounts.demo(request, response)


@router.post("/v1/auth/guest", status_code=201)
def guest(request: Request, response: Response) -> User:
    return accounts.guest(request, response)


@router.post("/v1/auth/signout", status_code=204)
def signout(request: Request, response: Response) -> None:
    accounts.signout(request, response)


@router.delete("/v1/auth/me", status_code=204, dependencies=Origin)
def delete_me(request: Request, response: Response, user: SignedIn) -> None:
    accounts.delete_account(request, response, user)


@router.get("/v1/apps")
def catalog() -> dict[str, Any]:
    return {
        "apps": [
            {
                "app": key,
                "name": app.name,
                "category": app.category,
                "about": app.description,
                "sandbox": True,
                "scopes": [{"id": k, "label": v.label, "kind": v.kind} for k, v in app.actions.items()],
                "never": list(app.never),
            }
            for key, app in APPS.items()
        ]
    }


@router.get("/v1/connections")
def connected(ctx: Ctx, user: SignedIn) -> dict[str, Any]:
    with ctx.db.tx() as c:
        return {"apps": [connections.describe(c, user.id, app) for app in APPS]}


@router.post("/v1/connections/{app}", dependencies=Origin)
def connect(app: str, body: Access, ctx: Ctx, user: SignedIn) -> dict[str, Any]:
    return connections.change(ctx, user.id, app, body.scopes)


@router.delete("/v1/connections/{app}", dependencies=Origin)
def disconnect(app: str, ctx: Ctx, user: SignedIn) -> dict[str, Any]:
    return connections.change(ctx, user.id, app, None)


@router.get("/v1/approvals")
def approvals(
    ctx: Ctx, user: SignedIn, job_id: Annotated[str | None, Query(min_length=1, max_length=100)] = None
) -> dict[str, Any]:
    return {"approvals": gateway.approvals(ctx, user.id, job_id)}


@router.post("/v1/approvals/{approval_id}/allow", dependencies=Origin)
def allow(approval_id: str, ctx: Ctx, user: SignedIn, body: Body | None = None) -> dict[str, Any]:
    return gateway.decide(ctx, user.id, approval_id, True)


@router.post("/v1/approvals/{approval_id}/deny", dependencies=Origin)
def deny(approval_id: str, ctx: Ctx, user: SignedIn, body: Body | None = None) -> dict[str, Any]:
    return gateway.decide(ctx, user.id, approval_id, False)


@router.get("/v1/reminders")
def list_reminders(ctx: Ctx, user: SignedIn) -> dict[str, Any]:
    with ctx.db.tx() as c:
        return reminders.listing(c, ctx, user.id)


@router.post("/v1/reminders", status_code=201, dependencies=Origin)
def add_reminder(ctx: Ctx, user: SignedIn, body: NewReminder) -> dict[str, Any]:
    with ctx.db.tx() as c:
        return reminders.create(c, ctx, user.id, body.text, body.due_at, body.job_id)


@router.delete("/v1/reminders/{reminder_id}", status_code=204, dependencies=Origin)
def remove_reminder(reminder_id: str, ctx: Ctx, user: SignedIn) -> None:
    with ctx.db.tx() as c:
        reminders.remove(c, user.id, reminder_id)


@router.get("/v1/notifications")
def inbox(ctx: Ctx, user: SignedIn) -> dict[str, Any]:
    if user.role == "admin":
        metrics.snapshot(ctx, audit=False)
    with ctx.db.tx() as c:
        return notifications.inbox(c, user.id)


@router.post("/v1/notifications/read", dependencies=Origin)
def mark_read(ctx: Ctx, user: SignedIn, body: ReadIds) -> dict[str, int]:
    with ctx.db.tx() as c:
        return {"unread": notifications.mark_read(c, ctx.now(), user.id, body.ids)}


@router.get("/v1/monitoring")
def monitoring(request: Request, ctx: Ctx, user: SignedIn) -> dict[str, Any]:
    if user.role == "admin":
        return metrics.snapshot(ctx)
    # Registered users and guests share the same light monitoring page: counts only, no full audit-chain walk,
    # no alert-state mutation, and rate-limited per address.
    accounts.rate_limit(request, ("monitoring:" + accounts.address_of(request),), 60)
    return metrics.snapshot(ctx, audit=False, mutate=False)


@router.get("/metrics")
def prometheus(request: Request, ctx: Ctx) -> Response:
    if not accounts.local_peer(request):
        accounts.require_admin(request)
    return Response(metrics.prometheus(ctx), media_type="text/plain; version=0.0.4; charset=utf-8")


@router.get("/healthz")
def health() -> dict[str, Any]:
    return {"ok": True, "checks": {"process": True}}


@router.get("/readyz")
def ready(request: Request, ctx: Ctx) -> JSONResponse:
    checks = {"database": False, "schema": False, "settings": False, "serving": not ctx.shutting_down}
    with contextlib.suppress(sqlite3.Error):
        with ctx.db.tx() as c:
            version = c.execute("PRAGMA user_version").fetchone()[0]
        checks["database"] = True
        checks["schema"] = version == len(MIGRATIONS)
    with contextlib.suppress(BadSetup):
        ctx.settings.check(server=True)
        checks["settings"] = True
    if not all(checks.values()):
        return errors.problem(request, 503, "NOT_READY", "The server is not ready", "Try again soon.", checks=checks)
    return JSONResponse({"ok": True, "checks": checks})
