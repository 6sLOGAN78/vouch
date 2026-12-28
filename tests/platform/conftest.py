from collections.abc import Callable, Iterator

import pytest
from cryptography.fernet import Fernet
from fastapi import FastAPI
from fastapi.testclient import TestClient

from vouch_server.api import platform as routes
from vouch_server.core import errors
from vouch_server.core.context import Context
from vouch_server.core.db import Database, insert
from vouch_server.core.settings import Settings
from vouch_server.platform import metrics, middleware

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
def app_agents(ctx: Context) -> None:
    """Approvals must reference registered agents, even in isolated gateway tests."""
    with ctx.db.tx() as c:
        insert(c, "owners", id="o", name="owner", name_skeleton="owner", token_hash="", created_at=ctx.now())
        for agent in ("ag", "ag2"):
            insert(
                c,
                "agents",
                id=agent,
                owner_id="o",
                name=f"owner/{agent}",
                kind="single",
                hosting="self",
                public_key="",
                permissions='["apps.read","apps.propose"]',
                created_at=ctx.now(),
            )


@pytest.fixture
def app(ctx: Context) -> FastAPI:
    app = FastAPI()
    app.state.ctx = ctx
    errors.install(app)
    middleware.install(app)
    app.include_router(routes.router)
    return app


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(
        app,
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
