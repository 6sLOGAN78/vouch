"""Translate Vouch's finished trace tree to OpenTelemetry. No auto-instrumentation."""

import hashlib
import json
from importlib import import_module
from typing import Any

import httpx

from vouch_server.api.traces import tree
from vouch_server.core.context import Context
from vouch_server.core.db import rows
from vouch_server.core.settings import BadSetup, ModelRules, Settings

type Row = dict[str, Any]

# Even schema-valid, signed names and fact keys can encode private text.
_PUBLIC_NAMES = frozenset(
    [
        "form",
        "complete",
        "rules",
        "validate",
        "review",
        "draft",
        "repair",
        "plan",
        "act",
        "read",
        "ask_agent",
        "generate",
        "ask",
        "completion",
        "trip.plan",
        "trip.break",
        "trip.judge",
        "work.do",
        "work.break",
        "work.judge",
    ]
)
_OK = {"ok", "recorded", "success", "live", "done", "helped", "pass", "ACCEPTED", "REJECTED", "DONE"}


def _id(value: str, size: int) -> bytes:
    return hashlib.sha256(value.encode()).digest()[:size]


_TYPES = {"check": "evaluator", "tool": "tool", "app": "tool"}


def _trace_attributes(job: Row, settings: Settings) -> Row:
    """Langfuse reads each step on its own, so these go on every one."""
    test = bool(job["is_test"])
    return {
        "langfuse.trace.name": "test-agent" if test else "run-job",
        "langfuse.trace.tags": ["agent-test" if test else "request", "live" if settings.mode == "live" else "recorded"],
        # "Try to fool us" starts a second job from the first. A session shows the two together.
        "langfuse.session.id": job["parent_id"] or job["id"],
        "langfuse.environment": "production" if settings.allowed_origins[0].startswith("https://") else "development",
        "langfuse.trace.metadata.job_id": job["id"],
        "langfuse.trace.metadata.job_type": job["type"],
    }


def _attributes(item: Row, measured: bool) -> Row:
    reported = item["source"] == "reported by the agent"
    outcome = {"status": item["status"]}
    if not reported:
        # Only the server's own facts are safe to repeat: how many agents it considered, which attempt.
        outcome.update(item["facts"])
    attrs: Row = {
        "langfuse.observation.type": _TYPES.get(item["kind"], "span"),
        "langfuse.observation.output": json.dumps(outcome),
        "langfuse.observation.metadata.source": "agent" if reported else "server",
    }
    if item["name"] == "find_agents" and not reported:
        attrs["langfuse.observation.type"] = "retriever"
    if "assignment_id" in item:
        attrs.update(
            {
                "langfuse.observation.metadata.assignment_id": item["assignment_id"],
                "gen_ai.agent.id": item["agent_id"],
                "gen_ai.agent.name": item["name"],
                "gen_ai.operation.name": "invoke_agent",
                "langfuse.observation.type": "agent",
            }
        )
    if item["kind"] == "model" and not measured:
        attrs["gen_ai.operation.name"] = "chat"
        attrs["langfuse.observation.type"] = "generation"
        if item.get("model") in ModelRules.allowed:
            attrs["gen_ai.request.model"] = item["model"]
        for field, key in (("tokens_in", "input_tokens"), ("tokens_out", "output_tokens"), ("cost", "cost")):
            if item.get(field) is not None:
                attrs[f"gen_ai.usage.{key}"] = item[field]
    return attrs


def _set(value: Any, content: Any) -> None:
    if isinstance(content, list):
        for part in content:
            _set(value.array_value.values.add(), part)
    elif isinstance(content, int):
        value.int_value = content
    elif isinstance(content, float):
        value.double_value = content
    else:
        value.string_value = content


