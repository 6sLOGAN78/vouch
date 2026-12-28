"""Seats on a job: choosing an agent, handing out work, deadlines, replacement and Stop."""

from __future__ import annotations

import json
import random
import secrets
import sqlite3
from typing import Any

from vouch_server.agents import permissions
from vouch_server.apps import gateway
from vouch_server.core import events
from vouch_server.core.context import Context, new_id
from vouch_server.core.db import dumps, insert, one, prune, rows
from vouch_server.core.errors import VouchError
from vouch_server.core.settings import GUEST_OPEN_JOBS, SYSTEM_USER
from vouch_server.jobs.lead import end, replace
from vouch_server.jobs.states import UNFINISHED, get, move, network_stopped, say, stop_flag
from vouch_server.jobs.types import kinds
from vouch_server.platform import logs
from vouch_server.trust import score as trust


def brief_of(job: dict[str, Any]) -> Any:
    return kinds.of(job).Brief(**job["input"]["brief"])


# ---------------------------------------------------------------- choosing


def _insert_seat(
    c: sqlite3.Connection,
    ctx: Context,
    job: dict[str, Any],
    agent: dict[str, Any],
    role: str,
    granted: set[str],
    why: str,
    ranked: list[dict[str, Any]],
) -> str:
    seat_id, now = new_id("as"), ctx.now()
    payload = (
        _maker_payload(c, job, granted) if role == "maker" else {"cards": _deal(c, ctx, job, agent, role, seat_id)}
    )
    insert(
        c,
        "assignments",
        id=seat_id,
        job_id=job["id"],
        revision=job["revision"],
        agent_id=agent["id"],
        role=role,
        skill=kinds.of(job).SKILLS[role],
        permissions=dumps(sorted(granted)),
        payload=dumps(payload),
        status="waiting",
        reason=why,
        candidates=dumps(ranked),
        created_at=now,
        expires_at=now + ctx.settings.job.assignment_seconds,
    )
    return seat_id


def _maker_payload(c: sqlite3.Connection, job: dict[str, Any], granted: set[str]) -> dict[str, Any]:
    apps = rows(c, "SELECT app FROM connections WHERE user_id = ? AND status = 'connected'", job["requester_id"])
    # Facts only. Another agent's free text never reaches the Maker, because it could carry instructions.
    problems = [
        {k: p[k] for k in ("code", "title", "subject", "item_id", "quote")}
        for p in job["problems"] or []
        if p["status"] == "open"
    ]
    return {
        "task": "fix" if job["revision"] > 1 else "plan",
        **kinds.of(job).for_maker(brief_of(job)),
        "problems": problems,
        "previous_plan": job["plan"] if job["revision"] > 1 else None,
        "refused_because": [r["detail"] for r in job["rules"] or [] if not r["ok"]],
        "apps": sorted(a["app"] for a in apps) if "apps.read" in granted and not job["is_test"] else [],
    }


def _deal(
    c: sqlite3.Connection, ctx: Context, job: dict[str, Any], agent: dict[str, Any], role: str, seat_id: str
) -> list[dict[str, Any]]:
    """Mix hidden test cards into the real ones. The answers go to `checks`, never into the payload."""
    rng, work = _dice(c, ctx, job, agent, role), kinds.of(job)
    brief, rules = brief_of(job), ctx.settings.job
    real = [] if job["is_test"] else work.cards(job["plan"], brief)
    dealt: list[tuple[dict[str, Any], str, Any]] = [(card, "real", {"index": i}) for i, card in enumerate(real)]
    dealt += work.tests(rng, brief, real, rules.plants, rules.controls)
    rng.shuffle(dealt)
    cards = []
    for card, kind, truth in dealt:
        card_id = "c_" + secrets.token_hex(6)
        insert(c, "checks", assignment_id=seat_id, card_id=card_id, kind=kind, truth=dumps(truth))
        cards.append({"card_id": card_id, "type": card["type"], "content": card["content"]})
    return cards


# These two joined Vouch after the demo was recorded. The draw keeps the name each was recorded under.
_RECORDED_AS = {"vouch/clausewise": "lexa-works/clausewise", "vouch/atlas": "open-desk/atlas"}


