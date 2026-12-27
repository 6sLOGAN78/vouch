"""Per-model circuit breaker shared across jobs."""

import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from threading import Lock

from .client import ModelError


@dataclass
class _Circuit:
    failures: int = 0
    retry_at: float | None = None
    probing: bool = False


class CircuitBreaker:
    def __init__(self, threshold: int = 3, cooldown: float = 30, clock: Callable[[], float] = time.monotonic) -> None:
        if threshold < 1 or cooldown <= 0:
            raise ModelError("invalid_request")
        self._threshold = threshold
        self._cooldown = cooldown
        self._clock = clock
        self._models: dict[str, _Circuit] = {}
        self._lock = Lock()

    @contextmanager
    def call(self, model: str) -> Iterator[bool]:
        """Yield True for the single half-open probe, which must not retry."""
        with self._lock:
            circuit = self._models.setdefault(model, _Circuit())
            trial = circuit.retry_at is not None
            if circuit.retry_at is not None:
                if circuit.probing or self._clock() < circuit.retry_at:
                    raise ModelError("circuit_open", True)
                circuit.probing = True

        failed = True
        try:
            yield trial
            failed = False
        except ModelError as exc:
            failed = trial or exc.retryable or exc.kind == "invalid_reply"
            raise
        finally:
            with self._lock:
                # Late completions from before opening cannot clear a newer circuit.
                if self._models[model] is circuit:
                    circuit.failures = circuit.failures + 1 if failed else 0
                    if failed and (trial or circuit.failures >= self._threshold):
                        self._models[model] = _Circuit(retry_at=self._clock() + self._cooldown)
                    elif trial:
                        self._models[model] = _Circuit()
