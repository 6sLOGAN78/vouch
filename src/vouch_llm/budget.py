"""Count calls for the life of each job, and spend on the UTC day of dispatch."""

import math
import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from . import storage
from .client import ModelError, Object


def _usd(value: float) -> Decimal:
    if type(value) not in (float, int) or not math.isfinite(value) or value < 0:
        raise ModelError("invalid_request")
    return Decimal(str(value))


@dataclass(frozen=True)
class Reservation:
    day: str
    reference: str


class Budget:
    def __init__(
        self,
        path: str | Path,
        daily_cost_limit_usd: float,
        calls_per_job: int,
        clock: Callable[[], float] = time.time,
    ) -> None:
        if type(calls_per_job) is not int or calls_per_job < 1:
            raise ModelError("invalid_request")
        self._path = Path(path)
        self._limit = _usd(daily_cost_limit_usd)
        self._calls = calls_per_job
        self._clock = clock

    def _load(self) -> Object:
        state = storage.read(self._path)
        if not state and not self._path.exists():
            return {"day": "", "spent": "0", "calls": {}, "pending": {}}
        if not (
            isinstance(state["day"], str)
            and isinstance(state["calls"], dict)
            and isinstance(state["pending"], dict)
            and Decimal(state["spent"]) >= 0
        ):
            raise ModelError("storage")
        return state

    def reserve(self, job_id: str, worst_case_cost: float) -> Reservation:
        amount = _usd(worst_case_cost)
        if not job_id:
            raise ModelError("invalid_request")
        with storage.locked(self._path):
            state = self._load()
            day = datetime.fromtimestamp(self._clock(), UTC).date().isoformat()
            if day > state["day"]:
                state.update(day=day, spent="0", pending={})
            calls = state["calls"].get(job_id, 0)
            if type(calls) is not int or calls < 0:
                raise ModelError("storage")
            if calls >= self._calls:
                raise ModelError("job_limit")
            total = Decimal(state["spent"]) + amount
            if total > self._limit or Decimal(state["spent"]) >= self._limit:
                raise ModelError("daily_limit")

            # A crash or unknown charge leaves the upper bound counted.
            hold = Reservation(state["day"], secrets.token_hex(16))
            state["calls"][job_id] = calls + 1
            state["spent"] = str(total)
            state["pending"][hold.reference] = str(amount)
            storage.write(self._path, state)
            return hold

    def settle(self, reservation: Reservation, actual_cost: float) -> None:
        actual = _usd(actual_cost)
        with storage.locked(self._path):
            state = self._load()
            if state["day"] != reservation.day:
                return
            reserved = Decimal(state["pending"].pop(reservation.reference))
            state["spent"] = str(Decimal(state["spent"]) - reserved + actual)
            storage.write(self._path, state)
            if actual > reserved:
                raise ModelError("daily_limit")
