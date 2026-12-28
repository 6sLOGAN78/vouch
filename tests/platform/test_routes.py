import secrets
from collections.abc import Callable
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from vouch_server.apps import gateway
from vouch_server.core.context import Context
from vouch_server.core.db import insert

AUTH = "/v1/auth/"
CAL = "/v1/connections/calendar"
ACCESS = {"scopes": ["busy_times", "add_event"]}
BAD = {"Origin": "https://outside.example.com"}


def test_auth(client: TestClient, ctx: Context, capsys: pytest.CaptureFixture[str]) -> None:
    assert client.get(AUTH + "me").json()["code"] == "NOT_SIGNED_IN"
    creds = {"email": "alice@example.com", "password": secrets.token_urlsafe()}
    assert client.post(AUTH + "signup", json=creds, headers=BAD).status_code == 403
    user = client.post(AUTH + "signup", json=creds).json()
    assert user == {
        "email": creds["email"],
        "role": "user",
        "verified": False,
        "owner": None,
        "guest": False,
        "id": user["id"],
    }
    assert client.get(AUTH + "me").json() == user
    light = client.get("/v1/monitoring")
    assert light.status_code == 200 and "audit_chain_ok" not in light.json()
    cookie = client.cookies["vouch_session"]
    assert client.post(AUTH + "signout").status_code == 204
    assert client.get(AUTH + "me", headers={"Cookie": "vouch_session=" + cookie}).status_code == 401
    for email in ("alice@example.com", "bob@example.com"):
        failed = client.post(AUTH + "signin", json={"email": email, "password": secrets.token_urlsafe()})
        assert failed.status_code == 401 and failed.json()["title"] == "Invalid email or password"
    assert client.post(AUTH + "signin", json=creds).json() == user
    assert client.cookies["vouch_session"] != cookie
    logs = capsys.readouterr().out
    assert all(secret not in logs for secret in [cookie, *creds.values()])


@pytest.mark.usefixtures("app_agents")
def test_t16_isolation_and_origin(client: TestClient, ctx: Context, advance: Callable[[float], None]) -> None:
    alice = client.post(
        AUTH + "signup", json={"email": "alice@example.com", "password": secrets.token_urlsafe()}
    ).json()
    cookie = client.cookies["vouch_session"]
    assert client.post(CAL, json=ACCESS).json()["connected"]
    assert len(client.get("/v1/connections").json()["apps"]) == 13
    with ctx.db.tx() as c:
        insert(
            c,
            "jobs",
            id="j1",
            type="trip",
            requester_id=alice["id"],
            input="{}",
            created_at=ctx.now(),
            updated_at=ctx.now(),
            state="WORKING",
        )
    call = gateway.AgentCall(
        "j1", "ag", "Maker", "Family", "vouch", alice["id"], 1, ("apps.propose", "apps.read"), False
    )
    dates = {"start": "2027-01-12", "end": "2027-01-14"}
    approval = gateway.propose(ctx, call, "calendar", "add_event", {**dates, "title": "Jaipur trip"}, "Set aside time")[
        "approval_id"
    ]
    path = f"/v1/approvals/{approval}/allow"
    feed = client.get("/v1/notifications").json()
    note = feed["notifications"][0]
    assert note["needs_you"] and "Jaipur" not in note["message"]
    advance(1)
    assert client.post(path, headers=BAD).status_code == 403
    assert client.delete(CAL, headers=BAD).status_code == 403
    with ctx.db.tx() as c:
        assert c.execute("SELECT last_seen FROM sessions").fetchone()[0] == ctx.now() - 1
    assert client.post(path, json={"title": "changed"}).status_code == 422
    client.cookies.clear()
    client.post(
        AUTH + "signup", json={"email": "bob@example.com", "password": secrets.token_urlsafe()}
    ).raise_for_status()
    assert client.get("/v1/approvals?job_id=j1").status_code == 404
    assert client.get("/v1/approvals").json() == {"approvals": []}
    assert client.post(path).status_code == 404
    assert not any(a["connected"] for a in client.get("/v1/connections").json()["apps"])
    assert not client.delete(CAL).json()["connected"]
    assert note not in client.get("/v1/notifications").json()["notifications"]
    client.post("/v1/notifications/read", json={"ids": [note["id"]]}).raise_for_status()
    client.cookies.clear()
    client.cookies.set("vouch_session", cookie)
    assert client.get("/v1/notifications").json() == feed
    assert client.post("/v1/notifications/read", json={"ids": [note["id"]] * 2}).json() == {
        "unread": feed["unread"] - 1
    }
    pending = client.get("/v1/approvals?job_id=j1").json()["approvals"][0]
    assert pending["status"] == "pending"
    assert set(pending) == {
        "id",
        "job_id",
        "app",
        "app_name",
        "sandbox",
        "kind",
        "action",
        "title",
        "agent",
        "parameters",
        "why",
        "data_goes_to",
        "status",
        "created_at",
        "expires_at",
    }
    assert client.post(path).json()["status"] == "used"
    assert client.post(path).status_code == 409
    read = gateway.read(ctx, call, "calendar", "busy_times", dates)
    assert client.post(f"/v1/approvals/{read['approval_id']}/deny").json()["status"] == "denied"
    assert gateway.read(ctx, call, "calendar", "busy_times", dates) == {"status": "denied"}
    disconnected = client.delete(CAL).json()
    assert disconnected["used_by"] == [{"agent": "Maker", "action": "add_event", "ts": ctx.now()}]
    assert not disconnected["connected"]


def test_monitor(client: TestClient, ctx: Context) -> None:
    assert client.get("/healthz").json()["ok"]
    assert client.get("/readyz").json()["ok"]
    assert client.post(AUTH + "demo").json()["role"] == "admin"
    result = client.get("/v1/monitoring").json()
    assert result["requests"]["total"] == 3 and result["audit_chain_ok"]
    assert set(result) == {"requests", "jobs", "agents", "security", "models", "alerts", "audit_chain_ok"}
    ctx.settings = replace(ctx.settings, mode="wrong")
    assert client.get("/readyz").status_code == 503
    assert client.get("/healthz").status_code == 200


def test_missing_origin_and_bad_scope(client: TestClient, ctx: Context) -> None:
    client.post(AUTH + "demo").raise_for_status()
    assert client.post(CAL, json={"scopes": ["unknown"]}).status_code == 422
    del client.headers["Origin"]
    assert client.post(CAL, json=ACCESS).status_code == 403
    assert client.post(AUTH + "signout").status_code == 403
    assert client.get(AUTH + "me").status_code == 200
    with ctx.db.tx() as c:
        assert c.execute("SELECT COUNT(*) FROM connections").fetchone()[0] == 0


def test_readiness_reports_database_failure(ctx: Context, client: TestClient) -> None:
    ctx.db.close()
    response = client.get("/readyz")
    assert response.status_code == 503 and not response.json()["checks"]["database"]
    assert client.get("/healthz").json()["ok"]
