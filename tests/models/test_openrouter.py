import json
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import httpx
import pytest

from vouch_llm.breaker import CircuitBreaker
from vouch_llm.budget import Budget
from vouch_llm.client import ModelError, Object, Request
from vouch_llm.openrouter import OpenRouter
from vouch_llm.schema import matches

KEY = "planted-only-credential"
PRIVATE = f"{KEY} hidden-system hidden-user private-answer"
SCHEMA = {
    "type": "object",
    "properties": {"ok": {"type": "boolean"}},
    "required": ["ok"],
    "additionalProperties": False,
}
REQUEST = Request("maker", "example/model", "v1", "hidden-system", "hidden-user", SCHEMA, 400)


def completion(content: str = '{"ok":true}') -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "choices": [{"message": {"content": content}}],
            "usage": {"prompt_tokens": 15, "completion_tokens": 6, "cost": 0.002},
        },
    )


class Provider:
    def __init__(self) -> None:
        self.calls: list[httpx.Request] = []
        self.script: list[httpx.Response | Exception] = []
        self.waits: list[float] = []
        self.http = httpx.Client(transport=httpx.MockTransport(self.respond), follow_redirects=True)
        self.model = OpenRouter(self.http, KEY, timeout=7, sleep=self.waits.append, random=lambda: 0.3, clock=lambda: 0)

    def respond(self, request: httpx.Request) -> httpx.Response:
        self.calls.append(request)
        response = self.script.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


@pytest.fixture
def provider() -> Iterator[Provider]:
    fake = Provider()
    with fake.http:
        yield fake


def test_live_protocol_and_usage(provider: Provider) -> None:
    provider.script = [completion('{"ok":false}')]
    reply = provider.model.ask(REQUEST)
    (call,) = provider.calls
    assert call.method == "POST"
    assert str(call.url) == "https://openrouter.ai/api/v1/chat/completions"
    assert call.headers["Authorization"] == f"Bearer {KEY}"
    assert set(call.extensions["timeout"].values()) == {7}
    body = json.loads(call.content)
    assert body["model"] == REQUEST.model
    assert body["max_tokens"] == 400 and "temperature" not in body  # newer models refuse it
    assert body["messages"] == [
        {"role": "system", "content": REQUEST.system},
        {"role": "user", "content": REQUEST.user},
    ]
    assert body["provider"] == {"require_parameters": True, "data_collection": "deny"}
    assert body["usage"] == {"include": True}
    fmt = body["response_format"]
    assert fmt["type"] == "json_schema" and fmt["json_schema"]["strict"] is True
    assert fmt["json_schema"]["schema"] == SCHEMA
    assert reply.data == {"ok": False} and reply.source == "live"
    assert reply.model == REQUEST.model
    assert (reply.tokens_in, reply.tokens_out, reply.cost) == (15, 6, 0.002)
    assert "private-answer" not in repr(replace(reply, data={"text": PRIVATE}))


@pytest.mark.parametrize(
    "problem",
    [
        httpx.ReadTimeout(PRIVATE),
        httpx.ConnectError(PRIVATE),
        httpx.Response(503, text=PRIVATE),
        httpx.Response(408),
    ],
)
def test_t22_model_slow_or_down(provider: Provider, problem: Exception | httpx.Response) -> None:
    provider.script = [problem] * 3
    with pytest.raises(ModelError, match="Try again later") as caught:
        provider.model.ask(REQUEST)
    assert caught.value.retryable
    assert len(provider.calls) == 3 and provider.waits == [0.3, 0.6]
    assert caught.value.__context__ is None
    for secret in PRIVATE.split():
        assert secret not in repr((caught.value, provider.model, REQUEST))
        assert secret not in str(caught.value)


@pytest.mark.parametrize("status", [408, 409, 429, 500, 502, 599])
def test_retry_after_minimum_in_seconds_and_http_date(provider: Provider, status: int) -> None:
    provider.script = [
        httpx.Response(status, headers={"Retry-After": "3"}),
        httpx.Response(status, headers={"Retry-After": "Thu, 01 Jan 1970 00:00:05 GMT"}),
        completion(),
    ]
    assert provider.model.ask(REQUEST).data == {"ok": True}
    assert provider.waits == [3, 5]


@pytest.mark.parametrize(
    "problem",
    [
        httpx.Response(400, text=PRIVATE),
        httpx.Response(401, text=PRIVATE),
        httpx.Response(403),
        httpx.Response(422),
        httpx.Response(307, headers={"location": "https://example.com"}),
        httpx.Response(200, text=PRIVATE),
        httpx.Response(200, json={"error": PRIVATE}),
        httpx.Response(
            200,
            json={
                "choices": [{"message": {"refusal": PRIVATE}}],
                "usage": {"prompt_tokens": 1, "completion_tokens": 0, "cost": 0},
            },
        ),
        RuntimeError(PRIVATE),
        httpx.LocalProtocolError(PRIVATE),
    ],
)
def test_no_retry_no_private_text(provider: Provider, problem: Exception | httpx.Response) -> None:
    provider.script = [problem]
    with pytest.raises(ModelError) as caught:
        provider.model.ask(REQUEST)
    assert not caught.value.retryable
    assert caught.value.__context__ is None
    assert len(provider.calls) == 1 and not provider.waits
    for secret in PRIVATE.split():
        assert secret not in repr(caught.value) + str(caught.value)