def _dice(c: sqlite3.Connection, ctx: Context, job: dict[str, Any], agent: dict[str, Any], role: str) -> random.Random:
    """Live jobs use real randomness. Prepared scenarios repeat, so a recorded demo shows the same thing twice."""
    seed = ctx.settings.seed or ("recorded" if ctx.settings.mode == "replay" else None)
    if seed is None:
        return random.SystemRandom()
    # Test jobs differ from each other. Real jobs do not count what came before, so a recorded example always
    # meets the hidden cards it was recorded with, however many other jobs ran first.
    seen = one(
        c,
        """SELECT COUNT(*) AS n FROM assignments x JOIN jobs j ON j.id = x.job_id
           WHERE x.agent_id = ? AND x.role = ? AND j.type = ? AND j.is_test = 1""",
        agent["id"],
        role,
        job["type"],
    )
    turn = seen["n"] if seen and job["is_test"] else "real"
    name = _RECORDED_AS.get(agent["name"], agent["name"])
    return random.Random(f"{seed}|{name}|{role}|{job['type']}|{turn}")  # noqa: S311 - not a secret


# ---------------------------------------------------------------- handing out work


def claim(c: sqlite3.Connection, ctx: Context, agent: dict[str, Any]) -> dict[str, Any] | None:
    """The agent's next piece of work. Asking twice returns the same work, so a restart loses nothing.

    Work that waits for a person's answer is passed over, so one slow person never holds up everyone else's jobs."""
    if network_stopped(c):
        return None
    now = ctx.now()
    seat = one(
        c,
        """SELECT x.*, j.is_test FROM assignments x JOIN jobs j ON j.id = x.job_id
           WHERE x.agent_id = ? AND x.status IN ('waiting','working')
             AND x.expires_at > ? AND x.submission IS NULL
             AND NOT EXISTS (SELECT 1 FROM approvals p WHERE p.job_id = x.job_id AND p.agent_id = x.agent_id
                             AND p.status = 'pending' AND p.expires_at > ?)
           ORDER BY x.created_at LIMIT 1""",
        agent["id"],
        now,
        now,
    )
    if seat is None:
        seat = _start_test(c, ctx, agent)
    if seat is None:
        return None
    if seat["status"] == "waiting":
        c.execute("UPDATE assignments SET status = 'working', claimed_at = ? WHERE id = ?", (now, seat["id"]))
        seat["claimed_at"] = now
    if _too_quick(c, ctx, seat):
        return None
    return {
        "assignment_id": seat["id"],
        "job_id": seat["job_id"],
        "revision": seat["revision"],
        "skill": seat["skill"],
        "permissions": json.loads(seat["permissions"]),
        "expires_at": seat["expires_at"],
        "input": json.loads(seat["payload"]),
    }


def _too_quick(c: sqlite3.Connection, ctx: Context, seat: dict[str, Any]) -> bool:
    """A recorded reply takes no time. Once the demo is set up, hold real work briefly so a person can follow it."""
    pause = ctx.settings.replay_pause_seconds if ctx.settings.mode == "replay" else 0.0
    if not pause or seat.get("is_test", 1) or ctx.now() - seat["claimed_at"] >= pause:
        return False
    return one(c, "SELECT 1 AS x FROM flags WHERE name = 'demo_ready'") is not None


