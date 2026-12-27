"""Process-local counters and five-minute request history for the single worker."""

import math
import threading
import time
from collections import Counter, defaultdict, deque
from collections.abc import Callable
from contextvars import ContextVar
from sqlite3 import Connection
from typing import Any

from vouch_server import events
from vouch_server.context import Context
from vouch_server.db import rows
from vouch_server.platform.notifications import notify

clock: ContextVar[Callable[[], float]] = ContextVar("metrics_clock", default=time.time)
_SECURITY = ("bad_signatures", "replays", "app_requests_refused", "sign_in_failures")
_CHECKS = ("checks_passed", "checks_failed", "false_alarms")


class History:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.totals: Counter[str] = Counter()
        self.samples: deque[tuple[float, str, float, bool]] = deque()
        self.since: dict[str, float] = {}
        self.trusted: set[tuple[str, str]] = set()
        self.lost_at: float | None = None

    def prune(self, now: float) -> None:
        while self.samples and self.samples[0][0] <= now - 300:
            self.samples.popleft()

    def add(self, name: str, value: float, error: bool) -> None:
        with self.lock:
            now = clock.get()()
            self.prune(now)
            self.samples.append((now, name, value, error))
            if name == "request_ms":
                self.totals["requests"] += 1
                self.totals["errors"] += int(error)
            else:
                self.totals[name] += int(value)


_history = History()


def count(name: str, n: int = 1, **labels: object) -> None:
    _history.add(name, n, False)


def observe(name: str, value: float, **labels: object) -> None:
    _history.add(name, value, bool(labels.get("error")))


def _percentile(values: list[float], fraction: float) -> float:
    if not values:
        return 0
    return round(sorted(values)[math.ceil(len(values) * fraction) - 1], 2)


