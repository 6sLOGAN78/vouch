"""Builds the web app from its parts. Tests and attacks call this too, with their own database and clock."""

from __future__ import annotations

import asyncio
import signal
import sqlite3
import threading
import time
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from types import FrameType

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.types import Receive, Scope, Send

from vouch_server.agents import identity, packs
from vouch_server.api import agents as routes_agents
from vouch_server.api import attacks as routes_attacks
from vouch_server.api import billing as routes_billing
from vouch_server.api import mail as routes_mail
from vouch_server.api import memory as routes_memory
from vouch_server.api import people as routes_people
from vouch_server.api import platform as platform_routes
from vouch_server.api import scheduler as routes_scheduler
from vouch_server.api import traces as routes_traces
from vouch_server.apps import prepared
from vouch_server.core import errors
from vouch_server.core.context import Context
from vouch_server.core.db import Database, one
from vouch_server.core.settings import BadSetup, Settings
from vouch_server.jobs import schedules, seats
from vouch_server.memory import service as memory
from vouch_server.platform import exports, logs, metrics, middleware, reminders, shared
from vouch_server.platform.scheduler import Scheduler
from vouch_server.social.store import Replica


def create_app(settings: Settings, clock: Callable[[], float] = time.time) -> FastAPI:
    settings.check()
    if settings.google_enabled:
        from vouch_server.accounts import google

        google.require_extra()
    if not logs.request_id():
        logs.configure(
            settings.log_level,
            settings.log_file,
            settings.log_max_bytes,
            settings.log_backups,
            sample_every=settings.log_sample_every,
        )
    try:
        ctx = Context(settings, Database(settings.db_path), clock)
        ctx.memory = memory.Memory(ctx.db, clock=ctx.clock, settings=settings)
        if settings.cassandra:
            from vouch_server.social.cassandra import CassandraFeed

            ctx.replica = Replica(CassandraFeed(settings.cassandra))
        _system_user(ctx)
        with ctx.db.tx() as c:
            packs.sync(c, ctx.now())
        scheduler = Scheduler(ctx)
    except sqlite3.Error:
        raise BadSetup("Cannot open or initialise VOUCH_DB. Check its permissions and schema.") from None

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        previous = signal.getsignal(signal.SIGTERM)

        def stop(number: int, frame: FrameType | None) -> None:
            ctx.shutting_down = True
            if callable(previous):
                previous(number, frame)

        # Uvicorn drains connections before lifespan shutdown. Refuse claims from the signal onwards.
        listen = threading.current_thread() is threading.main_thread() and callable(previous)
        if listen:
            signal.signal(signal.SIGTERM, stop)
        try:
            settings.check(server=True)
            if settings.redis_url:
                ctx.shared = shared.connect(settings.redis_url, settings.secret_key)
            if settings.sentry_dsn:
                from vouch_server.platform.sentry import client

                app.state.sentry = client(settings.sentry_dsn)
            consumers: list[Callable[[str], None]] = []
            if settings.langfuse_host:
                from vouch_server.platform.langfuse import Langfuse

                consumers.append(Langfuse(ctx).export)
            qdrant = memory.connect_qdrant(settings)
            if ctx.memory is None:
                ctx.memory = memory.Memory(
                    ctx.db,
                    client=qdrant.client if qdrant else None,
                    models=qdrant.models if qdrant else None,
                    qdrant=qdrant,
                    clock=ctx.clock,
                    settings=settings,
                )
            elif qdrant is not None:
                ctx.memory.qdrant = qdrant
                ctx.memory.client = qdrant.client
                ctx.memory.models = qdrant.models
            consumers.append(ctx.memory.remember)
            if consumers:
                exports.watch(ctx.db)
                ctx.exports = [exports.Worker(send) for send in consumers]
            await asyncio.to_thread(tidy, ctx)
            scheduler.start()
            housekeeping = asyncio.create_task(_every_second(ctx))
            logs.log("server_ready", mode=settings.mode, log_level=settings.log_level)
            try:
                yield
            finally:
                ctx.shutting_down = True
                housekeeping.cancel()
                with suppress(asyncio.CancelledError):
                    await housekeeping
                await asyncio.to_thread(scheduler.close)
        finally:
            if listen:
                signal.signal(signal.SIGTERM, previous)
            if ctx.exports:
                exports.dispatch(ctx.db, ctx.exports)
                for worker in ctx.exports:
                    await asyncio.to_thread(worker.close)
            if ctx.replica:
                await asyncio.to_thread(ctx.replica.close)
            if ctx.shared:
                await asyncio.to_thread(ctx.shared.close)
            if ctx.memory:
                with suppress(Exception):
                    await asyncio.to_thread(ctx.memory.close)
            if sentry := getattr(app.state, "sentry", None):
                with suppress(Exception):
                    await asyncio.to_thread(sentry.close, timeout=0.5)
            await asyncio.to_thread(ctx.db.close)
            logs.log("database_closed")
            logs.flush()

    app = FastAPI(title="Vouch", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.state.ctx = ctx
    app.state.scheduler = scheduler
    errors.install(app)
    middleware.install(app)
    for router in (
        routes_agents.router,
        routes_people.router,
        routes_memory.router,
        routes_billing.router,
        routes_mail.router,
        routes_scheduler.router,
        platform_routes.router,
    ):
        app.include_router(router)
    app.include_router(routes_traces.router)
    app.include_router(routes_attacks.router)
    if settings.google_enabled:
        app.include_router(google.router)
    if Path(settings.web_dir).is_dir():
        _static_fallback(app, settings.web_dir)
    return app


def _static_fallback(app: FastAPI, directory: str) -> None:
    # A root mount would swallow method errors and even return the HTML 404 for unknown API calls.
    files = StaticFiles(directory=directory, html=True)

    async def fallback(scope: Scope, receive: Receive, send: Send) -> None:
        path = scope["path"]
        if scope["type"] != "http" or path == "/v1" or path.startswith("/v1/"):
            await app.router.not_found(scope, receive, send)
            return
        scope["vouch.route"] = "/{path:path}"
        await files(scope, receive, send)

    app.router.default = fallback


def _system_user(ctx: Context) -> None:
    """Test jobs need a requester. This one has no password, so nobody can sign in as it."""
    with ctx.db.tx() as c:
        if one(c, "SELECT 1 AS x FROM users WHERE id = ?", seats.SYSTEM_USER) is None:
            c.execute(
                "INSERT INTO users (id, email, verified, created_at) VALUES (?, 'tests@vouch.invalid', 1, ?)",
                (seats.SYSTEM_USER, ctx.now()),
            )


def tidy(ctx: Context) -> None:
    metrics.snapshot(ctx, audit=False)
    with ctx.db.tx() as c:
        seats.sweep(c, ctx)
        prepared.expire_due(c, ctx.now())
        schedules.run_due(c, ctx)
        reminders.send_due(c, ctx)
        identity.forget_old_nonces(c, ctx.now(), ctx.settings.job)
    exports.dispatch(ctx.db, ctx.exports)
    if ctx.replica:
        ctx.replica.deliver(ctx.db)


async def _every_second(ctx: Context) -> None:
    """Deadlines must pass even when no request arrives. One failure is logged and the next second tries again."""
    while True:
        await asyncio.sleep(1)
        try:
            await asyncio.to_thread(tidy, ctx)
        except Exception as e:
            logs.log("housekeeping_failed", level="error", error_type=type(e).__name__, where=logs.where(e))
