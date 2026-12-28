from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

from vouch_server.core.context import Context
from vouch_server.core.db import insert
from vouch_server.platform import metrics, notifications


def test_alerts(ctx: Context, advance: Callable[[float], None]) -> None:
    with ctx.db.tx() as c:
        insert(c, "users", id="a", email="a@example.com", role="admin", created_at=ctx.now())
        insert(
            c,
            "jobs",
            id="j",
            requester_id="a",
            type="trip",
            input="{}",
            state="WORKING",
            created_at=ctx.now(),
            updated_at=ctx.now() - 130,
        )
        for i in range(2):
            insert(
                c,
                "model_calls",
                id=str(i),
                model="test",
                ts=ctx.now() - i * 86400,
                tokens_in=55,
                tokens_out=33,
                cost=0.19,
                duration=0.2,
                status="failed",
            )
        notifications.notify(c, ctx.now(), "a", "update", "Work finished.", "/", "done")
        notifications.notify(c, ctx.now(), "a", "update", "Work finished.", "/", "done")
    for i in range(20):
        metrics.observe("request_ms", i + 1, error=i == 0)
    first = metrics.snapshot(ctx)
    assert first["requests"]["p95_ms"] == 19 and first["requests"]["p50_ms"] == 10
    assert first["models"]["failures"] == 1 and first["models"]["cost_usd"] == 0.19
    assert first["models"]["by_model"][0]["p95_ms"] == 200
    assert first["jobs"]["stuck"] == 1 and len(first["alerts"]) == 2
    metrics.observe("request_ms", 100, error=True)
    metrics.count("bad_signatures", 5)
    metrics.count("trust_lost")
    for _ in range(2):
        assert len(metrics.snapshot(ctx)["alerts"]) == 5
    with ctx.db.tx() as c:
        inbox = notifications.inbox(c, "a")
        assert inbox["unread"] == 6 and inbox["notifications"][-1]["type"] == "update"
        c.execute("UPDATE jobs SET state='AWAITING_HUMAN'")
        c.execute("UPDATE model_calls SET cost=.2")
    advance(301)
    last = metrics.snapshot(ctx)
    assert last["requests"]["total"] == 21 and last["requests"]["error_rate"] == 0
    assert len(last["alerts"]) == 1 and last["alerts"][0]["level"] == "critical"


def test_concurrent_metrics(ctx: Context) -> None:
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(metrics.count, ["checks_passed"] * 200))
    assert metrics.snapshot(ctx)["agents"]["checks_passed"] == 200


def test_budget_boundary_and_audit(ctx: Context) -> None:
    from vouch_server.core import events

    with ctx.db.tx() as c:
        insert(
            c,
            "model_calls",
            id="one",
            model="example",
            ts=ctx.now(),
            tokens_in=1,
            tokens_out=1,
            cost=0.16,
            duration=0.1,
            status="ok",
        )
        events.record(c, ctx.now(), "TEST", "u")
    result = metrics.snapshot(ctx)
    assert result["audit_chain_ok"] and result["alerts"][0]["level"] == "warning"
    with ctx.db.tx() as c:
        c.execute("UPDATE events SET actor='changed'")
    assert not metrics.snapshot(ctx)["audit_chain_ok"]
