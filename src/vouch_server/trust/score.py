"""Trust: the share of proven good work. Only `score()` may change it.

One proven failure counts as much as three successes, and recent work counts most.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, timezone
from typing import Any

from vouch_server.core import events
from vouch_server.core.db import insert, one, rows
from vouch_server.core.settings import TrustRules
from vouch_server.platform import logs, metrics

IST = timezone(timedelta(hours=5, minutes=30))


def percent(good: float, bad: float) -> float:
    return 100 * good / (good + bad)


def shown(good: float, bad: float) -> int:
    return round(percent(good, bad))


@dataclass(frozen=True)
class Result:
    """What one piece of work proved."""

    passed: int
    failed: int
    all_plants_missed: bool = False
    all_controls_flagged: bool = False

    @property
    def outcome(self) -> str:
        if self.failed == 0:
            return "clean"
        if self.failed == 1 and not (self.all_plants_missed or self.all_controls_flagged):
            return "one_slip"
        return "discarded"


def next_numbers(
    good: float, bad: float, r: Result, rules: TrustRules, *, is_test: bool, may_gain: bool
) -> tuple[float, float]:
    """The whole formula, with no database, so it can be read and tested alone."""
    before = percent(good, bad)
    if good + bad > rules.memory:
        shrink = rules.memory / (good + bad)
        good, bad = good * shrink, bad * shrink
    if may_gain:
        good += r.passed
    bad += rules.failure_weight * r.failed
    ceiling = max(before, rules.test_job_cap)
    if is_test and percent(good, bad) > ceiling:
        good = bad * ceiling / (100 - ceiling)
    return good, bad


def next_level(level: int, trust: float, clean_tests: int, owner_verified: bool, r: Result, rules: TrustRules) -> int:
    if level == 1:
        lost = trust < rules.leave_level_1 or r.all_plants_missed or r.all_controls_flagged
        return 0 if lost else 1
    ready = trust >= rules.enter_level_1 and clean_tests >= rules.clean_tests_needed and owner_verified
    return 1 if ready and r.outcome == "clean" else 0


def day_of(now: float) -> str:
    return datetime.fromtimestamp(now, UTC).astimezone(IST).date().isoformat()


def score(
    c: sqlite3.Connection,
    now: float,
    rules: TrustRules,
    *,
    agent_id: str,
    skill: str,
    result: Result,
    job_id: str,
    requester_id: str,
    is_test: bool,
) -> tuple[int, int]:
    """Apply one result. Returns trust before and after, as shown to people."""
    s = one(
        c,
        """SELECT s.*, o.verified, o.user_id AS owner_user FROM skills s JOIN agents a ON a.id = s.agent_id
                  JOIN owners o ON o.id = a.owner_id WHERE s.agent_id = ? AND s.skill = ?""",
        agent_id,
        skill,
    )
    if s is None:
        raise LookupError("agent has no such skill")
    before = shown(s["good"], s["bad"])
    if is_test:
        may_gain = True
    else:
        may_gain = _may_gain(c, now, agent_id, skill, requester_id, s["owner_user"])
        if not may_gain:
            requester = one(c, "SELECT verified FROM users WHERE id = ?", requester_id)
            if requester is None or not requester["verified"]:
                return before, before
    good, bad = next_numbers(
        s["good"],
        s["bad"],
        result,
        rules,
        is_test=is_test,
        may_gain=may_gain,
    )
    clean = s["clean_tests"] + 1 if is_test and result.outcome == "clean" else s["clean_tests"]
    level = next_level(s["level"], percent(good, bad), clean, bool(s["verified"]), result, rules)
    if s["level"] == 1 and level == 0:
        clean = 0  # two new clean test jobs are needed to come back
    c.execute(
        "UPDATE skills SET good=?, bad=?, level=?, clean_tests=?, jobs_done=jobs_done+? WHERE agent_id=? AND skill=?",
        (good, bad, level, clean, 0 if is_test else 1, agent_id, skill),
    )
    after = shown(good, bad)
    metrics.count("checks_passed", result.passed)
    metrics.count("checks_failed", result.failed)
    events.record(
        c,
        now,
        "trust_changed",
        "vouch",
        job_id,
        agent_id=agent_id,
        skill=skill,
        before=before,
        after=after,
        level_before=s["level"],
        level_after=level,
        passed=result.passed,
        failed=result.failed,
        is_test=is_test,
    )
    if s["level"] == 1 and level == 0:
        metrics.count("trust_lost")
        logs.log("agent_lost_trust", level="warning", agent_id=agent_id, job_id=job_id, before=before, after=after)
    return before, after


def _may_gain(
    c: sqlite3.Connection, now: float, agent_id: str, skill: str, requester_id: str, owner_user: str | None
) -> bool:
    """Only verified requesters, never the agent's own owner, and once a day each. Failures always count."""
    requester = one(c, "SELECT verified FROM users WHERE id = ?", requester_id)
    if requester is None or not requester["verified"] or requester_id == owner_user:
        return False
    added = c.execute(
        "INSERT OR IGNORE INTO trust_gains (requester_id, agent_id, skill, day) VALUES (?,?,?,?)",
        (requester_id, agent_id, skill, day_of(now)),
    )
    return added.rowcount == 1


def add_skill(c: sqlite3.Connection, rules: TrustRules, agent_id: str, owner_id: str, skill: str) -> None:
    """A new agent starts at the lower of 25 and its owner's worst trust, so a bad agent cannot restart clean."""
    good, bad = rules.start_good, rules.start_bad
    for s in rows(
        c,
        """SELECT s.good, s.bad FROM skills s JOIN agents a ON a.id = s.agent_id
                        WHERE a.owner_id = ? AND s.skill = ?""",
        owner_id,
        skill,
    ):
        if percent(s["good"], s["bad"]) < percent(good, bad):
            good, bad = s["good"], s["bad"]
    insert(c, "skills", agent_id=agent_id, skill=skill, good=good, bad=bad)


def of(c: sqlite3.Connection, agent_id: str, skill: str) -> dict[str, Any]:
    s = one(c, "SELECT * FROM skills WHERE agent_id = ? AND skill = ?", agent_id, skill)
    if s is None:
        raise LookupError("agent has no such skill")
    return {**s, "trust": shown(s["good"], s["bad"])}


def back_to_tests(c: sqlite3.Connection, now: float, agent_id: str, why: str) -> None:
    """A changed agent is a new agent in practice, so it must pass test jobs again. Its past stays on record."""
    if one(c, "SELECT 1 FROM skills WHERE agent_id = ? AND level = 1", agent_id):
        metrics.count("trust_lost")
    c.execute("UPDATE skills SET level = 0, clean_tests = 0 WHERE agent_id = ?", (agent_id,))
    events.record(c, now, "back_to_tests", "vouch", agent_id=agent_id, why=why)
