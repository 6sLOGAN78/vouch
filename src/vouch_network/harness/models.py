"""Model adapters for scripted replies and OpenAI-compatible chat completions."""

import json
import secrets
import time
from collections.abc import Callable, Iterable
from typing import Any

import httpx

from ..agent import is_loopback
from ..trace import span
from .guards import HarnessStopped
from .tools import Obj

type Model = Callable[[list[Obj], list[Obj], Obj], Any]


def scripted(replies: Iterable[Any]) -> Model:
    pending = iter(replies)

    def ask(messages: list[Obj], tools: list[Obj], schema: Obj) -> Any:
        try:
            return next(pending)
        except StopIteration:
            raise HarnessStopped("No scripted reply") from None

    return ask


def openai_compatible(base_url: str, key: str, model: str) -> Model:
    def ask(messages: list[Obj], tools: list[Obj], schema: Obj) -> Any:
        payload: Obj = dict(
            model=model,
            messages=messages,
            response_format={"type": "json_schema", "json_schema": {"name": "answer", "schema": schema}},
        )
        if tools:
            payload["tools"] = tools
        url = base_url.rstrip("/") + "/chat/completions"
        with span("model", "completion") as completion:
            completion["model"] = model
            for attempt in range(3):
                try:
                    response = httpx.post(
                        url,
                        json=payload,
                        headers={"Authorization": "Bearer " + key},
                        timeout=20,
                        trust_env=not is_loopback(url),
                    )
                except httpx.TransportError:
                    pass
                else:
                    if response.status_code == 200:
                        return _decode_completion(response.json(), completion)
                    if response.status_code not in (408, 429, 500, 502, 503, 504):
                        raise HarnessStopped("Model refused request")
                if attempt < 2:
                    time.sleep(0.25 * 2**attempt + secrets.randbelow(100) / 1000)
        raise HarnessStopped("Model unavailable")

    return ask


def _decode_completion(body: Obj, completion: Obj) -> Any:
    usage = body.get("usage") or {}
    for key_in, key_out in (
        ("prompt_tokens", "tokens_in"),
        ("completion_tokens", "tokens_out"),
        ("cost", "cost"),
    ):
        if key_in in usage:
            completion[key_out] = usage[key_in]

    message = body["choices"][0]["message"]
    if calls := message.get("tool_calls"):
        fn = calls[0]["function"]
        return {"tool": fn["name"], "arguments": json.loads(fn["arguments"])}
    return json.loads(message["content"])
