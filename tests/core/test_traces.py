from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest

from vouch_network import span, trace
from vouch_server.api.traces import detail, listing, save
from vouch_server.core.errors import VouchError


def test_isolation():
    def run(n):
        with trace() as spans, span("run", "work", count=n), span("model", "generate"):
            pass
        assert spans[1]["parent_id"] == spans[0]["id"]
        return spans[0]["facts"]["count"]

    with ThreadPoolExecutor(4) as pool:
        assert list(pool.map(run, range(30))) == list(range(30))


def test_trace(net, crew):
    jid = net.ask()
    net.run()
    with trace() as report, span("run", "run"), span("model", "ask") as m:
        m.update(status="recorded")
    seat = net.row("SELECT * FROM assignments WHERE job_id=? AND role='maker'", jid)

    def send(spans, role="maker"):
        with net.ctx.db.tx() as c:
            save(c, net.ctx, {"id": crew[role]}, jid, dict(assignment_id=seat["id"], revision=1, spans=spans))

    with pytest.raises(VouchError):
        send(report, "judge")
    for bad in [
        report * 31,
        [dict(report[0], name="a" * 81)],
        [dict(report[0], prompt="secret")],
        [dict(report[0], facts={"answer": "secret"})],
        report[1:],
    ]:
        with pytest.raises(VouchError):
            send(bad)
    send(report)
    with pytest.raises(VouchError):
        send(report)
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(ctx=net.ctx)))
    user = SimpleNamespace(id="u_asha", role="user")
    spans = detail(request, jid, user)["spans"]
    assert len([s for s in spans if s["kind"] == "check"]) == 5
    assert sum(s["source"] == "reported by the agent" for s in spans) == 2
    assert any(s["name"] == "waiting_for_person" for s in spans)
    assert "truth" not in str(spans) and "card" not in str(spans)
    assert len(listing(request, user)["runs"]) == 3
    user.id = "u_ravi"
    assert not listing(request, user)["runs"]
    with pytest.raises(VouchError):
        detail(request, jid, user)
    user.role = "admin"
    assert detail(request, jid, user)["spans"] == spans
    net.time += 601
    seat = net.row("SELECT * FROM assignments WHERE job_id=? AND role='judge'", jid)
    with pytest.raises(VouchError):
        send(report, "judge")


def test_trace_privacy_and_measured_usage(net, crew):
    from vouch_server.api.traces import tree
    from vouch_server.core.db import insert
    from vouch_server.trust.evaluation import scores

    with trace() as spans:
        with span("model", "ask", prompt="private words"):
            pass
        with span("step", "check") as s:
            s.update(arguments="private words")
    assert "private" not in str(spans)
    jid = net.ask()
    net.run()
    with net.ctx.db.tx() as c:
        for status in ("recorded", "ok"):
            insert(
                c,
                "model_calls",
                id=status,
                agent_id=crew["maker"],
                job_id=jid,
                model="example",
                ts=net.time,
                duration=0.1,
                tokens_in=9,
                tokens_out=3,
                cost=0.02,
                status=status,
            )
        metrics = scores(c, crew["maker"])[crew["maker"]]["trip.plan"]
        assert metrics["tokens"]["value"] == 12 and metrics["cost"]["value"] == 0.02
        measured = [s for s in tree(c, net.job(jid), net.time)["spans"] if s["kind"] == "model"]
    assert len(measured) == 2
    assert "cost" not in next(s for s in measured if s["status"] == "recorded")


def test_owner_only_and_cursor(net, crew):
    with net.ctx.db.tx() as c:
        c.execute("UPDATE owners SET user_id='u_ravi' WHERE name='hawk'")
    for _ in range(7):
        net.ask()
        net.run()
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(ctx=net.ctx)))
    user = SimpleNamespace(id="u_ravi", role="user")
    assert {r["agent_id"] for r in listing(request, user)["runs"]} == {crew["breaker"]}
    assert not listing(request, user, crew["maker"])["runs"]
    user.id = "u_asha"
    page = listing(request, user)
    assert len(page["runs"]) == 20
    assert len(listing(request, user, cursor=page["cursor"])["runs"]) == 1
