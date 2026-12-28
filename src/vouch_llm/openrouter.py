"""Synchronous structured completions. The caller owns the HTTP client."""

import json
import math
import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass
from email.utils import parsedate_to_datetime

import httpx

from .breaker import CircuitBreaker
from .budget import Budget
from .client import ModelError, Object, Reply, Request
from .schema import matches

_RANDOM = secrets.SystemRandom()
_URL = "https://openrouter.ai/api/v1/chat/completions"


def _payload(request: Request) -> Object:
    return {
        "model": request.model,
        "messages": [
            {"role": "system", "content": request.system},
            {"role": "user", "content": request.user},
        ],
        "max_tokens": request.max_tokens,
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "answer", "strict": True, "schema": request.json_schema},
        },
        "provider": {"require_parameters": True, "data_collection": "deny"},
        "usage": {"include": True},
    }


def _retry_after(header: str, now: float) -> float:
    if header.isascii() and header.isdigit():
        return float(header)
    try:
        return max(0, parsedate_to_datetime(header).timestamp() - now)
    except (ValueError, OverflowError, TypeError, OSError):
        return 0


def _unique(pairs: list[tuple[str, object]]) -> Object:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError
    return result


def _answer(body: Object, schema: Object) -> Object | None:
    try:
        choice = body["choices"][0]
        message = choice["message"]
        if message.get("refusal") or choice.get("finish_reason") == "content_filter":
            raise ModelError("refused")
        data = json.loads(message["content"], object_pairs_hook=_unique)
        if isinstance(data, dict) and matches(data, schema):
            return data
    except (ValueError, KeyError, IndexError, TypeError, AttributeError, RecursionError):
        return None
    return None


@dataclass
class _Usage:
    tokens_in: int = 0
    tokens_out: int = 0
    cost: float = 0

    def add(self, body: Object) -> float:
        usage = body["usage"]
        incoming = usage["prompt_tokens"]
        outgoing = usage["completion_tokens"]
        cost = usage["cost"]
        if (
            type(incoming) is not int
            or incoming < 0
            or type(outgoing) is not int
            or outgoing < 0
            or type(cost) not in (float, int)
            or not math.isfinite(cost)
            or cost < 0
        ):
            raise ModelError("invalid_reply")
        self.tokens_in += incoming
        self.tokens_out += outgoing
        self.cost += cost
        return float(cost)


class OpenRouter:
    def __init__(
        self,
        client: httpx.Client,
        api_key: str,
        *,
        timeout: float = 45,
        max_retries: int = 2,
        sleep: Callable[[float], None] = time.sleep,
        random: Callable[[], float] = _RANDOM.random,
        clock: Callable[[], float] = time.time,
        breaker: CircuitBreaker | None = None,
        budget: Budget | None = None,
        job_id: str = "",
        worst_case_cost: float | None = None,
        stopped: Callable[[], bool] | None = None,
        memory_block: str = "",
    ) -> None:
        if not api_key.strip() or not 0 <= max_retries <= 2 or not math.isfinite(timeout) or timeout <= 0:
            raise ModelError("invalid_request")
        if budget is not None and (not job_id or worst_case_cost is None):
            raise ModelError("invalid_request")
        self._client = client
        self._api_key = api_key
        self._timeout = timeout
        self._max_retries = max_retries
        self._sleep = sleep
        self._random = random
        self._clock = clock
        self._breaker = breaker or CircuitBreaker(clock=clock)
        self._budget = budget
        self._job = job_id
        self._bound = worst_case_cost
        self._stopped = stopped
        self._memory_block = memory_block

    def ask(self, request: Request) -> Reply:
        try:
            with self._breaker.call(request.model) as trial:
                return self._complete(request, trial)
        except ModelError:
            raise
        except Exception:
            # HTTP hooks and decoders can include private values in their exceptions.
            error = ModelError("invalid_reply")
        raise error

    def _post(self, payload: Object, usage: _Usage) -> Object:
        if self._stopped and self._stopped():
            raise ModelError("stopped")
        if self._budget is None or self._bound is None:
            body = self._send(payload)
            usage.add(body)
            return body

        hold = self._budget.reserve(self._job, self._bound)
        # An interrupted response can still have run on the provider.
        charge = self._bound
        try:
            body = self._send(payload)
            charge = usage.add(body)
            return body
        finally:
            self._budget.settle(hold, charge)

    def _send(self, payload: Object) -> Object:
        try:
            response = self._client.post(
                _URL,
                headers={"Authorization": f"Bearer {self._api_key}"},
                json=payload,
                timeout=self._timeout,
                follow_redirects=False,
            )
        except httpx.TimeoutException:
            failure = "timeout"
        except (httpx.NetworkError, httpx.RemoteProtocolError, httpx.ProxyError):
            failure = "unavailable"
        else:
            status = response.status_code
            if status in (408, 409, 429) or 500 <= status <= 599:
                delay = _retry_after(response.headers.get("Retry-After", ""), self._clock())
                raise _Transient("timeout" if status == 408 else "unavailable", delay)
            if not response.is_success:
                raise ModelError("refused")
            body = response.json()
            if not isinstance(body, dict):
                raise ModelError("invalid_reply")
            if "error" in body:
                raise ModelError("refused")
            return body

        # Raise outside the handler to discard the original request and error text.
        raise _Transient(failure, 0)

    def _complete(self, request: Request, trial: bool) -> Reply:
        start = self._clock()
        payload = _payload(request)
        if self._memory_block:
            # Separate untrusted data block, injected only in live non-recording runs when memory has items.
            payload["messages"].append({"role": "user", "content": self._memory_block})
        retries = 0
        repaired = False
        usage = _Usage()
        while True:
            try:
                body = self._post(payload, usage)
            except _Transient as exc:
                if trial or retries >= self._max_retries or exc.delay > self._timeout:
                    raise
                self._sleep(max(exc.delay, self._random() * 2**retries))
                retries += 1
                continue

            data = _answer(body, request.json_schema)
            if data is not None:
                if self._api_key in json.dumps(data, ensure_ascii=False):
                    raise ModelError("unsafe_recording")
                return Reply(
                    data,
                    request.model,
                    usage.tokens_in,
                    usage.tokens_out,
                    usage.cost,
                    self._clock() - start,
                    "live",
                )
            if repaired or trial:
                raise ModelError("invalid_reply")
            repaired = True
            payload["messages"].append(
                {
                    "role": "user",
                    "content": "Return the complete answer again as JSON matching the schema.",
                }
            )


class _Transient(ModelError):
    def __init__(self, kind: str, delay: float) -> None:
        super().__init__(kind, True)
        self.delay = delay
