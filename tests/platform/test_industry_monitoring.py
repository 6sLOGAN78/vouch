import json
import secrets

import pytest

from vouch_server.core.db import insert
from vouch_server.core.settings import ROOT, BadSetup, load_settings
from vouch_server.platform import sentry


def test_live_spending_resets_at_utc_midnight(ctx, client, advance):
    with ctx.db.tx() as c:
        for status in ("ok", "recorded"):
            insert(
                c,
                "model_calls",
                id=status,
                ts=ctx.now(),
                model="example",
                tokens_in=1,
                tokens_out=2,
                duration=1,
                cost=0.17,
                status=status,
            )
    body = client.get("/metrics").text
    assert "vouch_model_daily_cost_usd 0.17\n" in body
    assert f"vouch_model_daily_limit_usd {ctx.settings.model.daily_cost_limit_usd}\n" in body
    advance(86400 - ctx.now() % 86400)
    assert "vouch_model_daily_cost_usd 0.0\n" in client.get("/metrics").text


def test_files_match_the_server_and_each_other(client):
    folder = ROOT / "deploy/monitoring"
    metrics = client.get("/metrics").text
    rules = (folder / "alerts.yml").read_text()
    assert rules.count("- alert:") == 4
    assert all(name in rules for name in ("up{", " > 0.05", 'state="FAILED"', "0.8 *"))
    assert "127.0.0.1:8000" in (folder / "prometheus.yml").read_text()
    dashboard = json.loads((folder / "dashboards/vouch.json").read_text())
    sources = (folder / "provisioning/datasources/vouch.yml").read_text()
    for panel in dashboard["panels"]:
        assert panel["datasource"]["uid"] in sources
    for name in (
        "vouch_model_daily_cost_usd",
        "vouch_model_daily_limit_usd",
        "vouch_http_requests_total",
        "vouch_jobs",
    ):
        assert name in metrics and name in rules and name in str(dashboard)
    collector = (folder / "config.alloy").read_text()
    assert "web-server.log" in collector and "drop_malformed = true" in collector and "stage.output" in collector
    assert "http://loki:3100/loki/api/v1/push" in collector


def test_sentry_rebuilds_the_event_and_cannot_break_the_handler(client, app, monkeypatch):
    assert not load_settings(env={}).sentry_dsn
    unsafe = dict(
        event_id="a" * 32,
        timestamp=1,
        request={"body": "private"},
        tags={"category": "private"},
        exception="private",
        breadcrumbs=["private"],
        user={"email": "private"},
        contexts={"trace": "private"},
    )
    assert "private" not in str(sentry.scrub(unsafe, {}))
    pytest.importorskip("sentry_sdk")
    dsn = f"https://{secrets.token_hex(16)}@example.invalid/123"
    assert dsn not in repr(load_settings(env={"SENTRY_DSN": dsn}))
    with pytest.raises(BadSetup, match="SENTRY_DSN"):
        sentry.client("bad")
    captured = []
    app.state.sentry = sentry.client(dsn)
    assert not app.state.sentry.integrations
    monkeypatch.setattr(app.state.sentry.transport, "capture_envelope", captured.append)

    @app.get("/explode")
    def explode():
        raise RuntimeError("private@example.com")

    assert client.get("/missing").status_code == 404 and not captured
    assert client.get("/explode?private=yes", headers={"Authorization": "private"}).status_code == 500
    event = captured[0].get_event()
    assert "RuntimeError" in event["message"]
    assert set(event) == {"level", "timestamp", "event_id", "platform", "message"}
    assert "private" not in str(event)
    monkeypatch.setattr(app.state.sentry, "capture_event", lambda _: 1 / 0)
    assert client.get("/explode").status_code == 500
    app.state.sentry.close()
