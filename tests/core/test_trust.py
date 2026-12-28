"""T1: every number in SPEC section 7.3 comes out of the code."""

import re
from pathlib import Path

import pytest

from vouch_server.core.settings import TrustRules
from vouch_server.trust.score import Result, next_level, next_numbers, percent, shown

RULES = TrustRules()
CLEAN = Result(5, 0)


def after(good: float, bad: float, *results: tuple[Result, bool]) -> tuple[float, float]:
    for r, is_test in results:
        good, bad = next_numbers(good, bad, r, RULES, is_test=is_test, may_gain=True)
    return good, bad


def with_real_jobs(n: int) -> tuple[float, float]:
    return after(1, 3, (CLEAN, True), (CLEAN, True), *[(CLEAN, False)] * n)


def test_a_new_agent_starts_at_25():
    assert shown(1, 3) == 25


@pytest.mark.parametrize(("tests", "expected"), [(1, 67), (2, 74), (5, 74)])
def test_test_jobs_are_capped(tests: int, expected: int):
    assert shown(*after(1, 3, *[(CLEAN, True)] * tests)) == expected


@pytest.mark.parametrize(("jobs", "expected"), [(1, 82), (3, 89), (4, 91), (5, 93)])
def test_real_jobs_raise_trust(jobs: int, expected: int):
    assert shown(*with_real_jobs(jobs)) == expected


@pytest.mark.parametrize(
    ("result", "expected", "level"),
    [
        (Result(4, 1), 84, 1),
        (Result(2, 3, all_plants_missed=True), 66, 0),
        (Result(3, 2, all_controls_flagged=True), 74, 0),
        (Result(0, 5, all_plants_missed=True, all_controls_flagged=True), 53, 0),
    ],
)
def test_one_bad_job_from_93(result: Result, expected: int, level: int):
    good, bad = after(*with_real_jobs(5), (result, False))
    assert shown(good, bad) == expected
    assert next_level(1, percent(good, bad), 2, True, result, RULES) == level


def test_a_test_job_never_lowers_an_agent_that_is_already_above_the_cap():
    good, bad = with_real_jobs(5)
    assert percent(*after(good, bad, (CLEAN, True))) == pytest.approx(percent(good, bad))


def test_level_1_needs_trust_clean_tests_and_a_verified_owner():
    assert next_level(0, 74, 2, True, CLEAN, RULES) == 1
    assert next_level(0, 74, 1, True, CLEAN, RULES) == 0
    assert next_level(0, 74, 2, False, CLEAN, RULES) == 0
    assert next_level(0, 69, 2, True, CLEAN, RULES) == 0


def test_only_the_scoring_function_writes_trust():
    writers = [
        str(p)
        for p in Path("src").rglob("*.py")
        if re.search(r"UPDATE skills SET[^\"']*\b(good|bad|level|clean_tests)\b", p.read_text())
    ]
    assert writers == ["src/vouch_server/trust/score.py"]
