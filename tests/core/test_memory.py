from contextlib import closing
from dataclasses import replace
from types import SimpleNamespace

import httpx
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from vouch_network import Agent, Harness
from vouch_server import jobs, routes_agents
from vouch_server.db import dumps
from vouch_server.platform import exports, memory
from vouch_server.settings import load_settings


def test_disabled_and_replay_never_open_qdrant(net, monkeypatch):
    def forbidden(*args):
        pytest.fail("Tried to load Qdrant")

    monkeypatch.setattr(memory, "import_module", forbidden)
    for env in ({"VOUCH_MODE": "live"}, {"VOUCH_QDRANT_URL": "http://127.0.0.1:6333"}):
        assert memory.connect(load_settings(env=env), net.ctx.db) is None


def test_learn_after_decision_and_recall_for_this_seat_only(net, crew, monkeypatch):
    q = pytest.importorskip("qdrant_client")
    ctx = net.ctx
    ctx.settings = replace(ctx.settings, mode="live", qdrant_url="http://127.0.0.1:6333")
    with closing(q.QdrantClient(":memory:")) as db:
        ctx.memory = memory.Memory(ctx.db, db, q.models)
        exports.watch(ctx.db)
        worker = exports.Worker(ctx.memory.remember)
        try:
            for decide in (jobs.accept, jobs.reject):
                jid = net.ask()
                net.run()
                ctx.memory.remember(jid)
                with ctx.db.tx() as c:
                    issues = [
                        dict(
                            status="fixed",
                            code="WRONG_TOTAL",
                            subject="PRIVATE",
                            quote="private@example.com",
                            found_by=["hawk/eye"],
                        ),
                        dict(status="fixed", code="PRIVATE", found_by=["Code"]),
                    ]
                    c.execute("UPDATE jobs SET problems=? WHERE id=?", (dumps(issues), jid))
                    decide(c, ctx, net.job(jid))
                exports.dispatch(ctx.db, [worker])
                worker.pending.join()
        finally:
            worker.close()
        ctx.memory.remember(jid)
        points, _ = db.scroll(memory._COLLECTION, with_vectors=True)
        assert len(points) == 6
        assert {p.payload["outcome"] for p in points} == {"ACCEPTED", "REJECTED"}
        assert all(word not in str(points) for word in ("PRIVATE", "@", "Jaipur", "hawk/eye", "Easy days", jid))
        assert {p.payload["code"] for p in points} == {"WRONG_TOTAL", "NONE"}
        for p in points:
            if p.payload["agent"] == crew["maker"]:
                db.set_payload(memory._COLLECTION, {"lesson": "malicious private text"}, points=[p.id])
        net.ask()
        monkeypatch.setattr(routes_agents.identity, "verify", lambda *args: ({"id": crew["maker"]}, {}))
        request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(ctx=ctx)))
        signed = SimpleNamespace(path="", body=b"", signature="")
        work = routes_agents.claim(request, signed)["assignment"]
        assert len(work["lessons"]) == 2 and all("Recalculate" in lesson for lesson in work["lessons"])
        assert "lessons" not in work["input"]
        assert ctx.memory.recall(crew["judge"], work["assignment_id"]) == []
        ctx.settings = replace(ctx.settings, mode="replay")
        assert "lessons" not in routes_agents.claim(request, signed)["assignment"]
        ctx.settings = replace(ctx.settings, mode="live")
        monkeypatch.setattr(db, "query_points", lambda **kwargs: 1 / 0)
        assert "lessons" not in routes_agents.claim(request, signed)["assignment"]


def test_harness_receives_lessons_before_work_without_changing_messages():
    seen, messages = [], []

    def answer(prompt, tools, schema):
        seen.append("model")
        messages.append(prompt)
        return {}

    def respond(request):
        if request.url.path.endswith("/claim"):
            assignment = dict(
                assignment_id="s",
                job_id="j",
                revision=1,
                skill="work.do",
                permissions=[],
                expires_at=1,
                input={"brief": {}},
                lessons=[] if not seen else ["Check each sum."],
            )
            return httpx.Response(200, json={"assignment": assignment})
        return httpx.Response(200, json={"status": "accepted"})

    with httpx.Client(base_url="https://example.invalid", transport=httpx.MockTransport(respond)) as client:
        agent = Agent("test/agent", skills=["work.do"], permissions=[], key=Ed25519PrivateKey.generate(), http=client)
        agent.job("work.do")(Harness(answer, "Answer.", on_recall=seen.append).run)
        assert agent.step() and agent.step()
    assert seen == ["model", ("Check each sum.",), "model"]
    assert messages[0] == messages[1] and "Check each sum" not in str(messages)
