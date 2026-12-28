import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from vouch_server.core.errors import VouchError


def test_t20_errors(app: FastAPI, client: TestClient, capsys: pytest.CaptureFixture[str]) -> None:
    @app.get("/v1/problem")
    async def problem(kind: int) -> None:
        if kind:
            raise VouchError(403, "REFUSED", "No access")
        raise RuntimeError("/private/db secret_value")

    for path, status in [
        ("/missing", 404),
        ("/v1/problem", 422),
        ("/v1/problem?kind=1", 403),
        ("/v1/problem?kind=0", 500),
    ]:
        response = client.get(path)
        assert response.status_code == status
        assert response.headers["content-type"] == "application/problem+json"
        body = response.json()
        assert set(body) == {"status", "title", "detail", "request_id", "type", "code"}
        assert body["status"] == status and body["request_id"] == response.headers["x-request-id"]
        assert body["request_id"].startswith("req_")
        assert "private" not in response.text and "secret_value" not in response.text
    assert "secret_value" not in capsys.readouterr().out


def test_limit(app: FastAPI, client: TestClient) -> None:
    calls = []

    @app.post("/v1/test")
    async def size(request: Request) -> int:
        calls.append(request.state.request_id)
        return len(await request.body())

    payload = b"x" * 65536
    good = client.post("/v1/test", content=payload)
    assert good.json() == 65536
    assert good.headers["cache-control"] == "no-store"
    assert "frame-ancestors 'none'" in good.headers["content-security-policy"]
    for bad in [
        client.post("/v1/test", content=payload + b"x"),
        client.post("/v1/test", content=iter([payload, b"x"])),
    ]:
        assert bad.status_code == 413
        assert bad.json()["request_id"] == bad.headers["x-request-id"] != good.headers["x-request-id"]
    assert calls == [good.headers["x-request-id"]]


def test_multiple_asgi_frames(app: FastAPI) -> None:
    import asyncio

    from starlette.types import Message, Scope

    parts = iter([b"a" * 32768, b"b" * 32768, b"c"])
    response: list[Message] = []

    async def receive() -> Message:
        chunk = next(parts)
        return {"type": "http.request", "body": chunk, "more_body": chunk != b"c"}

    async def send(message: Message) -> None:
        response.append(message)

    scope: Scope = {
        "type": "http",
        "method": "POST",
        "path": "/v1/auth/demo",
        "query_string": b"",
        "headers": [(b"transfer-encoding", b"chunked")],
    }
    asyncio.run(app(scope, receive, send))
    assert response[0]["status"] == 413
    assert b"BODY_TOO_LARGE" in response[1]["body"]
