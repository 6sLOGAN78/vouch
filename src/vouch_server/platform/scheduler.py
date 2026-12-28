"""APScheduler wakes each process. A per-job lock and a durable due time choose one winner."""

import re
import time
from collections.abc import Callable
from contextlib import nullcontext
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import portalocker
from apscheduler.schedulers.background import BackgroundScheduler  # type: ignore[import-untyped]
from apscheduler.triggers.cron import CronTrigger  # type: ignore[import-untyped]
from apscheduler.triggers.interval import IntervalTrigger  # type: ignore[import-untyped]

from vouch_server.core import db, errors
from vouch_server.core.context import Context
from vouch_server.mail import delivery, outbox
from vouch_server.platform import logs


def cleanup(ctx: Context) -> None:
    now = ctx.now()
    with ctx.db.tx() as c:
        db.prune(c, now)
        c.execute("DELETE FROM mail_outbox WHERE expires_at<?", (now - 30 * outbox.DAY,))
        c.execute("DELETE FROM scheduler_runs WHERE ended_at<?", (now - 7 * outbox.DAY,))


def backup(ctx: Context) -> None:
    source = Path(ctx.settings.db_path).resolve()
    directory = source.with_name(source.name + ".backups")
    directory.mkdir(mode=0o700, exist_ok=True)
    db.backup(source, directory / f"nightly-{time.time_ns()}.db")
    copies = sorted(p for p in directory.iterdir() if re.fullmatch(r"nightly-\d{19}\.db", p.name))
    for old in copies[: -ctx.settings.backup_keep]:
        old.unlink()


def reflect(ctx: Context) -> None:
    if ctx.memory:
        ctx.memory.reflect()


def _interval(seconds: float) -> IntervalTrigger:
    return IntervalTrigger(seconds=seconds, start_date=datetime.fromtimestamp(0, UTC), timezone=UTC)


class Scheduler:
    def __init__(self, ctx: Context):
        self.ctx = ctx
        self.engine = BackgroundScheduler(
            timezone=UTC, job_defaults={"coalesce": True, "max_instances": 1, "misfire_grace_time": None}
        )
        settings = ctx.settings
        self.disk = settings.db_path != ":memory:"
        self.jobs: dict[str, tuple[Any, Callable[[Context], None], bool]] = {
            "outbox": (_interval(10), delivery.deliver, settings.mail_enabled),
            "weekly_summary": (
                CronTrigger(day_of_week="mon", hour=8, timezone=UTC),
                outbox.weekly_summary,
                settings.mail_enabled,
            ),
            "cleanup": (_interval(3600), cleanup, True),
            "backup": (CronTrigger(hour=2, timezone=UTC), backup, self.disk),
            "reflect": (_interval(settings.memory_reflect_seconds), reflect, True),
        }
        with ctx.db.tx() as c:
            for name in self.jobs:
                c.execute("INSERT OR IGNORE INTO scheduler_jobs VALUES(?,?)", (name, self._next(name, ctx.now())))

    def _next(self, name: str, now: float) -> float:
        after = datetime.fromtimestamp(now, UTC) + timedelta(microseconds=1)
        return float(self.jobs[name][0].get_next_fire_time(None, after).timestamp())

    def start(self) -> None:
        for item in self.list_jobs():
            if item["enabled"]:
                name = item["name"]
                self.engine.add_job(self._tick, self.jobs[name][0], id=name, args=(name,))
                if item["next_run"] <= self.ctx.now():
                    # One immediate wake-up for any number of missed slots, then the regular UTC schedule.
                    self.engine.add_job(self._tick, args=(name,))
        self.engine.start()

    def close(self) -> None:
        self.engine.shutdown(wait=True)

    def list_jobs(self) -> list[dict[str, Any]]:
        with self.ctx.db.tx() as c:
            jobs = db.rows(
                c,
                """SELECT j.name,j.next_run,r.started_at,r.ended_at,r.result
                       FROM scheduler_jobs j LEFT JOIN scheduler_runs r
                       ON r.id=(SELECT max(id) FROM scheduler_runs WHERE name=j.name) ORDER BY j.name""",
            )
        for job in jobs:
            job["enabled"] = self.jobs[job["name"]][2]
            if not job["enabled"]:
                job["next_run"] = None
        return jobs

    def _tick(self, name: str) -> None:
        try:
            if not self.ctx.shutting_down:
                self.run(name, scheduled=True)
        except Exception as exc:
            logs.log("scheduler_failed", "error", task=name, where=logs.where(exc))

    def run(self, name: str, *, scheduled: bool = False) -> dict[str, Any] | None:
        if name not in self.jobs:
            raise errors.not_found("scheduled job")
        if not self.jobs[name][2]:
            raise errors.VouchError(409, "JOB_DISABLED", "This scheduled job is disabled")
        path = Path(self.ctx.settings.db_path).resolve()
        try:
            # OS releases the lock on process death. No timeout can expire mid-backup.
            with portalocker.Lock(f"{path}-{name}.lock", "a", timeout=0) if self.disk else nullcontext():
                return self._run_locked(name, scheduled)
        except portalocker.AlreadyLocked:
            return None

    def _run_locked(self, name: str, scheduled: bool) -> dict[str, Any] | None:
        ctx = self.ctx
        with ctx.db.tx() as c:
            start = ctx.now()
            due = c.execute("SELECT next_run FROM scheduler_jobs WHERE name=?", (name,)).fetchone()[0]
            if scheduled and start < due:
                return None
            if not self.disk and db.one(c, "SELECT 1 FROM scheduler_runs WHERE name=? AND ended_at IS NULL", name):
                return None
            c.execute(
                """UPDATE scheduler_runs SET ended_at=?,result='interrupted'
                         WHERE name=? AND ended_at IS NULL""",
                (start, name),
            )
            next_run = self._next(name, start)
            run_id = c.execute(
                """INSERT INTO scheduler_runs(name,started_at,result,next_run)
                                  VALUES(?,?,'running',?)""",
                (name, start, next_run),
            ).lastrowid
        try:
            self.jobs[name][1](ctx)
            result = "ok"
        except Exception as exc:
            result = "failed"
            logs.log("scheduled_job_failed", "error", task=name, where=logs.where(exc))
        with ctx.db.tx() as c:
            end = ctx.now()
            next_run = self._next(name, end)
            c.execute(
                "UPDATE scheduler_runs SET ended_at=?,result=?,next_run=? WHERE id=?", (end, result, next_run, run_id)
            )
            c.execute("UPDATE scheduler_jobs SET next_run=? WHERE name=?", (next_run, name))
        return {"name": name, "started_at": start, "ended_at": end, "result": result, "next_run": next_run}
