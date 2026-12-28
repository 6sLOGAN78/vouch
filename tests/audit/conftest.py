"""Shared fixtures for independent audit reproduction tests."""

from __future__ import annotations

import itertools
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from vouch_server.api.app import create_app
from vouch_server.core.context import Context
from vouch_server.core.settings import Settings

ORIGIN = "http://127.0.0.1:8000"


class Clock:
    now = 1_798_700_000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def web(clock: Clock, tmp_path: Path) -> Iterator[TestClient]:
    settings = Settings(
        db_path=":memory:",
        seed="test",
        local_demo=True,
        secret_key=Fernet.generate_key().decode(),
        hosted_dir=str(tmp_path / "hosted"),
    )
    with TestClient(create_app(settings, clock), base_url=ORIGIN, headers={"Origin": ORIGIN}) as client:
        yield client


@pytest.fixture
def ctx(web: TestClient) -> Context:
    found: Context = web.app.state.ctx  # type: ignore[attr-defined]
    return found


@pytest.fixture
def sign_in(web: TestClient) -> Callable[..., TestClient]:
    seen = itertools.count(2)

    def make(name: str, *, admin: bool = False, verified: bool = True) -> TestClient:
        address = (f"127.0.0.{next(seen)}", 1234)
        person = TestClient(web.app, base_url=ORIGIN, headers={"Origin": ORIGIN}, client=address)
        body = {"email": f"{name}@example.com", "password": "a long test password"}
        person.post("/v1/auth/signup", json=body).raise_for_status()
        role = "admin" if admin else "user"
        with web.app.state.ctx.db.tx() as c:  # type: ignore[attr-defined]
            c.execute("UPDATE users SET role = ?, verified = ? WHERE email = ?", (role, int(verified), body["email"]))
        return person

    return make


def new_guest(web: TestClient, address: str = "127.0.10.2") -> TestClient:
    client = TestClient(web.app, base_url=ORIGIN, headers={"Origin": ORIGIN}, client=(address, 1234))
    client.post("/v1/auth/guest").raise_for_status()
    return client
