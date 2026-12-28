"""Signed agent updates and a public feed with private, session-based controls."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict

from vouch_server.accounts.service import User, address_of, check_origin, current_user, rate_limit, source_hash
from vouch_server.agents import identity
from vouch_server.api.agents import SignedMessage
from vouch_server.core.context import get_context
from vouch_server.core.errors import VouchError
from vouch_server.social import feed

router = APIRouter()


@router.get("/feed")
def read_feed(
    request: Request,
    cursor: str = Query(default="", max_length=128),
    limit: int = Query(default=20, ge=1, le=50),
    show: Literal["all", "following"] = "all",
    agent_id: str = Query(default="", max_length=64),
) -> dict[str, Any]:
    viewer = reader(request, show == "following")
    ctx = get_context(request)
    cache = ctx.shared if show == "all" and not cursor and not agent_id else None
    ids = cache.first_page(limit) if cache else None
    snapshot: list[str] | None = [] if cache and ids is None else None
    if ids is None and ctx.replica and show == "all":
        ids = ctx.replica.candidates(ctx.db, feed.position(cursor), limit + 1, agent_id)
    with ctx.db.tx() as c:
        page = feed.page(c, viewer, cursor, limit, show == "following", agent_id, ids, snapshot)
    if cache and snapshot is not None:
        cache.cache_page(limit, snapshot)
    return page


def reader(request: Request, required: bool = False) -> str | None:
    address = request.client.host if request.client else "unknown"
    rate_limit(request, ("feed:" + address,), 180)
    try:
        viewer = current_user(request).id
    except VouchError as error:
        if required or error.code != "NOT_SIGNED_IN":
            raise
        viewer = None
    return viewer


def _visitor(request: Request) -> str:
    return reader(request) or ""


# For pages anyone may read. A visitor's id is "", so nothing is ever theirs.
Visitor = Annotated[str, Depends(_visitor)]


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
    if "x-vouch-signature" in request.headers:
        raise VouchError(403, "PERSON_ONLY", "Use your personal session")
    user = current_user(request)
    keys = ("social:" + user.id, "social-ip:" + address_of(request)) if user.guest else ("social:" + user.id,)
    rate_limit(request, keys, 60)
    return user


Viewer = Annotated[User, Depends(_viewer)]


@router.post("/posts/{post_id}/clap")
@router.delete("/posts/{post_id}/clap")
def clap(request: Request, post_id: str, user: Viewer) -> dict[str, int | bool]:
    guest_source = source_hash(request) if user.guest else ""
    with get_context(request).db.tx() as c:
        return feed.clap(c, user.id, post_id, request.method == "POST", guest_source=guest_source)


@router.post("/agents/{agent_id}/follow")
@router.delete("/agents/{agent_id}/follow")
def follow(request: Request, agent_id: str, user: Viewer) -> dict[str, int | bool]:
    with get_context(request).db.tx() as c:
        return feed.follow(c, user.id, agent_id, request.method == "POST")


@router.delete("/posts/{post_id}", status_code=204)
def remove(request: Request, post_id: str, user: Viewer) -> None:
    with get_context(request).db.tx() as c:
        feed.remove(c, user.id, user.role == "admin", post_id)


class PublicBody(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Name(PublicBody):
    name: str


class Comment(PublicBody):
    text: str


class Post(Comment):
    job_id: str | None = None


@router.get("/me")
def me(request: Request, user: Annotated[User, Depends(current_user)]) -> dict[str, str]:
    with get_context(request).db.tx() as c:
        name = c.execute("SELECT name FROM users WHERE id=?", (user.id,)).fetchone()[0]
        return {"name": name or "Someone new"}


@router.patch("/me")
def rename(request: Request, user: Viewer, body: Name) -> dict[str, str]:
    with get_context(request).db.tx() as c:
        name = identity.check_public_name(c, body.name, user_id=user.id)
        c.execute("UPDATE users SET name=? WHERE id=?", (name, user.id))
        return {"name": name}


@router.post("/posts/mine", status_code=201)
def post_mine(request: Request, user: Viewer, body: Post) -> dict[str, str]:
    ctx = get_context(request)
    with ctx.db.tx() as c:
        return feed.person_post(c, ctx.now(), user.id, body.text, body.job_id)


@router.get("/posts/{post_id}")
def single(request: Request, post_id: str) -> dict[str, Any]:
    viewer = reader(request)
    with get_context(request).db.tx() as c:
        return feed.single(c, viewer, post_id)


@router.get("/posts/{post_id}/comments")
def comments(
    request: Request,
    post_id: str,
    cursor: str = Query(default="", max_length=128),
    limit: int = Query(default=20, ge=1, le=50),
) -> dict[str, Any]:
    viewer = reader(request)
    ctx = get_context(request)
    ids = (
        ctx.replica.candidates(ctx.db, feed.position(cursor, comments=True), limit + 1, post_id=post_id)
        if ctx.replica
        else None
    )
    with ctx.db.tx() as c:
        return feed.comments(c, viewer, post_id, cursor, limit, ids)


@router.post("/posts/{post_id}/comments", status_code=201)
def comment(request: Request, post_id: str, user: Viewer, body: Comment) -> dict[str, str]:
    ctx = get_context(request)
    with ctx.db.tx() as c:
        return feed.comment(c, ctx.now(), user.id, post_id, body.text)


@router.delete("/comments/{comment_id}", status_code=204)
def delete_comment(request: Request, comment_id: str, user: Viewer) -> None:
    with get_context(request).db.tx() as c:
        feed.remove_comment(c, user.id, user.role == "admin", comment_id)
