"""The attack buttons, and the review address that exists only to say no (SPEC section 10)."""

from __future__ import annotations

import importlib
import json
import threading
from typing import Annotated, Any
from weakref import WeakKeyDictionary

from fastapi import APIRouter, Depends, Header, Request

from vouch_server import events, identity
from vouch_server.context import get_context
from vouch_server.db import Database
from vouch_server.errors import VouchError, not_found
from vouch_server.platform.accounts import User, check_origin, current_user

router = APIRouter(prefix="/v1")
ATTACKS = ("impersonation", "fake_reviews", "bad_work")
_running: WeakKeyDictionary[Database, threading.Lock] = WeakKeyDictionary()


@router.post("/attacks/{attack_id}", dependencies=[Depends(check_origin)])
def attack(request: Request, attack_id: str, _: Annotated[User, Depends(current_user)]) -> dict[str, Any]:
    ctx = get_context(request)
    if attack_id not in ATTACKS:
        raise not_found("attack")
    lock = _running.setdefault(ctx.db, threading.Lock())
    if not lock.acquire(blocking=False):
        raise VouchError(409, "ATTACK_RUNNING", "An attack test is already running", "Wait a few seconds.")
    try:
        # Imported here because each attack builds a server, which imports this module.
        # The attack gets its own database. Only the log level is shared, so it is passed on.
        report: dict[str, Any] = importlib.import_module(f"attacks.{attack_id}").run(ctx.settings.log_level)
        return report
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
            except ValueError:
                message = {}
        else:
            agent, message = identity.verify(
                c, ctx.now(), ctx.settings.job, "POST", request.url.path, body, x_vouch_signature
            )
            actor = agent["name"]
        said = message if isinstance(message, dict) else {}
        stars = said.get("stars")
        events.record(
            c,
            ctx.now(),
            "review_refused",
            actor,
            about=str(said.get("about", ""))[:40],
            stars=stars if isinstance(stars, int) and 1 <= stars <= 5 else None,
        )
    raise VouchError(
        403,
        "REVIEWS_NOT_ACCEPTED",
        "Vouch does not take reviews",
        "Trust comes only from checked work. This attempt was recorded.",
    )