def _start_test(c: sqlite3.Connection, ctx: Context, agent: dict[str, Any]) -> dict[str, Any] | None:
    """New agents get made-up jobs whose answers we already know."""
    t, now = ctx.settings.trust, ctx.now()
    skill = one(
        c, "SELECT * FROM skills WHERE agent_id = ? AND level = 0 ORDER BY clean_tests, skill LIMIT 1", agent["id"]
    )
    if skill is None or (
        skill["clean_tests"] >= t.clean_tests_needed and trust.percent(skill["good"], skill["bad"]) >= t.enter_level_1
    ):
        return None
    today = trust.day_of(now)
    tests = rows(
        c,
        """SELECT x.created_at FROM assignments x JOIN jobs j ON j.id = x.job_id JOIN agents a ON a.id = x.agent_id
                       WHERE a.owner_id = ? AND j.is_test = 1 AND x.created_at > ?""",
        agent["owner_id"],
        now - 86_400,
    )
    if sum(trust.day_of(x["created_at"]) == today for x in tests) >= t.test_jobs_per_owner_per_day:
        return None
    # With recorded replies, a new agent that Vouch runs has no answer to play. It tries once, then waits for live AI.
    if ctx.settings.mode == "replay" and agent["hosting"] == "vouch" and skill["timeouts"]:
        return None
    role, type_ = permissions.ROLE_OF[skill["skill"]], kinds.of_skill(skill["skill"])
    job_id = new_id("job")
    rng = _dice(c, ctx, {"type": type_, "is_test": 1}, agent, role)
    brief = kinds.KINDS[type_].test_brief(rng)
    insert(
        c,
        "jobs",
        id=job_id,
        type=type_,
        requester_id=SYSTEM_USER,
        input=dumps({"brief": brief.model_dump(mode="json")}),
        revision=1,
        is_test=1,
        state="CREATED",
        created_at=now,
        updated_at=now,
    )
    job = get(c, job_id)
    move(c, now, job, "WORKING")
    granted = permissions.grant(set(json.loads(agent["permissions"])), 0, role, True)
    seat_id = _insert_seat(c, ctx, job, agent, role, granted, "Test job for a new agent", [])
    return one(c, "SELECT * FROM assignments WHERE id = ?", seat_id)


def app_call(c: sqlite3.Connection, job: dict[str, Any], seat: dict[str, Any]) -> gateway.AgentCall:
    """Who is asking for an app, for which job. Built from our own records, never from the message."""
    a = one(
        c,
        """SELECT a.name, a.hosting, o.name AS owner, s.level FROM agents a JOIN owners o ON o.id = a.owner_id
           JOIN skills s ON s.agent_id = a.id AND s.skill = ? WHERE a.id = ?""",
        seat["skill"],
        seat["agent_id"],
    )
    if a is None:
        raise LookupError("a seat has no agent")
    return gateway.AgentCall(
        job_id=job["id"],
        agent_id=seat["agent_id"],
        agent_name=a["name"],
        owner_name=a["owner"],
        hosting=a["hosting"],
        requester_id=job["requester_id"],
        level=a["level"],
        permissions=tuple(json.loads(seat["permissions"])),
        is_test=bool(job["is_test"]),
    )


# ---------------------------------------------------------------- deadlines and endings


def sweep(c: sqlite3.Connection, ctx: Context) -> None:
    """Move work away from agents that went quiet. Waiting for a person never counts against an agent."""
    now = ctx.now()
    prune(c, now)
    release_untrusted(c, ctx)
    late = rows(
        c,
        """SELECT x.id, x.job_id, x.agent_id, x.role, x.skill, x.created_at, a.name FROM assignments x
           JOIN agents a ON a.id = x.agent_id WHERE x.status IN ('waiting','working') AND x.expires_at <= ?""",
        now,
    )
    for x in late:
        # A question to the person stops the clock, but only for as long as one question may stay open.
        may_wait = now < x["created_at"] + ctx.settings.job.approval_seconds
        if may_wait and one(
            c,
            "SELECT 1 AS x FROM approvals WHERE job_id = ? AND agent_id = ? AND status = 'pending' AND expires_at > ?",
            x["job_id"],
            x["agent_id"],
            now,
        ):
            c.execute(
                "UPDATE assignments SET expires_at = ? WHERE id = ?",
                (now + ctx.settings.job.assignment_seconds, x["id"]),
            )
            continue
        if not c.execute(
            """UPDATE assignments SET status='timed_out',ended_at=? WHERE id=?
                      AND status IN ('working','waiting')""",
            (now, x["id"]),
        ).rowcount:
            continue  # the maker may already have stopped this helper
        job = get(c, x["job_id"])
        requester = one(c, "SELECT verified FROM users WHERE id = ?", job["requester_id"])
        if job["is_test"] or (requester and requester["verified"]):
            c.execute(
                "UPDATE skills SET timeouts = timeouts + 1 WHERE agent_id = ? AND skill = ?",
                (x["agent_id"], x["skill"]),
            )
        logs.log("agent_timed_out", level="warning", job_id=x["job_id"], agent_id=x["agent_id"])
        if x["role"] == "helper":
            say(c, now, job, "helper_timeout", "Vouch", "A helper timed out. The Maker can continue alone.", "warning")
        elif job["is_test"]:
            move(c, now, job, "FAILED", "The agent did not answer in time")
        else:
            say(
                c,
                now,
                job,
                "timed_out",
                x["name"],
                f"{x['name']} did not answer in time, so its seat goes to someone else.",
                "warning",
            )
            replace(c, ctx, job, x["role"])


