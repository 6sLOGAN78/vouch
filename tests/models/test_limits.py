from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import pytest

from vouch_llm.breaker import CircuitBreaker
from vouch_llm.budget import Budget
from vouch_llm.client import ModelError


def test_only_one_probe_then_close() -> None:
    now = 0
    breaker = CircuitBreaker(threshold=2, cooldown=5, clock=lambda: now)
    for _ in range(2):
        with pytest.raises(ModelError, match="unavailable"), breaker.call("slow"):
            raise ModelError("unavailable", True)
    now = 4
    with pytest.raises(ModelError, match="paused"), breaker.call("slow"):
        pytest.fail("call before cooldown")
    with breaker.call("fast") as trial:
        assert not trial
    now = 5
    with breaker.call("slow") as trial:
        assert trial
        with ThreadPoolExecutor(8) as pool:
            blocked = [pool.submit(check_blocked, breaker) for _ in range(8)]
            for future in blocked:
                future.result()
    with breaker.call("slow") as trial:
        assert not trial


def check_blocked(breaker: CircuitBreaker) -> None:
    with pytest.raises(ModelError, match="paused"), breaker.call("slow"):
        pytest.fail("second trial admitted")


def test_late_success_cannot_clear_new_outage_and_failed_probe_reopens() -> None:
    now = 0
    breaker = CircuitBreaker(1, 5, lambda: now)
    with breaker.call("slow"), pytest.raises(ModelError), breaker.call("slow"):
        raise ModelError("timeout", True)
    check_blocked(breaker)
    now = 5
    with pytest.raises(ModelError, match="too long"), breaker.call("slow") as trial:
        assert trial
        raise ModelError("timeout", True)
    now = 9
    check_blocked(breaker)


@pytest.mark.parametrize(("daily", "per_job", "failure"), [(0.10, 8, "daily_limit"), (1.0, 3, "job_limit")])
def test_eight_workers_share_persisted_reservations(tmp_path: Path, daily: float, per_job: int, failure: str) -> None:
    path = tmp_path / "budget.json"
    start = Barrier(8)
    reserved = Barrier(8)

    def worker() -> str:
        budget = Budget(path, daily, per_job, clock=lambda: 0)
        start.wait(timeout=4)
        try:
            hold = budget.reserve("job", 0.03)
        except ModelError as exc:
            reserved.wait(timeout=4)
            return exc.kind
        reserved.wait(timeout=4)
        budget.settle(hold, 0.01)
        return "ok"

    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(lambda _: worker(), range(8)))
    assert results.count("ok") == 3 and results.count(failure) == 5
    after_restart = Budget(path, daily, per_job, clock=lambda: 0)
    if failure == "daily_limit":
        after_restart.reserve("next", 0.07)
    with pytest.raises(ModelError) as error:
        after_restart.reserve("job", 0.01)
    assert error.value.kind == failure


def test_midnight_and_late_settlement_do_not_reset_job_or_refund_next_day(tmp_path: Path) -> None:
    now = 86399
    budget = Budget(tmp_path / "budget.json", 0.1, 1, clock=lambda: now)
    hold = budget.reserve("first", 0.1)
    now += 1
    budget.reserve("next", 0.09)
    budget.settle(hold, 0.01)
    with pytest.raises(ModelError, match="daily"):
        budget.reserve("third", 0.02)
    with pytest.raises(ModelError, match="job"):
        budget.reserve("first", 0.01)


def test_crash_and_duplicate_settlement(tmp_path: Path) -> None:
    path = tmp_path / "budget.json"
    hold = Budget(path, 0.1, 2).reserve("a", 0.1)
    budget = Budget(path, 0.1, 2)
    with pytest.raises(ModelError, match="daily"):
        budget.reserve("b", 0.01)
    budget.settle(hold, 0.04)
    with pytest.raises(ModelError):
        budget.settle(hold, 0)
    with pytest.raises(ModelError, match="daily"):
        budget.reserve("b", 0.07)


@pytest.mark.parametrize("content", ["{}", "{", "null"])
def test_corrupt_file_blocks_spend(tmp_path: Path, content: str) -> None:
    path = tmp_path / "budget.json"
    path.write_text(content)
    with pytest.raises(ModelError, match="local model files"):
        Budget(path, 0.1, 2).reserve("a", 0.01)
    assert path.read_text() == content
