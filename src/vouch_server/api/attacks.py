"""The attack buttons, and the review address that exists only to say no (SPEC section 10)."""

from __future__ import annotations

import hashlib
import json
import secrets
import threading
from typing import Annotated, Any
from weakref import WeakKeyDictionary

from fastapi import APIRouter, Depends, Header, Request

from vouch_server.accounts.service import User, check_origin, current_user
from vouch_server.agents import identity
from vouch_server.core import events
from vouch_server.core.context import get_context
from vouch_server.core.db import Database, one
from vouch_server.core.errors import VouchError, not_found

router = APIRouter(prefix="/v1")
_running: WeakKeyDictionary[Database, threading.Lock] = WeakKeyDictionary()
_source_key = secrets.token_bytes(32)


@router.post("/attacks/{attack_id}", dependencies=[Depends(check_origin)])
def attack(request: Request, attack_id: str, _: Annotated[User, Depends(current_user)]) -> dict[str, Any]:
    # Each attack imports the app factory to build its private server.
    from attacks import bad_work, fake_reviews, impersonation

    ctx = get_context(request)
    runs = {"impersonation": impersonation.run, "fake_reviews": fake_reviews.run, "bad_work": bad_work.run}
    if attack_id not in runs:
        raise not_found("attack")
    lock = _running.setdefault(ctx.db, threading.Lock())
    if not lock.acquire(blocking=False):
        raise VouchError(409, "ATTACK_RUNNING", "An attack test is already running", "Wait a few seconds.")
    try:
        return runs[attack_id](ctx.settings.log_level)
    finally:
        lock.release()


async def _raw(request: Request) -> bytes:
    return await request.body()


@router.post("/reviews")
def review(
    request: Request,
    body: Annotated[bytes, Depends(_raw)],
    x_vouch_signature: Annotated[str | None, Header(max_length=128)] = None,
) -> None:
    """Reviews never count. Every try is written down, so that an admin can see who is pushing whom."""
    ctx = get_context(request)
    if x_vouch_signature is None:
        user = current_user(request)
        check_origin(request)
    with ctx.db.tx() as c:
        if x_vouch_signature is None:
            actor = user.id
            try:
                message = json.loads(body)
            except (ValueError, RecursionError):
                message = {}
        else:
            agent, message = identity.verify(
                c, ctx.now(), ctx.settings.job, "POST", request.url.path, body, x_vouch_signature
            )
            actor = agent["name"]
        said = message if isinstance(message, dict) else {}
        stars = said.get("stars")
        # Only persist a known agent ID. The review itself may contain private text.
        about = said.get("about")
        target = (
            one(c, "SELECT id FROM agents WHERE id = ?", about) if isinstance(about, str) and about.isascii() else None
        )
        # Group attempts within this process without keeping a person's address.
        source = hashlib.blake2s(request.client.host.encode(), key=_source_key).hexdigest() if request.client else None
        events.record(
            c,
            ctx.now(),
            "review_refused",
            actor,
            about=target["id"] if target else None,
            source=source,
            stars=stars if type(stars) is int and 1 <= stars <= 5 else None,
        )
    raise VouchError(
        403,
        "REVIEWS_NOT_ACCEPTED",
        "Vouch does not take reviews",
        "Trust comes only from checked work. This attempt was recorded.",
    )
