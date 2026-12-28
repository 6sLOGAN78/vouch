import json
import secrets
import threading

import httpx
import pytest

from vouch_network import span, trace
from vouch_server.api import traces as routes_traces
from vouch_server.core.db import insert
from vouch_server.core.settings import BadSetup, ModelRules, load_settings
from vouch_server.jobs import service as jobs
from vouch_server.platform import exports, langfuse


def test_tracing_settings():
    assert not load_settings(env={}).langfuse_host
    with pytest.raises(BadSetup, match="together"):
        load_settings(env={"LANGFUSE_HOST": "https://example.invalid"})
    for host in ("http://example.invalid", "https://example.invalid/path"):
        with pytest.raises(BadSetup, match="LANGFUSE_HOST"):
            configured(host)


def configured(host="https://example.invalid/"):
    return load_settings(
        env=dict(
            LANGFUSE_HOST=host,
            LANGFUSE_PUBLIC_KEY="pk-lf-" + secrets.token_hex(),
            LANGFUSE_SECRET_KEY=secrets.token_urlsafe(),
        )
    )


def test_otlp_and_scores(net, crew, monkeypatch):
    proto = pytest.importorskip("opentelemetry.proto.collector.trace.v1.trace_service_pb2")
    net.ctx.settings = configured()
    assert net.ctx.settings.langfuse_secret_key not in repr(net.ctx.settings)
    jid = net.ask()
    net.run()
    with trace() as report, span("run", "privateLabel", privateField=123), span("model", "generate") as m:
        m.update(model="privateModel", tokens_in=999)
    with net.ctx.db.tx() as c:
        seat = net.row("SELECT id FROM assignments WHERE job_id=? AND role='maker'", jid)
        routes_traces.save(
            c, net.ctx, {"id": crew["maker"]}, jid, dict(assignment_id=seat["id"], revision=1, spans=report)
        )
        for status in ("ok", "recorded", "timeout"):
            insert(
                c,
                "model_calls",
                id=status,
                agent_id=crew["maker"],
                job_id=jid,
                model=ModelRules.allowed[0],
                ts=net.time,
                duration=0.25,
                tokens_in=9,
                tokens_out=3,
                cost=0.02,
                status=status,
            )
        jobs.accept(c, net.ctx, net.job(jid))

    requests = []

    def receive(req):
        requests.append(req)
        return httpx.Response(200)

    make = httpx.Client
    monkeypatch.setattr(httpx, "Client", lambda **kw: make(transport=httpx.MockTransport(receive), **kw))
    langfuse.Langfuse(net.ctx).export(jid)
    otlp, *scores = requests
    assert otlp.url.path == "/api/public/otel/v1/traces"
    assert otlp.headers["authorization"].startswith("Basic ")
    wire = b"".join(req.content for req in requests)
    for bad in (b"private", b"@example", b"Jaipur", b"card_id", b"truth", b"Easy days"):
        assert bad not in wire
    spans = proto.ExportTraceServiceRequest.FromString(otlp.content).resource_spans[0].scope_spans[0].spans
    assert spans[0].name == "job" and not spans[0].parent_span_id
    assert all(s.trace_id == spans[0].trace_id for s in spans)
    ids = {s.span_id for s in spans}
    assert all(s.parent_span_id in ids for s in spans[1:])
    assert {"maker", "judge", "breaker", "money", "generate"} <= {s.name for s in spans}
    calls = [s for s in spans if s.name == "completion"]
    attrs = [{a.key: getattr(a.value, a.value.WhichOneof("value")) for a in s.attributes} for s in calls]
    assert attrs[0]["gen_ai.request.model"] == ModelRules.allowed[0]
    assert attrs[0]["gen_ai.usage.input_tokens"] == 9 and attrs[0]["gen_ai.usage.output_tokens"] == 3
    assert attrs[0]["gen_ai.usage.cost"] == 0.02 and attrs[0]["langfuse.observation.type"] == "generation"
    assert "gen_ai.usage.cost" not in attrs[1] and calls[2].status.code == 2
    # Langfuse filters each step on its own, so every step says which job, session and environment it is from.
    everything = [{a.key: a.value for a in s.attributes} for s in spans]
    for step in everything:
        assert step["langfuse.trace.name"].string_value == "run-job"
        assert step["langfuse.session.id"].string_value == jid
        assert step["langfuse.environment"].string_value == "development"
        assert [t.string_value for t in step["langfuse.trace.tags"].array_value.values] == ["request", "recorded"]
    assert json.loads(everything[0]["langfuse.observation.input"].string_value) == {"job": "trip", "agent_test": False}
    assert json.loads(everything[0]["langfuse.observation.output"].string_value)["result"] == "ACCEPTED"
    kinds = {s.name: step["langfuse.observation.type"].string_value for s, step in zip(spans, everything, strict=True)}
    assert (kinds["maker"], kinds["money"], kinds["find_agents"]) == ("agent", "evaluator", "retriever")
    assert all(r.url.path == "/api/public/scores" for r in scores)
    results = [json.loads(r.content) for r in scores]
    assert all(bytes.fromhex(r["observationId"]) in ids and r["traceId"] == spans[0].trace_id.hex() for r in results)
    assert {r["environment"] for r in results} == {"development"}
    assert len([r for r in results if r["name"] == "trust"]) == 3
    assert [r["value"] for r in results if r["name"] == "hidden_checks"] == [1, 1]


def test_background_dispatch_is_committed_once_and_never_waits_for_network(net, crew, capsys):
    started, release, done = threading.Event(), threading.Event(), threading.Event()
    seen = []

    def slow(job_id):
        seen.append(job_id)
        started.set()
        release.wait(timeout=3)
        done.set()
        raise RuntimeError("private data")

    db = net.ctx.db
    exports.watch(db)
    worker = exports.Worker(slow)
    try:
        jid = net.ask()
        net.run()
        with pytest.raises(ValueError), db.tx() as c:
            jobs.reject(c, net.ctx, net.job(jid))
            raise ValueError
        exports.dispatch(db, [worker])
        assert worker.pending.empty()
        with db.tx() as c:
            jobs.reject(c, net.ctx, net.job(jid))
        exports.dispatch(db, [worker])
        assert started.wait(1)
        exports.dispatch(db, [worker])
        assert net.job(jid)["state"] == "REJECTED" and not done.is_set()
    finally:
        release.set()
        worker.close()
    assert seen == [jid] and "private data" not in capsys.readouterr().out
