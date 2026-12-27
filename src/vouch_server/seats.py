"""Seats on a job: choosing an agent, handing out work, deadlines, replacement and Stop."""

from __future__ import annotations

import json
import random
import secrets
import sqlite3
from typing import Any

from vouch_server import events, matcher, permissions, trust
from vouch_server.apps import gateway
from vouch_server.context import Context, new_id
from vouch_server.db import dumps, insert, one, rows
from vouch_server.jobtypes import kinds, task
from vouch_server.platform import logs
from vouch_server.platform.notifications import notify
from vouch_server.states import UNFINISHED, get, move, network_stopped, say

SYSTEM_USER = "u_vouch"
ROLE_NAME = {"maker": "Maker", "breaker": "Breaker", "judge": "Judge"}


def brief_of(job: dict[str, Any]) -> Any:
    return kinds.of(job).Brief(**job["input"]["brief"])


# ---------------------------------------------------------------- choosing


def fill(c: sqlite3.Connection, ctx: Context, job: dict[str, Any], role: str, prefer: str | None = None) -> bool:
    """Give a seat to the best agent. Returns False, and ends the job, when nobody qualifies."""
    now, s = ctx.now(), ctx.settings
    seats = rows(
        c,
        """SELECT x.role, x.agent_id, x.status, a.owner_id FROM assignments x
                       JOIN agents a ON a.id = x.agent_id WHERE x.job_id = ?""",
        job["id"],
    )
    gone = {x["agent_id"] for x in seats if x["status"] in ("replaced", "timed_out", "stopped")}
    taken = {x["owner_id"] for x in seats if x["role"] != role and x["agent_id"] not in gone}
    ranked = matcher.candidates(
        c,
        now,
        s,
        skill=kinds.of(job).SKILLS[role],
        requester_id=job["requester_id"],
        taken_owners=taken,
        used_agents=gone,
        field=task.field_of(job["input"]["brief"]["ask"]) if job["type"] == "task" and role == "maker" else "",
    )
    keep = next((r for r in ranked if r["agent_id"] == prefer and r["excluded"] is None), None)
    if keep:
        for r in ranked:
            r["chosen"] = r is keep
        why = "Kept from the last version, so the same agent sees its work through."
    elif ranked and ranked[0]["chosen"]:
        keep, why = ranked[0], matcher.reason(ranked)
    if keep is None:
        end(c, ctx, job, "FAILED", f"No trusted {ROLE_NAME[role]} is free right now. Nothing was charged or booked.")
        return False
    agent = one(c, "SELECT * FROM agents WHERE id = ?", keep["agent_id"])
    assert agent is not None  # noqa: S101 - it came from the same transaction
    granted = permissions.grant(set(json.loads(agent["permissions"])), keep["level"], role, False)
    seat_id = _insert_seat(c, ctx, job, agent, role, granted, why, ranked)
    say(
        c,
        now,
        job,
        "agent_chosen",
        "Vouch",
        f"{keep['name']} joined as {ROLE_NAME[role]}. {why}",
        assignment_id=seat_id,
        agent_id=keep["agent_id"],
        role=role,
    )
    return True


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
        # shortcut: only trips can use connected apps, until general work has a use for one
        "apps": sorted(a["app"] for a in apps)
        if job["type"] == "trip" and "apps.read" in granted and not job["is_test"]
        else [],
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
    return random.Random(f"{seed}|{agent['name']}|{role}|{job['type']}|{turn}")  # noqa: S311 - not a secret


# ---------------------------------------------------------------- handing out work


