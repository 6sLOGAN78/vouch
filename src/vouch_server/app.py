"""Builds the web app from its parts. Tests and attacks call this too, with their own database and clock."""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from vouch_server import errors, identity, routes_agents, routes_attacks, routes_people, seats
from vouch_server.context import Context
from vouch_server.db import Database, one
from vouch_server.platform import logs, middleware
from vouch_server.platform import routes as platform_routes
from vouch_server.settings import Settings


def create_app(settings: Settings, clock: Callable[[], float] = time.time) -> FastAPI:
    logs.configure(settings.log_level)
    ctx = Context(settings.check(), Database(settings.db_path), clock)
    _system_user(ctx)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        housekeeping = asyncio.create_task(_every_second(ctx))
        yield
        housekeeping.cancel()

    app = FastAPI(title="Vouch", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.state.ctx = ctx
    errors.install(app)
    middleware.install(app)
    for router in (routes_agents.router, routes_people.router, platform_routes.router):
        app.include_router(router)
    app.include_router(routes_attacks.router)
    if Path(settings.web_dir).is_dir():
        app.mount("/", StaticFiles(directory=settings.web_dir, html=True))
    return app


def _system_user(ctx: Context) -> None:
    """Test jobs need a requester. This one has no password, so nobody can sign in as it."""
    with ctx.db.tx() as c:
        if one(c, "SELECT 1 AS x FROM users WHERE id = ?", seats.SYSTEM_USER) is None:
            c.execute(
                "INSERT INTO users (id, email, verified, created_at) VALUES (?, 'tests@vouch.invalid', 1, ?)",
                (seats.SYSTEM_USER, ctx.now()),
            )


def tidy(ctx: Context) -> None:
    with ctx.db.tx() as c:
        seats.sweep(c, ctx)
        identity.forget_old_nonces(c, ctx.now(), ctx.settings.job)


async def _every_second(ctx: Context) -> None:
    """Deadlines must pass even when no request arrives. One failure is logged and the next second tries again."""
    while True:
        await asyncio.sleep(1)
        try:
            await asyncio.to_thread(tidy, ctx)
        except Exception as e:
            logs.log("housekeeping_failed", level="error", error_type=type(e).__name__, where=logs.where(e))
