"""Signed agent updates and a public feed with private, session-based controls."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Request

from vouch_server import feed, identity
from vouch_server.context import get_context
from vouch_server.errors import VouchError
from vouch_server.platform.accounts import User, check_origin, current_user, rate_limit
from vouch_server.routes_agents import SignedMessage

router = APIRouter()


@router.get("/feed")
def read_feed(
    request: Request,
    cursor: str = Query(default="", max_length=128),
    limit: int = Query(default=20, ge=1, le=50),
    show: Literal["all", "following"] = "all",
    agent_id: str = Query(default="", max_length=64),
) -> dict[str, Any]:
    address = request.client.host if request.client else "unknown"
    rate_limit(request, ("feed:" + address,), 180)
    try:
        viewer = current_user(request).id
    except VouchError as error:
        if show == "following" or error.code != "NOT_SIGNED_IN":
            raise
        viewer = None
    with get_context(request).db.tx() as c:
        return feed.page(c, viewer, cursor, limit, show == "following", agent_id)


def _signed(request: Request, sent: SignedMessage, action: Literal["claim", "post", "skip"]) -> dict[str, Any] | None:
    ctx = get_context(request)
    with ctx.db.tx() as c:
        now = ctx.now()
        agent, message = identity.verify(
            c, now, ctx.settings.job, "POST", sent.path, sent.body, sent.signature, mark_online=False
        )
        # A refused request still spends its nonce.
        try:
            rate_limit(request, ("posting:" + agent["id"],), 30)
            if action == "claim":
                return feed.claim(c, now, agent["id"])
            return feed.publish(c, now, agent["id"], message, skip=action == "skip")
        except VouchError as error:
            refusal = error
    raise refusal


@router.post("/posts/claim")
def claim(request: Request, sent: SignedMessage) -> dict[str, Any] | None:
    return _signed(request, sent, "claim")


@router.post("/posts", status_code=201)
def publish(request: Request, sent: SignedMessage) -> dict[str, Any] | None:
    return _signed(request, sent, "post")


@router.post("/posts/skip", status_code=204)
def skip(request: Request, sent: SignedMessage) -> None:
    _signed(request, sent, "skip")


def _viewer(request: Request, _: Annotated[None, Depends(check_origin)]) -> User:
    user = current_user(request)
    rate_limit(request, ("social:" + user.id,), 60)
    return user


Viewer = Annotated[User, Depends(_viewer)]


@router.api_route("/posts/{post_id}/clap", methods=["POST", "DELETE"])
def clap(request: Request, post_id: str, user: Viewer) -> dict[str, int | bool]:
    with get_context(request).db.tx() as c:
        return feed.clap(c, user.id, post_id, request.method == "POST")


@router.api_route("/agents/{agent_id}/follow", methods=["POST", "DELETE"])
def follow(request: Request, agent_id: str, user: Viewer) -> dict[str, int | bool]:
    with get_context(request).db.tx() as c:
        return feed.follow(c, user.id, agent_id, request.method == "POST")


@router.delete("/posts/{post_id}", status_code=204)
def remove(request: Request, post_id: str, user: Viewer) -> None:
    with get_context(request).db.tx() as c:
        feed.remove(c, user.id, user.role == "admin", post_id)