def claim(c: sqlite3.Connection, ctx: Context, agent: dict[str, Any]) -> dict[str, Any] | None:
    """The agent's next piece of work. Asking twice returns the same work, so a restart loses nothing."""
    if network_stopped(c):
        return None
    now = ctx.now()
    seat = one(
        c,
        """SELECT x.* FROM assignments x WHERE x.agent_id = ? AND x.status IN ('waiting','working')
                     AND x.expires_at > ? AND x.submission IS NULL ORDER BY x.created_at LIMIT 1""",
        agent["id"],
        now,
    )
    if seat is None:
        seat = _start_test(c, ctx, agent)
    if seat is None:
        return None
    if seat["status"] == "waiting":
        c.execute("UPDATE assignments SET status = 'working', claimed_at = ? WHERE id = ?", (now, seat["id"]))
    return {
        "assignment_id": seat["id"],
        "job_id": seat["job_id"],
        "revision": seat["revision"],
        "skill": seat["skill"],
        "permissions": json.loads(seat["permissions"]),
        "expires_at": seat["expires_at"],
        "input": json.loads(seat["payload"]),
    }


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
        c.execute("UPDATE assignments SET status = 'timed_out' WHERE id = ?", (x["id"],))
        c.execute(
            "UPDATE skills SET timeouts = timeouts + 1 WHERE agent_id = ? AND skill = ?", (x["agent_id"], x["skill"])
        )
        logs.log("agent_timed_out", level="warning", job_id=x["job_id"], agent_id=x["agent_id"])
        job = get(c, x["job_id"])
        if job["is_test"]:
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
        c.execute("UPDATE assignments SET status = 'replaced' WHERE id = ?", (x["id"],))
        job = get(c, x["job_id"])
        if job["state"] in UNFINISHED:
            text = f"{x['name']} has to pass test jobs again, so its seat goes to someone else."
            say(c, ctx.now(), job, "agent_replaced", "Vouch", text, "warning")
            replace(c, ctx, job, x["role"])


def replace(c: sqlite3.Connection, ctx: Context, job: dict[str, Any], role: str) -> None:
    """Find a new agent for a seat, at most twice per job."""
    if job["replacements"] >= ctx.settings.job.max_replacements:
        end(
            c,
            ctx,
            job,
            "FAILED",
            "Too many agents had to be replaced, so the job was stopped before anything reached you.",
        )
        return
    c.execute("UPDATE jobs SET replacements = replacements + 1 WHERE id = ?", (job["id"],))
    job["replacements"] += 1
    if job["state"] != "MATCHING":
        move(c, ctx.now(), job, "MATCHING")
    if fill(c, ctx, job, role):
        move(c, ctx.now(), job, "WORKING")


def end(c: sqlite3.Connection, ctx: Context, job: dict[str, Any], state: str, note: str) -> None:
    """Finish a job early. Open work is cancelled and every app permission for it ends."""
    now = ctx.now()
    move(c, now, job, state, note)
    c.execute(
        "UPDATE assignments SET status = 'stopped' WHERE job_id = ? AND status IN ('waiting','working')", (job["id"],)
    )
    gateway.revoke_job(c, job["id"])
    say(c, now, job, state.lower(), "Vouch", note, "bad" if state == "FAILED" else "warning")
    if state == "FAILED" and not job["is_test"]:
        notify(
            c,
            now,
            job["requester_id"],
            "job_failed",
            kinds.of(job).FAILED,
            f"/job/?id={job['id']}",
            f"failed:{job['id']}",
            needs_you=False,
        )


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
        c.execute("UPDATE assignments SET status = 'stopped' WHERE id = ?", (x["id"],))
        job = get(c, x["job_id"])
        if job["state"] not in UNFINISHED:
            continue
        if job["is_test"]:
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


def stop_everything(c: sqlite3.Connection, ctx: Context, by: str) -> int:
    c.execute("INSERT OR REPLACE INTO flags (name, value) VALUES ('stopped', '1')")
    open_jobs = rows(
        c, "SELECT id FROM jobs WHERE state IN ('CREATED','MATCHING','WORKING','CHECKING','AWAITING_HUMAN')"
    )
    for x in open_jobs:
        end(c, ctx, get(c, x["id"]), "STOPPED", "The whole network was stopped. No certificate was made.")
    events.record(c, ctx.now(), "network_stopped", by, None, jobs=len(open_jobs))
    logs.log("network_stopped", level="warning", jobs=len(open_jobs))
    return len(open_jobs)


def resume_everything(c: sqlite3.Connection, ctx: Context, by: str) -> None:
    c.execute("DELETE FROM flags WHERE name = 'stopped'")
    events.record(c, ctx.now(), "network_resumed", by)