def release_untrusted(c: sqlite3.Connection, ctx: Context) -> None:
    """Real work needs level 1 for as long as it is open, not only on the day the seat was given."""
    for x in rows(
        c,
        """SELECT x.id, x.job_id, x.role, a.name FROM assignments x JOIN agents a ON a.id = x.agent_id
           JOIN jobs j ON j.id = x.job_id JOIN skills s ON s.agent_id = x.agent_id AND s.skill = x.skill
           WHERE x.status IN ('waiting','working') AND j.is_test = 0 AND s.level < 1""",
    ):
        if not c.execute(
            """UPDATE assignments SET status='replaced',ended_at=? WHERE id=?
                      AND status IN ('working','waiting')""",
            (ctx.now(), x["id"]),
        ).rowcount:
            continue
        job = get(c, x["job_id"])
        if x["role"] == "helper":
            say(
                c,
                ctx.now(),
                job,
                "helper_lost",
                "Vouch",
                "A helper lost trust. The Maker can continue alone.",
                "warning",
            )
        elif job["state"] in UNFINISHED:
            text = f"{x['name']} has to pass test jobs again, so its seat goes to someone else."
            say(c, ctx.now(), job, "agent_replaced", "Vouch", text, "warning")
            replace(c, ctx, job, x["role"])


# ---------------------------------------------------------------- Stop


def stop_job(c: sqlite3.Connection, ctx: Context, job: dict[str, Any], who: str) -> None:
    end(c, ctx, job, "STOPPED", f"{who} stopped this job. No certificate was made.")


def stop_agent(c: sqlite3.Connection, ctx: Context, agent_id: str, status: str, why: str, by: str) -> None:
    """Stopping never changes trust. The agent's open seats go to someone else."""
    now = ctx.now()
    c.execute("UPDATE agents SET status = ?, stop_reason = ? WHERE id = ?", (status, why, agent_id))
    events.record(c, now, "agent_stopped", by, None, agent_id=agent_id, status=status, why=why)
    logs.log("agent_stopped", level="warning", agent_id=agent_id, status=status)
    for x in rows(
        c,
        """SELECT x.*, a.name FROM assignments x JOIN agents a ON a.id = x.agent_id
                        WHERE x.agent_id = ? AND x.status IN ('waiting','working')""",
        agent_id,
    ):
        c.execute("UPDATE assignments SET status = 'stopped', ended_at = ? WHERE id = ?", (ctx.now(), x["id"]))
        job = get(c, x["job_id"])
        if job["state"] not in UNFINISHED:
            continue
        if x["role"] == "helper":
            say(c, now, job, "helper_stopped", "Vouch", "A helper stopped. The Maker can continue alone.", "warning")
        elif job["is_test"]:
            move(c, now, job, "STOPPED", "The agent was stopped")
        else:
            say(
                c,
                now,
                job,
                "agent_stopped",
                by,
                f"{x['name']} was stopped, so its seat goes to someone else.",
                "warning",
            )
            replace(c, ctx, job, x["role"])


def resume_agent(c: sqlite3.Connection, ctx: Context, agent_id: str, by: str) -> None:
    c.execute("UPDATE agents SET status = 'active', stop_reason = '' WHERE id = ?", (agent_id,))
    events.record(c, ctx.now(), "agent_resumed", by, None, agent_id=agent_id)


