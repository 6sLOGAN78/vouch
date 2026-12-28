import json
import secrets
from types import SimpleNamespace

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from examples.hiring import question, reply, research, work
from tests.scripted import honest_breaker, honest_judge
from vouch_network import Apps, Job
from vouch_network.client import signed_bytes
from vouch_server.api import views
from vouch_server.api.agents import Signed, find, hire, poll, read_app, result
from vouch_server.api.traces import submit
from vouch_server.core.errors import VouchError
from vouch_server.jobs import seats
from vouch_server.jobs import service as jobs
from vouch_server.jobs.types import task


@pytest.fixture
def team(net):
    maker = net.agent("one", "maker", "work.do", lambda _: None, good=99)
    net.agent("one", "sibling", "work.do", lambda _: None, good=98)
    net.agent("new", "learner", "work.do", lambda _: None, level=0)
    helper = net.agent("two", "research", "work.do", lambda _: None)
    net.agent("three", "check", "work.break", lambda j: honest_breaker(j["cards"]))
    net.agent("four", "judge", "work.judge", lambda j: honest_judge(j["cards"]))
    brief = task.Brief(ask="Compare prices", needs=["Tea price"], material="Tea costs 20. Other private details.")
    with net.ctx.db.tx() as c:
        jid = jobs.create(c, net.ctx, "u_asha", brief, type_="task")["id"]
    return maker, helper, jid


def claim(net, aid):
    agent = net.row("SELECT * FROM agents WHERE id=?", aid)
    with net.ctx.db.tx() as c:
        return seats.claim(c, net.ctx, agent)


def sender(net, aid, jid, assignment):
    key = Ed25519PrivateKey.generate()
    with net.ctx.db.tx() as c:
        c.execute("UPDATE agents SET public_key=? WHERE id=?", (key.public_key().public_bytes_raw().hex(), aid))
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(ctx=net.ctx)))

    def send(name, body):
        path = f"/v1/jobs/{jid}/{name}" if name != "find" else "/v1/agents/find"
        message = dict(agent_id=aid, nonce=secrets.token_hex(16), ts=net.time, **body)
        if name != "find":
            message.update(assignment_id=assignment["assignment_id"], job_id=jid, revision=1)
        raw = json.dumps(message).encode()
        sent = Signed(path, raw, key.sign(signed_bytes("POST", path, raw)).hex())
        if name == "find":
            return find(request, sent)
        return {"helpers": hire, "helpers/result": poll, "apps/read": read_app, "result": result, "trace": submit}[
            name
        ](request, jid, sent)

    return send


def as_job(jid, w, send):
    return Job(jid, w["assignment_id"], 1, "work.do", w["permissions"], w["expires_at"], w["input"], Apps([], send))


def test_signed_hiring(net, team):
    maker, helper, jid = team
    first = claim(net, maker)
    before = net.trust(helper, "work.do")
    send = sender(net, maker, jid, first)
    assert [x["id"] for x in send("find", dict(skill="work.do", field="research", limit=1))["agents"]] == [helper]
    with pytest.raises(VouchError):
        send("find", dict(skill="work.do", field="research", limit=11))

    def turn(name, body):
        if name == "helpers/result":
            h = claim(net, helper)
            assert h["permissions"] == ["input.public", "job.accept"]
            assert "private" not in str(h["input"]) and h["input"]["apps"] == []
            respond = sender(net, helper, jid, h)
            with pytest.raises(VouchError):
                respond("helpers", question)
            with pytest.raises(VouchError):
                respond("apps/read", dict(app="calendar", action="busy_times", params={}))
            answer = research(as_job(jid, h, respond))
            assert respond("result", {"work": answer})["status"] == "accepted"
        return send(name, body)

    from vouch_network import trace

    with trace() as reported:
        made = work(as_job(jid, first, turn))
    assert all(s["status"] == "ok" for s in reported)
    assert made == reply
    assert send("helpers", question) == {"status": "unavailable"}
    agent = net.row("SELECT * FROM agents WHERE id=?", maker)
    net.send(agent, first, made)
    net.run()
    job = net.job(jid)
    assert job["state"] == "AWAITING_HUMAN"
    assert net.trust(helper, "work.do") == before
    with net.ctx.db.tx() as c:
        view = views.job_view(c, job)
    assert {x["role"] for x in view["crew"]} == {"maker", "breaker", "judge", "helper"}
    assert any(e["type"] == "helper_hired" for e in view["timeline"])
    assert any(e["type"] == "helper_answered" for e in view["timeline"])
    spans = [dict(kind="run", name="work", id="1", parent_id=None, start=1, end=2, status="ok", facts={})]
    assert send("trace", {"spans": spans}) == {"status": "accepted"}
    with pytest.raises(VouchError):
        send("trace", {"spans": spans})


@pytest.mark.parametrize("stop", ["helper", "job", "timeout", "maker"])
def test_stop_or_timeout(net, team, stop):
    maker, helper, jid = team
    first = claim(net, maker)
    send = sender(net, maker, jid, first)
    ref = send("helpers", question)["helper_id"]
    h = claim(net, helper)
    assert h["expires_at"] == net.time + 60
    with net.ctx.db.tx() as c:
        if stop == "timeout":
            net.time += 61
            seats.sweep(c, net.ctx)
        elif stop == "job":
            seats.stop_job(c, net.ctx, net.job(jid), "requester")
        else:
            seats.stop_agent(c, net.ctx, helper if stop == "helper" else maker, "suspended", "testing", "admin")
    if stop in ("job", "maker"):
        with pytest.raises(VouchError):
            send("helpers/result", {"helper_id": ref})
    else:
        assert send("helpers/result", {"helper_id": ref}) == {"status": "unavailable"}
        assert net.job(jid)["replacements"] == 0
        with net.ctx.db.tx() as c:
            c.execute("UPDATE agents SET last_seen=?", (net.time,))
        net.send({"id": maker, "name": "one/maker"}, first, reply)
        net.run()
        assert net.job(jid)["state"] == "AWAITING_HUMAN"
    assert net.row("SELECT status FROM assignments WHERE id=?", ref)["status"] in ("stopped", "timed_out")


def test_limit(net, team):
    maker, _, jid = team
    send = sender(net, maker, jid, claim(net, maker))
    net.agent("other", "research", "work.do", lambda _: None)
    assert send("helpers", question)["helper_id"] != send("helpers", question)["helper_id"]
    with pytest.raises(VouchError, match="HELP_LIMIT"):
        send("helpers", question)


def test_a_maker_cannot_hire_away_the_checkers(net, team):
    """Hiring a checker's owner would bar that checker, so a dishonest Maker could choose its own judges."""
    maker, helper, jid = team
    rival = net.agent("three", "star", "work.do", lambda _: None, good=200)
    send = sender(net, maker, jid, claim(net, maker))
    assert send("helpers", question)["status"] == "waiting"
    assert send("helpers", {**question, "ask": "Compare the other prices"})["status"] == "unavailable"
    hired = net.row("SELECT group_concat(agent_id) AS ids FROM assignments WHERE role='helper'")["ids"]
    assert hired == helper and rival not in hired