def _requests(now: float) -> tuple[dict[str, Any], Counter[str], Counter[str]]:
    with _history.lock:
        _history.prune(now)
        totals = _history.totals.copy()
        samples = list(_history.samples)
    recent: Counter[str] = Counter()
    durations = []
    errors = 0
    buckets: dict[int, dict[str, int]] = {}
    for ts, name, value, error in samples:
        if not now - 300 < ts <= now:
            continue
        if name == "request_ms":
            durations.append(value)
            errors += int(error)
            minute = int(ts // 60) * 60
            bucket = buckets.setdefault(minute, {"ts": minute, "total": 0, "errors": 0})
            bucket["total"] += 1
            bucket["errors"] += int(error)
        elif ts > now - 60:
            recent[name] += int(value)
    requests = {
        "total": totals["requests"],
        "errors": totals["errors"],
        "error_rate": errors / max(1, len(durations)),
        "p50_ms": _percentile(durations, 0.5),
        "p95_ms": _percentile(durations, 0.95),
        "per_minute": list(buckets.values()),
    }
    return requests, totals, recent


def _models(c: Connection, now: float, limit: float) -> dict[str, Any]:
    calls = rows(c, "SELECT * FROM model_calls WHERE ts>=? AND ts<=?", now - now % 86400, now)
    by_model: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for call in calls:
        by_model[call["model"]].append(call)
    return {
        "calls": len(calls),
        "failures": sum(r["status"] not in ("ok", "success", "recorded", "live") for r in calls),
        "tokens_in": sum(r["tokens_in"] for r in calls),
        "tokens_out": sum(r["tokens_out"] for r in calls),
        "cost_usd": sum(r["cost"] for r in calls),
        "limit_usd": limit,
        "by_model": [
            {
                "model": name,
                "calls": len(group),
                "cost_usd": sum(r["cost"] for r in group),
                "p95_ms": _percentile([1000 * r["duration"] for r in group], 0.95),
            }
            for name, group in by_model.items()
        ],
    }


def _jobs(c: Connection, now: float, timeout: float) -> dict[str, int]:
    result = dict.fromkeys(("finished", "failed", "stopped", "waiting", "running", "stuck"), 0)
    states = {
        "ACCEPTED": "finished",
        "DONE": "finished",
        "REJECTED": "finished",
        "FAILED": "failed",
        "STOPPED": "stopped",
        "AWAITING_HUMAN": "waiting",
    }
    for job in rows(
        c,
        """SELECT state,updated_at,EXISTS(SELECT 1 FROM approvals WHERE job_id=jobs.id
                          AND status='pending' AND expires_at>?) AS pending FROM jobs""",
        now,
    ):
        key = states.get(job["state"], "waiting" if job["pending"] else "running")
        result[key] += 1
        if key == "running" and now - job["updated_at"] > timeout:
            result["stuck"] += 1
    return result


def _alerts(
    c: Connection,
    now: float,
    rate: float,
    stuck: int,
    models: dict[str, Any],
    recent: Counter[str],
    trusted: set[tuple[str, str]],
) -> list[dict[str, Any]]:
    active: dict[str, tuple[str, str]] = {}
    if rate > 0.05:
        active["Request failures"] = ("warning", "More than 5% of requests failed in the last five minutes.")
    if stuck:
        active["Stuck jobs"] = ("warning", "At least one running job has missed its deadline.")
    cost, limit = models["cost_usd"], models["limit_usd"]
    if cost >= limit or math.isclose(cost, limit):
        active["Daily cost limit reached"] = ("critical", "The daily model budget is exhausted.")
    elif cost >= 0.8 * limit or math.isclose(cost, 0.8 * limit):
        active["Model spending"] = ("warning", "At least 80% of the daily budget has been used.")
    if sum(recent[name] for name in _SECURITY[:3]) >= 5:
        active["Access refused repeatedly"] = ("warning", "Five or more blocked requests in the last minute.")
    with _history.lock:
        if _history.trusted - trusted or recent["trust_lost"]:
            _history.lost_at = now
        _history.trusted = trusted
        if _history.lost_at is not None and _history.lost_at > now - 300:
            active["Trust lost"] = ("warning", "An agent lost trusted status. Check the network.")
        _history.since = {k: _history.since.get(k, now) for k in active}
        alerts: list[dict[str, Any]] = [
            {"level": level, "title": title, "detail": detail, "since": _history.since[title]}
            for title, (level, detail) in active.items()
        ]
    for admin in rows(c, "SELECT id FROM users WHERE role='admin'"):
        for alert in alerts:
            notify(
                c,
                now,
                admin["id"],
                "alert",
                alert["detail"],
                "/monitoring",
                f"alert:{alert['title']}:{alert['since']}",
                True,
            )
    return alerts


def snapshot(ctx: Context, *, audit: bool = True) -> dict[str, Any]:
    with ctx.db.tx() as c:
        now = ctx.now()
        requests, totals, recent = _requests(now)
        models = _models(c, now, ctx.settings.model.daily_cost_limit_usd)
        jobs = _jobs(c, now, ctx.settings.job.assignment_seconds)
        trusted = {(r["agent_id"], r["skill"]) for r in rows(c, "SELECT agent_id,skill FROM skills WHERE level=1")}
        agents = rows(c, "SELECT status,last_seen FROM agents")
        cutoff = now - ctx.settings.match.online_seconds
        online = sum(a["status"] == "active" and a["last_seen"] >= cutoff for a in agents)
        alerts = _alerts(c, now, requests["error_rate"], jobs["stuck"], models, recent, trusted)
        result: dict[str, Any] = {
            "requests": requests,
            "models": models,
            "jobs": jobs,
            "security": {k: totals[k] for k in _SECURITY},
            "agents": {
                "total": len(agents),
                "online": online,
                "trusted": len({a for a, _ in trusted}),
                **{k: totals[k] for k in _CHECKS},
            },
            "alerts": alerts,
        }
        if audit:
            result["audit_chain_ok"] = events.chain_is_intact(c)
        return result