@pytest.mark.parametrize(
    "invalid", ['{"ok":1}', "{}", '{"ok":true,"extra":"private-answer"}', '{"ok":true,"ok":false}', PRIVATE]
)
def test_one_repair_without_echo_and_combined_usage(provider: Provider, invalid: str) -> None:
    provider.script = [completion(invalid), completion()]
    reply = provider.model.ask(REQUEST)
    assert reply.data == {"ok": True}
    assert (reply.tokens_in, reply.tokens_out, reply.cost) == (30, 12, 0.004)
    assert len(provider.calls) == 2 and not provider.waits
    assert b"private-answer" not in provider.calls[1].content


def test_repair_and_transient_limits_are_shared_across_one_ask(provider: Provider) -> None:
    provider.script = [httpx.Response(429), completion("bad"), httpx.Response(502), httpx.Response(503)]
    with pytest.raises(ModelError, match="unavailable"):
        provider.model.ask(REQUEST)
    assert len(provider.calls) == 4 and provider.waits == [0.3, 0.6]


def test_second_bad_answer_stops(provider: Provider) -> None:
    provider.script = [completion(PRIVATE), completion(PRIVATE)]
    with pytest.raises(ModelError) as caught:
        provider.model.ask(REQUEST)
    assert caught.value.kind == "invalid_reply" and not caught.value.retryable
    assert KEY not in repr(caught.value) and len(provider.calls) == 2


def test_schema_subset() -> None:
    schema: Object = {
        "type": "array",
        "maxItems": 1,
        "items": {
            "type": "object",
            "required": ["i", "n", "s"],
            "additionalProperties": False,
            "properties": {
                "i": {"type": "integer"},
                "n": {"type": ["number", "null"]},
                "s": {"type": "string", "enum": ["yes", "maybe"], "maxLength": 3},
            },
        },
    }
    good = {"i": 1, "n": 1.5, "s": "yes"}
    assert matches([good], schema) and matches([dict(good, n=None)], schema)
    for bad in [
        dict(good, i=1.2),
        dict(good, i=True),
        dict(good, n=False),
        dict(good, n=float("inf")),
        dict(good, s="no"),
        dict(good, s="maybe"),
        dict(good, extra=1),
        {},
        None,
    ]:
        assert not matches([bad], schema)
    assert not matches([good, good], schema)
    assert not matches(True, {"enum": [1]})


def test_budget_and_stop_checked_on_each_attempt(provider: Provider, tmp_path: Path) -> None:
    budget = Budget(tmp_path / "cost.json", 0.05, 2)
    client = OpenRouter(
        provider.http, KEY, budget=budget, job_id="job-a", worst_case_cost=0.04, sleep=provider.waits.append
    )
    provider.script = [completion("{}"), httpx.Response(503), completion()]
    with pytest.raises(ModelError) as error:
        client.ask(REQUEST)
    assert error.value.kind == "job_limit" and len(provider.calls) == 2
    provider.script = [httpx.Response(503), completion()]
    client = OpenRouter(provider.http, KEY, stopped=lambda: len(provider.calls) >= 3, sleep=provider.waits.append)
    with pytest.raises(ModelError, match="stopped"):
        client.ask(REQUEST)
    assert len(provider.calls) == 3


def test_only_one_http_attempt_for_half_open_model(provider: Provider) -> None:
    breaker = CircuitBreaker(1, 1, clock=lambda: len(provider.calls))
    client = OpenRouter(provider.http, KEY, breaker=breaker, sleep=provider.waits.append)
    provider.script.extend([httpx.Response(500)] * 3 + [completion(), httpx.Response(503), completion()])
    with pytest.raises(ModelError):
        client.ask(REQUEST)
    with pytest.raises(ModelError, match="paused"):
        client.ask(REQUEST)
    client.ask(replace(REQUEST, model="other"))
    with pytest.raises(ModelError, match="unavailable"):
        client.ask(REQUEST)
    assert len(provider.calls) == 5


def test_no_early_retry_on_excessive_delay(provider: Provider) -> None:
    provider.script = [httpx.Response(429, headers={"Retry-After": "3600"})]
    with pytest.raises(ModelError, match="Try again later"):
        provider.model.ask(REQUEST)
    assert len(provider.calls) == 1 and not provider.waits


def test_refuse_echoed_key_even_in_valid_answer(provider: Provider) -> None:
    provider.script = [completion(json.dumps({"answer": KEY}))]
    with pytest.raises(ModelError) as error:
        provider.model.ask(replace(REQUEST, json_schema={"type": "object"}))
    assert KEY not in repr(error.value) + str(error.value)
    assert error.value.kind == "unsafe_recording"


def test_unknown_charge_uses_full_bound_before_retry(provider: Provider, tmp_path: Path) -> None:
    path = tmp_path / "budget.json"
    provider.script = [httpx.ReadTimeout(PRIVATE), completion()]
    client = OpenRouter(
        provider.http,
        KEY,
        budget=Budget(path, 0.03, 3),
        job_id="a",
        worst_case_cost=0.02,
        sleep=provider.waits.append,
    )
    with pytest.raises(ModelError, match="daily"):
        client.ask(REQUEST)
    assert len(provider.calls) == 1
    Budget(path, 0.03, 3).reserve("b", 0.01)