class Langfuse:
    def __init__(self, ctx: Context) -> None:
        self.ctx = ctx
        try:
            self.request = import_module(
                "opentelemetry.proto.collector.trace.v1.trace_service_pb2"
            ).ExportTraceServiceRequest
        except ImportError:
            raise BadSetup("Langfuse needs the traces extra") from None

    def export(self, job_id: str) -> None:
        with self.ctx.db.tx() as c:
            job = dict(
                c.execute(
                    """SELECT id,type,is_test,parent_id,revision,replacements,state,created_at,updated_at
                   FROM jobs WHERE id=?""",
                    (job_id,),
                ).fetchone()
            )
            spans = tree(c, job, self.ctx.now())["spans"]
            results = {
                row["id"]: json.loads(row["score"])
                for row in rows(c, "SELECT id,score FROM assignments WHERE job_id=? AND score IS NOT NULL", job_id)
            }
        body = self.request()
        resource = body.resource_spans.add()
        resource.resource.attributes.add(key="service.name").value.string_value = "vouch"
        scope = resource.scope_spans.add()
        scope.scope.name = "vouch"
        trace_id = _id(job_id, 16)
        ids = {s["id"]: _id(f"{job_id}/{s['id']}", 8) for s in spans}
        metered = {s["parent_id"] for s in spans if s["kind"] == "model" and s["source"] == "measured by Vouch"}
        shared = _trace_attributes(job, self.ctx.settings)
        seats: dict[str, str | None] = {}
        scores = []
        for item in spans:
            sid, parent = item["id"], item["parent_id"]
            reported = item["source"] == "reported by the agent"
            name = item["name"] if not reported or item["name"] in _PUBLIC_NAMES else item["kind"]
            seat = sid if "assignment_id" in item else seats.get(parent)
            seats[sid] = seat
            # Keep both timings, but count a hosted call's tokens and cost only once.
            duplicate = reported and seat in metered and item["status"] != "recorded"
            span = scope.spans.add(
                trace_id=trace_id,
                span_id=ids[sid],
                parent_span_id=ids.get(parent, b""),
                name=name,
                kind=1,
                start_time_unix_nano=int(item["start"] * 1e9),
                end_time_unix_nano=int(max(item["start"], item["end"]) * 1e9),
            )
            span.status.code = 1 if item["status"] in _OK else 2
            attrs = shared | _attributes(item, duplicate)
            if parent is None:
                attrs["langfuse.observation.type"] = "chain"
                attrs["langfuse.observation.input"] = json.dumps(
                    {"job": job["type"], "agent_test": bool(job["is_test"])}
                )
                attrs["langfuse.observation.output"] = json.dumps(
                    {"result": job["state"], "revision": job["revision"], "agents_replaced": job["replacements"]}
                )
            for key, value in attrs.items():
                _set(span.attributes.add(key=key).value, value)
            if result := results.get(item.get("assignment_id")):
                values = {"trust": result["after"]}
                if name in ("breaker", "judge") and result["total"]:
                    values["hidden_checks"] = result["passed"] / result["total"]
                for metric, number in values.items():
                    scores.append(
                        dict(
                            id=f"{trace_id.hex()}-{ids[sid].hex()}-{metric}",
                            traceId=trace_id.hex(),
                            observationId=ids[sid].hex(),
                            name=metric,
                            value=number,
                            dataType="NUMERIC",
                            environment=shared["langfuse.environment"],
                        )
                    )
        self.send(body.SerializeToString(), scores)

    def send(self, body: bytes, scores: list[Row]) -> None:
        settings = self.ctx.settings
        key, secret = settings.langfuse_public_key, settings.langfuse_secret_key
        headers = {"x-langfuse-ingestion-version": "4"}
        # Original public/secret key pairs use Basic. New projects use project ID + Bearer.
        auth = (key, secret) if key.startswith("pk-lf-") else None
        if not auth:
            headers.update({"Authorization": f"Bearer {secret}", "langfuse-project-id": key})
        with httpx.Client(
            base_url=settings.langfuse_host, headers=headers, auth=auth, timeout=10, trust_env=False
        ) as http:
            http.post(
                "/api/public/otel/v1/traces", content=body, headers={"Content-Type": "application/x-protobuf"}
            ).raise_for_status()
            for score in scores:
                http.post("/api/public/scores", json=score).raise_for_status()
