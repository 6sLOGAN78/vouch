"""Account mail. Public requests never report whether we found or mailed a user."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import HTMLResponse
from pydantic import Field

from vouch_server.accounts import service as accounts
from vouch_server.api.platform import Body, Ctx, Origin, SignedIn
from vouch_server.core.errors import VouchError
from vouch_server.mail import links, outbox, webhook
from vouch_server.mail.pages import action_page
from vouch_server.platform import logs

router = APIRouter(prefix="/v1")


class Preferences(Body):
    job_needs_you: bool
    job_finished: bool
    weekly_summary: bool


class Address(Body):
    email: str = Field(min_length=1, max_length=254)


class Link(Body):
    token: str = Field(min_length=1, max_length=128)


class Reset(Link):
    password: str = Field(min_length=8, max_length=256)


def _limit(request: Request) -> None:
    accounts.rate_limit(request, ("mail:" + accounts.source_hash(request),), 10)


_PUBLIC = [*Origin, Depends(_limit)]


@router.get("/mail/preferences")
def preferences(ctx: Ctx, user: SignedIn) -> dict[str, bool]:
    with ctx.db.tx() as c:
        return outbox.preferences(c, user.id)


@router.put("/mail/preferences", dependencies=Origin)
def update_preferences(ctx: Ctx, user: SignedIn, body: Preferences) -> dict[str, bool]:
    with ctx.db.tx() as c:
        outbox.set_preferences(c, ctx.settings, user.id, body.model_dump())
        logs.log("mail_preferences_changed", user_id=user.id)
        return outbox.preferences(c, user.id)


@router.post("/auth/confirm/request", status_code=202, dependencies=_PUBLIC)
def request_confirmation(ctx: Ctx, body: Address) -> dict[str, bool]:
    links.request_link(ctx, "confirm", body.email)
    return {"ok": True}


@router.post("/auth/reset/request", status_code=202, dependencies=_PUBLIC)
def request_reset(ctx: Ctx, body: Address) -> dict[str, bool]:
    links.request_link(ctx, "reset", body.email)
    return {"ok": True}


@router.post("/auth/confirm", dependencies=_PUBLIC)
def confirm(ctx: Ctx, body: Link) -> dict[str, bool]:
    links.redeem(ctx, "confirm", body.token)
    return {"ok": True}


@router.post("/auth/reset", dependencies=_PUBLIC)
def reset(ctx: Ctx, body: Reset) -> dict[str, bool]:
    links.redeem(ctx, "reset", body.token, body.password)
    return {"ok": True}


@router.get("/auth/reset")
@router.get("/auth/confirm")
@router.get("/mail/unsubscribe")
def open_link(request: Request) -> HTMLResponse:
    return action_page(request.url.path.rsplit("/", 1)[1])


@router.post("/mail/unsubscribe")
def unsubscribe(ctx: Ctx, token: Annotated[str, Query(min_length=1, max_length=128)]) -> dict[str, bool]:
    # Mail clients send a form POST without a cookie or browser Origin.
    links.unsubscribe(ctx, token)
    return {"ok": True}


@router.post("/mail/webhook")
async def bounced(request: Request, ctx: Ctx) -> dict[str, bool]:
    values = [request.headers.getlist("svix-" + key) for key in ("id", "timestamp", "signature")]
    if any(len(v) != 1 for v in values):
        raise VouchError(400, "INVALID_MAIL_WEBHOOK", "Invalid mail webhook")
    webhook.receive(ctx, await request.body(), values[0][0], values[1][0], values[2][0])
    return {"ok": True}
