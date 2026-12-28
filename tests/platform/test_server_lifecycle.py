import asyncio
import json
import secrets
import signal
import sqlite3
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import httpx
import pytest
import uvicorn
from fastapi.testclient import TestClient

from vouch_server import seats
from vouch_server.app import create_app
from vouch_server.context import Context
from vouch_server.db import insert, one
from vouch_server.platform import logs
from vouch_server.settings import BadSetup, Settings


def test_readiness_checks_columns_and_shutdown(client: TestClient, ctx: Context) -> None:
    assert client.get("/readyz").status_code == 200
    with ctx.db.tx() as c:
        c.execute("ALTER TABLE model_calls RENAME COLUMN duration TO old_duration")
    response = client.get("/readyz")
    assert response.status_code == 503 and response.headers["content-type"] == "application/problem+json"
    assert response.json()["checks"] == {"database": True, "settings": True, "schema": False, "serving": True}
    assert "duration" not in response.text
    ctx.shutting_down = True
    assert not client.get("/readyz").json()["checks"]["serving"]
    assert client.get("/healthz").status_code == 200


def test_server_refuses_missing_key_at_start(ctx: Context) -> None:
    settings = replace(ctx.settings, db_path=":memory:", secret_key="")
    with pytest.raises(BadSetup, match="VOUCH_SECRET_KEY"), TestClient(create_app(settings)):
        pytest.fail("started without a vault key")


def test_sigterm_drains_requests_and_closes_database(tmp_path: Path) -> None:
    path = tmp_path / "server.log"
    app = create_app(Settings(db_path=":memory:", secret_key=secrets.token_urlsafe(), log_file=str(path)))
    ctx = app.state.ctx
    started = asyncio.Event()
    finish = asyncio.Event()

    @app.get("/v1/in-progress")
    async def slow() -> int:
        started.set()
        await finish.wait()
        with ctx.db.tx() as c:
            return c.execute("SELECT 1").fetchone()[0]

    async def exercise() -> None:
        config = uvicorn.Config(app, log_config=None, timeout_graceful_shutdown=1)
        server = uvicorn.Server(config)
        running = asyncio.create_task(server.serve(sockets=[]))
        while not server.started:
            await asyncio.sleep(0.01)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            # ASGITransport bypasses the network protocol that normally tracks these tasks for Uvicorn.
            request = asyncio.create_task(client.get("/v1/in-progress"))
            hung = asyncio.create_task(asyncio.sleep(30))
            for task in (request, hung):
                server.server_state.tasks.add(task)
                task.add_done_callback(server.server_state.tasks.discard)
            await started.wait()
            signal.raise_signal(signal.SIGTERM)
            assert ctx.shutting_down and server.should_exit
            assert (await client.get("/healthz")).status_code == 200
            assert (await client.get("/readyz")).status_code == 503
            refused = await client.post("/v1/jobs/claim", headers={"X-Request-ID": "drain"})
            assert refused.status_code == 503 and refused.headers["retry-after"] == "1"
            assert refused.json()["request_id"] == refused.headers["x-request-id"] == "drain"
            assert refused.json()["code"] == "SHUTTING_DOWN"
            finish.set()
            assert (await request).json() == 1
            await running
            assert hung.cancelled()

    # Uvicorn replays the signal to the previous handler after a successful shutdown.
    previous = signal.signal(signal.SIGTERM, signal.SIG_IGN)
    try:
        asyncio.run(asyncio.wait_for(exercise(), timeout=5))
        with pytest.raises(sqlite3.ProgrammingError), ctx.db.tx():
            pytest.fail("database still open")
        names = [json.loads(line)["event"] for line in path.read_text().splitlines()]
        assert names.index("uvicorn_shutdown_timeout") < names.index("database_closed") < names.index("uvicorn_stopped")
    finally:
        signal.signal(signal.SIGTERM, previous)
        logs.configure("info")


def test_restart_preserves_active_claim_and_sweeps_expired_one(
    tmp_path: Path, clock: Callable[[], float], advance: Callable[[float], None]
) -> None:
    settings = Settings(db_path=str(tmp_path / "restart.db"), secret_key=secrets.token_urlsafe())
    app = create_app(settings, clock)
    ctx = app.state.ctx
    with TestClient(app), ctx.db.tx() as c:
        insert(c, "owners", id="o", name="test", name_skeleton="test", token_hash="", verified=1, created_at=ctx.now())
        insert(
            c,
            "agents",
            id="ag_1",
            owner_id="o",
            name="test/agent",
            kind="single",
            hosting="self",
            permissions='["job.accept"]',
            public_key="",
            created_at=ctx.now(),
        )
        insert(c, "skills", agent_id="ag_1", skill="trip.plan", good=1, bad=3)
        agent = one(c, "SELECT * FROM agents WHERE id='ag_1'")
        assert agent
        work = seats.claim(c, ctx, agent)
        assert work
    advance(1)
    resumed = create_app(settings, clock)
    with TestClient(resumed), resumed.state.ctx.db.tx() as c:
        assert seats.claim(c, resumed.state.ctx, agent) == work
        assert c.execute("SELECT COUNT(*) FROM assignments").fetchone()[0] == 1
    advance(settings.job.assignment_seconds)
    expired = create_app(settings, clock)
    with TestClient(expired), expired.state.ctx.db.tx() as c:
        assert one(c, "SELECT status FROM assignments WHERE id=?", work["assignment_id"]) == {"status": "timed_out"}
        assert one(c, "SELECT state FROM jobs WHERE id=?", work["job_id"]) == {"state": "FAILED"}
