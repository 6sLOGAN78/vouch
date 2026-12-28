import json
from collections.abc import Callable

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi import FastAPI
from fastapi.testclient import TestClient

from vouch_server.agents import identity
from vouch_server.api import agents as routes_agents
from vouch_server.api.app import tidy
from vouch_server.core.context import Context
from vouch_server.core.db import insert
from vouch_server.platform import metrics, notifications
from vouch_server.trust import score as trust


def _agent(ctx: Context) -> Ed25519PrivateKey:
    key = Ed25519PrivateKey.generate()
    with ctx.db.tx() as c:
        insert(c, "owners", id="o", name="test", name_skeleton="test", token_hash="", verified=1, created_at=ctx.now())
        insert(
            c,
            "agents",
            id="ag_1",
            owner_id="o",
            name="test/agent",
            kind="single",
            hosting="self",
            permissions="[]",
            public_key=key.public_key().public_bytes_raw().hex(),
            last_seen=ctx.now(),
            created_at=ctx.now(),
        )
        insert(c, "skills", agent_id="ag_1", skill="trip.plan", level=1, good=9, bad=1)
    return key


def _admin(ctx: Context) -> None:
    with ctx.db.tx() as c:
        insert(c, "users", id="a", email="a@example.com", role="admin", created_at=ctx.now())


def _alerts(ctx: Context) -> set[str]:
    return {a["title"] for a in metrics.snapshot(ctx)["alerts"]}


def _charge(ctx: Context, cost: float, name: str) -> None:
    with ctx.db.tx() as c:
        insert(
            c,
            "model_calls",
            id=name,
            model="unbounded-model-name",
            ts=ctx.now(),
            tokens_in=20,
            tokens_out=5,
            cost=cost,
            duration=0.5,
            status="ok",
        )


def test_metrics_access_is_based_on_peer_or_admin(app: FastAPI, client: TestClient, ctx: Context) -> None:
    assert client.get("/metrics").status_code == 200
    with TestClient(app, client=("::1", 1)) as local:
        assert local.get("/metrics").status_code == 200
    with TestClient(app, client=("192.0.2.5", 1), base_url="https://localhost") as remote:
        spoof = {"X-Forwarded-For": "127.0.0.1", "Host": "localhost"}
        assert remote.get("/metrics", headers=spoof).status_code == 401
        remote.headers.update({"Origin": ctx.settings.allowed_origins[0]})
        account = remote.post("/v1/auth/signup", json={"email": "me@example.com", "password": "example-only"})
        assert account.status_code == 200
        assert remote.get("/metrics").status_code == 403
        with ctx.db.tx() as c:
            c.execute("UPDATE users SET role='admin' WHERE id=?", (account.json()["id"],))
        assert remote.get("/metrics").status_code == 200


def test_bounded_metrics(client: TestClient, ctx: Context, advance: Callable[[float], None]) -> None:
    _agent(ctx)
    _admin(ctx)
    _charge(ctx, 0.08, "call")
    with ctx.db.tx() as c:
        insert(
            c, "jobs", id="j", requester_id="a", type="trip", input="{}", state="WORKING", created_at=0, updated_at=0
        )
    for i in range(3):
        client.post(f"/v1/approvals/private{i}/allow?data=private", headers={"X-Request-ID": f"private{i}"})
    metrics.count("checks_passed", 7)
    metrics.count("false_alarms", 2)
    metrics.count("bad_signatures", 3)
    metrics.request("/v1/test", 503, 2000)
    response = client.get("/metrics")
    assert response.headers["content-type"] == "text/plain; version=0.0.4; charset=utf-8"
    assert response.headers["cache-control"] == "no-store"
    body = response.text
    assert body.endswith("\n") and "private" not in body and "unbounded-model-name" not in body
    labels = 'route="/v1/approvals/{approval_id}/allow",status_class="4xx"'
    assert f"vouch_http_requests_total{{{labels}}} 3\n" in body
    name = "vouch_http_request_duration_seconds"
    assert f"# TYPE {name} histogram" in body
    assert f'{name}_bucket{{{labels},le="+Inf"}} 3\n' in body and f"{name}_count{{{labels}}} 3\n" in body
    failed = 'route="/v1/test",status_class="5xx"'
    assert f'{name}_bucket{{{failed},le="1"}} 0\n' in body
    assert f'{name}_bucket{{{failed},le="2.5"}} 1\n' in body and f"{name}_sum{{{failed}}} 2.0\n" in body
    assert 'vouch_jobs{state="WORKING"} 1\n' in body and 'vouch_jobs{state="STOPPED"} 0\n' in body
    assert "vouch_model_calls_total 1\n" in body and "vouch_model_cost_usd_total 0.08\n" in body
    assert 'vouch_model_tokens_total{direction="in"} 20\n' in body
    assert 'vouch_model_tokens_total{direction="out"} 5\n' in body
    assert 'vouch_trust_checks_total{result="checks_passed"} 7\n' in body
    assert 'vouch_trust_checks_total{result="false_alarms"} 2\n' in body
    assert 'vouch_security_refusals_total{reason="bad_signatures"} 3\n' in body
    assert "vouch_agents_online 1\n" in body and "vouch_build_info{version=" in body
    advance(86400)
    later = client.get("/metrics").text
    assert "vouch_agents_online 0\n" in later and "vouch_model_calls_total 1\n" in later
    assert metrics.snapshot(ctx)["models"]["calls"] == 0


