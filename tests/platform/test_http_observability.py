import json
import logging
import secrets
import sqlite3
from collections.abc import Iterator
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.responses import PlainTextResponse
from fastapi.testclient import TestClient

from vouch_server.api.app import create_app
from vouch_server.core import events
from vouch_server.core.context import Context
from vouch_server.core.settings import Settings
from vouch_server.platform import logs, middleware


@pytest.fixture(autouse=True)
def logging_level() -> Iterator[None]:
    logs.configure("info")
    yield
    logs.configure("info")


def test_access_log_uses_template_and_actual_duration(
    app: FastAPI, client: TestClient, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    @app.get("/v1/test/{job_id}")
    def read(job_id: str) -> None:
        logs.bind(agent_id="ag_4")
        if job_id == "job_3":
            raise sqlite3.OperationalError("SELECT * FROM private /path/to/db")

    times = iter([1.0, 2.0, 3.0, 4.001, 6.0, 8.0, 9.0, 9.25, 11.0, 11.1])
    monkeypatch.setattr(middleware, "perf_counter", lambda: next(times))
    for job_id in ("job_1", "job_2", "job_3", "private-name"):
        response = client.get(f"/v1/test/{job_id}?q=private", headers={"X-Request-ID": "probe.01"})
        assert response.headers["x-request-id"] == "probe.01"
        assert "private" not in response.text
    client.get("/unknown/private")
    output = capsys.readouterr().out
    assert "private" not in output and "SELECT" not in output and "/path/to/db" not in output
    rows = [json.loads(line) for line in output.splitlines()]
    access = [r for r in rows if r["event"] == "http_request"]
    assert [r["level"] for r in access] == ["info", "warning", "error", "info", "info"]
    assert [r["status"] for r in access] == [200, 200, 500, 200, 404]
    assert access[-1]["route"] == "unmatched"
    assert access[1]["duration_ms"] == 1001 and access[1]["job_id"] == "job_2"
    for row in access[:4]:
        assert row["route"] == "/v1/test/{job_id}" and row["method"] == "GET"
        assert row["request_id"] == "probe.01" and row["agent_id"] == "ag_4"
        assert datetime.fromisoformat(row["ts"]).tzinfo == UTC


def test_probe_logging(client: TestClient, ctx: Context, capsys: pytest.CaptureFixture[str]) -> None:
    ctx.db.close()
    for level in ("info", "debug"):
        logs.configure(level)
        assert client.get("/healthz").status_code == 200
        assert client.get("/readyz").status_code == 503
        rows = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
        assert [row["level"] for row in rows] == (["debug", "debug"] if level == "debug" else [])


def test_safe_request_id_on_audit_and_errors(client: TestClient, ctx: Context) -> None:
    rid = "1f3ce449-1820-4834-92b9-3116f6361b47"
    headers = {"X-Request-ID": rid}
    assert client.post("/v1/auth/demo", headers=headers).headers["x-request-id"] == rid
    with ctx.db.tx() as c:
        data = c.execute("SELECT data FROM events WHERE type='SIGNED_IN'").fetchone()[0]
        assert json.loads(data)["request_id"] == rid and events.chain_is_intact(c)
    error = client.post("/v1/auth/signup", json={"/private/secret": "hidden"}, headers=headers)
    assert error.status_code == 422 and "private" not in error.text
    assert error.headers["x-request-id"] == error.json()["request_id"] == rid
    assert logs.request_id() is None
    for bad in ("", "q" * 65, "contains spaces", "private?x=1", "sk-or-fake", "vouch_owner_fake", "x\ny"):
        error = client.get("/v1/missing", headers={"X-Request-ID": bad})
        assert error.headers["x-request-id"].startswith("req_")
        assert error.json()["request_id"] == error.headers["x-request-id"]
    repeated = client.get("/v1/missing", headers=[("X-Request-ID", "one"), ("X-Request-ID", "two")])
    assert repeated.headers["x-request-id"].startswith("req_")


def test_auth_retry_and_security_headers(client: TestClient, app: FastAPI, ctx: Context) -> None:
    @app.get("/v1/limited")
    def limited() -> None:
        raise HTTPException(429, "/private/secret", headers={"Retry-After": "17"})

    assert client.get("/v1/auth/me").headers["www-authenticate"]
    assert "strict-transport-security" not in client.get("/healthz").headers
    for _ in range(6):
        result = client.post("/v1/auth/signin", json={"email": "test@example.com", "password": secrets.token_urlsafe()})
    assert result.status_code == 429 and result.headers["retry-after"] == "60"
    limited_response = client.get("/v1/limited")
    assert limited_response.headers["retry-after"] == "17" and "private" not in limited_response.text
    ctx.settings = replace(ctx.settings, local_demo=False)
    assert client.get("/v1/auth/me").headers["strict-transport-security"] == "max-age=31536000"


def test_static_export_does_not_shadow_api(tmp_path: Path) -> None:
    (tmp_path / "index.html").write_text("hello" * 500)
    (tmp_path / "404.html").write_text("web page")
    static = tmp_path / "_next" / "static" / "chunks"
    static.mkdir(parents=True)
    (static / "main-abc12345.js").write_text("var x = 1;\n" * 500)
    app = create_app(Settings(db_path=":memory:", web_dir=str(tmp_path), secret_key=secrets.token_urlsafe()))
    with TestClient(app) as client:
        for method, path, status in (
            ("GET", "/v1/not-a-route", 404),
            ("POST", "/v1/no-such-page", 404),
            ("GET", "/v1", 404),
            ("POST", "/v1/auth/me", 405),
            ("POST", "/metrics", 405),
        ):
            error = client.request(method, path)
            assert error.status_code == status
            assert error.headers["content-type"] == "application/problem+json"
            assert error.json()["request_id"] == error.headers["x-request-id"]
            if status == 405:
                assert "GET" in error.headers["allow"]
        html = client.get("/")
        assert html.headers["cache-control"] == "no-cache" and html.headers["content-encoding"] == "gzip"
        path = "/_next/static/chunks/main-abc12345.js"
        js = client.get(path)
        assert js.headers["cache-control"] == "public, max-age=31536000, immutable"
        assert js.headers["content-encoding"] == "gzip" and "Accept-Encoding" in js.headers["vary"]
        assert client.get(path, headers={"If-None-Match": js.headers["etag"]}).status_code == 304


def test_gzip_size_and_negotiation(client: TestClient, app: FastAPI) -> None:
    @app.get("/v1/size/{n}")
    async def size(n: int) -> PlainTextResponse:
        return PlainTextResponse("x" * n)

    assert "content-encoding" not in client.get("/v1/size/1024").headers
    assert client.get("/v1/size/1025").headers["content-encoding"] == "gzip"
    assert "content-encoding" not in client.get("/v1/size/2048", headers={"Accept-Encoding": "identity"}).headers


def test_tricky_secrets_and_uvicorn(capsys: pytest.CaptureFixture[str]) -> None:
    logs.log(
        "example",
        reason="ok\nnext",
        nested=[{"X_API_KEY": "private", "credentials": "private", "signature": "private"}],
        values=[
            "Basic private",
            "bEaReR\tprivate",
            "ＡＰＩ Key: private",
            "sk-\u200bprivate",
            "x%40private",
            "vouch_owner_private",
            '"password": "private"',
            "eyJ" + "private" * 8,
        ],
    )
    logging.getLogger("uvicorn.access").info("GET /private?x=hidden")
    try:
        raise RuntimeError("private")
    except RuntimeError:
        logging.getLogger("uvicorn.error").exception("GET /private?token=hidden")
    output = capsys.readouterr().out
    assert all(word not in output for word in ("private", "hidden", "Traceback"))
    first, second = [json.loads(line) for line in output.splitlines()]
    assert first["reason"] == "ok\nnext" and second["level"] == "error"
    assert "request_id" in second and second["event"] == "uvicorn"


def test_file_rotation(tmp_path: Path) -> None:
    path = tmp_path / "events.log"
    logs.configure("info", str(path), max_bytes=260, backups=2)
    for i in range(16):
        logs.log("saved", index=i, detail="Bearer private")
    logs.flush()
    assert {p.name for p in tmp_path.iterdir()} == {"events.log", "events.log.1", "events.log.2"}
    for p in tmp_path.iterdir():
        assert "private" not in p.read_text()
        assert all(json.loads(line)["event"] == "saved" for line in p.read_text().splitlines())
    assert json.loads(path.read_text().splitlines()[-1])["index"] == 15
