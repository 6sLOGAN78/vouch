import secrets
from collections.abc import Callable
from dataclasses import replace

import pytest
from argon2 import PasswordHasher
from fastapi import FastAPI, Request, Response

from vouch_server.accounts import service as accounts
from vouch_server.core.context import Context
from vouch_server.core.errors import VouchError


def request(app: FastAPI, host: str = "127.0.0.1", cookie: str = "") -> Request:
    return Request(
        {
            "type": "http",
            "app": app,
            "client": (host, 1000),
            "scheme": "http",
            "path": "/",
            "query_string": b"",
            "headers": [
                (b"origin", b"http://127.0.0.1:8000"),
                (b"host", b"localhost"),
                (b"cookie", cookie.encode()),
            ],
        }
    )


def test_account(app: FastAPI, ctx: Context, advance: Callable[[float], None]) -> None:
    response = Response()
    password = secrets.token_urlsafe()
    user = accounts.signup(request(app), response, "One@example.com", password)
    assert user.email == "one@example.com" and user.role == "user" and not user.verified
    cookie = response.headers["set-cookie"]
    assert "HttpOnly" in cookie and "SameSite=lax" in cookie and "Secure" not in cookie
    with ctx.db.tx() as c:
        hashed = c.execute("select password_hash from users").fetchone()[0]
        assert hashed.startswith("$argon2id$") and PasswordHasher().verify(hashed, password)
        assert c.execute("select token_hash from sessions").fetchone()[0] not in cookie
    old = request(app, cookie=cookie)
    assert accounts.current_user(old) == user
    response = Response()
    assert accounts.signin(old, response, user.email, password) == user
    with pytest.raises(VouchError, match="NOT_SIGNED_IN"):
        accounts.current_user(old)
    new = request(app, cookie=response.headers["set-cookie"])
    advance(1800)
    with pytest.raises(VouchError, match="NOT_SIGNED_IN"):
        accounts.current_user(new)


def test_demo_and_expiry(app: FastAPI, ctx: Context, advance: Callable[[float], None]) -> None:
    with pytest.raises(VouchError, match="DEMO_DISABLED"):
        accounts.demo(request(app, "192.0.2.1"), Response())
    response = Response()
    user = accounts.demo(request(app), response)
    browser = request(app, cookie=response.headers["set-cookie"])
    assert accounts.require_admin(browser) == user
    for _ in range(95):
        advance(900)
        assert accounts.current_user(browser) == user
    advance(900)
    with pytest.raises(VouchError, match="NOT_SIGNED_IN"):
        accounts.current_user(browser)
    ctx.settings = replace(ctx.settings, local_demo=False)
    with pytest.raises(VouchError, match="DEMO_DISABLED"):
        accounts.demo(request(app), Response())
    response = Response()
    accounts.signup(request(app), response, "two@example.com", secrets.token_urlsafe())
    assert "Secure" in response.headers["set-cookie"]


@pytest.mark.parametrize("same_email", [True, False])
def test_limits(app: FastAPI, advance: Callable[[float], None], same_email: bool) -> None:
    for i in range(6):
        host = f"192.0.2.{i if same_email else 1}"
        email = f"user{1 if same_email else i}@example.com"
        with pytest.raises(VouchError) as error:
            accounts.signin(request(app, host), Response(), email, secrets.token_urlsafe())
        assert error.value.status == (401 if i < 5 else 429)
    advance(60)
    with pytest.raises(VouchError, match="INVALID_CREDENTIALS"):
        accounts.signin(request(app, host), Response(), email, secrets.token_urlsafe())