def test_request_rate_window_and_admin_notification(ctx: Context, advance: Callable[[float], None]) -> None:
    _admin(ctx)
    for n in range(20):
        metrics.observe("request_ms", 1, error=n == 0)
    assert not _alerts(ctx)
    metrics.request("/v1/test", 500, 1)
    tidy(ctx)
    with ctx.db.tx() as c:
        assert notifications.inbox(c, "a")["unread"] == 1
    advance(299)
    assert _alerts(ctx) == {"Request failures"}
    advance(1)
    assert not _alerts(ctx)
    metrics.request("/v1/test", 500, 1)
    assert _alerts(ctx) == {"Request failures"}
    with ctx.db.tx() as c:
        assert notifications.inbox(c, "a")["unread"] == 2


def test_stuck_job_after_deadline_then_human_wait(ctx: Context, advance: Callable[[float], None]) -> None:
    _admin(ctx)
    with ctx.db.tx() as c:
        insert(
            c,
            "jobs",
            id="j",
            type="trip",
            requester_id="a",
            state="WORKING",
            input="{}",
            updated_at=ctx.now(),
            created_at=ctx.now(),
        )
    advance(ctx.settings.job.assignment_seconds + 30)  # late work gets this long to be moved on
    assert not _alerts(ctx)
    advance(0.1)
    assert _alerts(ctx) == {"Stuck jobs"}
    with ctx.db.tx() as c:
        c.execute("UPDATE jobs SET state='AWAITING_HUMAN'")
    advance(300)
    assert not _alerts(ctx)


def test_spend_alerts_reset_at_utc_midnight(ctx: Context, advance: Callable[[float], None]) -> None:
    _charge(ctx, 0.15, "a")
    assert not _alerts(ctx)
    _charge(ctx, 0.01, "b")
    assert _alerts(ctx) == {"Model spending"}
    _charge(ctx, 0.04, "c")
    assert _alerts(ctx) == {"Daily cost limit reached"}
    advance(86400 - ctx.now() % 86400)
    assert not _alerts(ctx)


def test_real_signature_and_replay_refusals_expire(
    app: FastAPI, client: TestClient, ctx: Context, advance: Callable[[float], None]
) -> None:
    key = _agent(ctx)
    app.include_router(routes_agents.router)
    path = "/v1/jobs/claim"
    body = json.dumps({"agent_id": "ag_1", "ts": ctx.now(), "nonce": "fake-nonce-123456"}).encode()
    signature = key.sign(identity.signed_bytes("POST", path, body)).hex()
    headers = {"X-Vouch-Signature": signature}
    assert client.post(path, content=body, headers=headers).status_code == 200
    assert client.post(path, content=body, headers=headers).json()["code"] == "REPLAYED_NONCE"
    for _ in range(3):
        assert client.post(path, content=body + b" ", headers=headers).json()["code"] == "BAD_SIGNATURE"
    title = "Access refused repeatedly"
    assert title not in _alerts(ctx)
    metrics.count("app_requests_refused")
    assert title in _alerts(ctx)
    assert metrics.snapshot(ctx)["security"] == {
        "bad_signatures": 3,
        "replays": 1,
        "app_requests_refused": 1,
        "sign_in_failures": 0,
    }
    advance(60)
    assert title not in _alerts(ctx)


def test_loss_of_trust_before_first_snapshot_expires_once(ctx: Context, advance: Callable[[float], None]) -> None:
    _agent(ctx)
    _admin(ctx)
    now = ctx.now()
    with ctx.db.tx() as c:
        insert(
            c, "jobs", id="j", requester_id="a", type="trip", input="{}", state="DONE", created_at=now, updated_at=now
        )
        trust.score(
            c,
            ctx.now(),
            ctx.settings.trust,
            agent_id="ag_1",
            skill="trip.plan",
            result=trust.Result(0, 4),
            job_id="j",
            requester_id="a",
            is_test=True,
        )
    advance(30)
    assert _alerts(ctx) == {"Trust lost"}
    advance(269)
    assert _alerts(ctx) == {"Trust lost"}
    advance(1)
    assert not _alerts(ctx)
