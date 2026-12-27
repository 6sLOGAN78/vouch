import asyncio
from collections.abc import Callable, Iterator

import pytest
from cryptography.fernet import Fernet
from fastapi import FastAPI
from fastapi.testclient import TestClient

from vouch_server import errors
from vouch_server.context import Context
from vouch_server.db import Database
from vouch_server.platform import metrics, middleware, routes
from vouch_server.settings import Settings

ORIGIN = "http://127.0.0.1:8000"


class Clock:
    now = 1800000000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def advance(clock: Clock) -> Callable[[float], None]:
    def tick(seconds: float) -> None:
        clock.now += seconds

    return tick


@pytest.fixture
def ctx(clock: Clock) -> Iterator[Context]:
    settings = Settings(local_demo=True, secret_key=Fernet.generate_key().decode()).check()
    db = Database(":memory:")
    yield Context(settings, db, clock)
    db.close()


@pytest.fixture
def app(ctx: Context) -> FastAPI:
    app = FastAPI()
    app.state.ctx = ctx
    errors.install(app)
    middleware.install(app)
    app.include_router(routes.router)
    return app


def _test_loop() -> asyncio.AbstractEventLoop:
    # Restricted runners block asyncio's socket-pair wakeups from TestClient worker threads.
    loop = asyncio.new_event_loop()

    def poll() -> None:
        loop.call_later(0.003, poll)

    poll()
    return loop


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(
        app,
        backend_options={"loop_factory": _test_loop},
        base_url=ORIGIN,
        client=("127.0.0.1", 1234),
        headers={"Origin": ORIGIN},
    ) as browser:
        yield browser


@pytest.fixture(autouse=True)
def history(clock: Clock, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(metrics, "_history", metrics.History())
    token = metrics.clock.set(clock)
    yield
    metrics.clock.reset(token)