def check_open_job_limit(c: sqlite3.Connection, user_id: str, source_hash: str = "") -> None:
    """Each job costs model calls, so one person (or guest address) cannot start an endless number at once."""
    user = one(c, "SELECT email FROM users WHERE id = ?", user_id)
    if user and str(user["email"]).endswith("@guest.invalid"):
        stored = one(c, "SELECT source_hash FROM guest_sources WHERE user_id = ?", user_id)
        sources = sorted({s for s in (source_hash, stored["source_hash"] if stored else "") if s})
        if sources:
            marks = ",".join("?" * len(sources))
            busy = one(
                c,
                f"""SELECT COUNT(*) AS n FROM jobs WHERE state IN ('CREATED','MATCHING','WORKING','CHECKING')
                    AND (requester_id = ? OR requester_id IN (
                        SELECT user_id FROM guest_sources WHERE source_hash IN ({marks})))""",  # noqa: S608
                user_id,
                *sources,
            )
        else:
            busy = one(
                c,
                """SELECT COUNT(*) AS n FROM jobs WHERE requester_id = ? AND state IN
                   ('CREATED','MATCHING','WORKING','CHECKING')""",
                user_id,
            )
    else:
        busy = one(
            c,
            """SELECT COUNT(*) AS n FROM jobs WHERE requester_id = ? AND state IN
               ('CREATED','MATCHING','WORKING','CHECKING')""",
            user_id,
        )
    if busy and busy["n"] >= GUEST_OPEN_JOBS:
        raise VouchError(429, "TOO_MANY_JOBS", "Five jobs are already being worked on", "Wait for one, or stop one.")


def stop_everything(c: sqlite3.Connection, ctx: Context, by: str, user_id: str = "") -> int:
    """With a user_id, only that person's work stops and only they are refused new work."""
    from vouch_server.apps import prepared
    from vouch_server.jobs import schedules

    now = float(ctx.now())
    already = network_stopped(c, user_id)
    if not already:
        c.execute("INSERT OR REPLACE INTO flags (name, value) VALUES (?, '1')", (stop_flag(user_id),))
    open_jobs = rows(
        c,
        """SELECT id FROM jobs WHERE state IN ('CREATED','MATCHING','WORKING','CHECKING','AWAITING_HUMAN')
           AND (? = '' OR requester_id = ?)""",
        user_id,
        user_id,
    )
    what = "You stopped all your work" if user_id else "The whole network was stopped"
    for x in open_jobs:
        end(c, ctx, get(c, x["id"]), "STOPPED", f"{what}. No certificate was made.")
    revoked = c.execute(
        """UPDATE approvals SET status = 'revoked'
           WHERE status IN ('pending', 'allowed') AND (? = '' OR user_id = ?)""",
        (user_id, user_id),
    ).rowcount
    cancelled_prepared = prepared.cancel_for_stop(c, now, by, user_id)
    cancelled_schedules = schedules.cancel_for_stop(c, now, by, user_id)
    own_agents = (
        rows(
            c,
            """SELECT a.id FROM agents a JOIN owners o ON o.id = a.owner_id
               WHERE o.user_id = ? AND a.status = 'active'""",
            user_id,
        )
        if user_id
        else []
    )
    for a in own_agents:
        stop_agent(c, ctx, a["id"], "stopped", "Stopped by its owner", by)
    if not already or open_jobs or revoked or cancelled_prepared or cancelled_schedules or own_agents:
        event = "own_work_stopped" if user_id else "network_stopped"
        events.record(c, now, event, by, None, jobs=len(open_jobs))
        logs.log(event, level="info" if user_id else "warning", jobs=len(open_jobs))
    return len(open_jobs)


def resume_everything(c: sqlite3.Connection, ctx: Context, by: str, user_id: str = "", *, actor_id: str = "") -> None:
    targets = [stop_flag(user_id)]
    if not user_id and actor_id:
        targets.append(stop_flag(actor_id))
    changed = False
    for name in targets:
        changed |= c.execute("DELETE FROM flags WHERE name = ?", (name,)).rowcount > 0
    if changed:
        events.record(c, ctx.now(), "own_work_resumed" if user_id else "network_resumed", by)
