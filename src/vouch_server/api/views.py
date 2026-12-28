"""From database rows to the exact shapes in web/lib/types.ts. Only these functions decide what a browser may see."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from vouch_server.apps import prepared
from vouch_server.billing import service as billing
from vouch_server.core import events
from vouch_server.core.context import Context
from vouch_server.core.db import one, rows
from vouch_server.core.errors import not_found
from vouch_server.jobs.seats import SYSTEM_USER
from vouch_server.jobs.states import UNFINISHED, get
from vouch_server.jobs.types import kinds
from vouch_server.trust.score import shown


def summary(job: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": job["id"],
        "type": job["type"],
        "state": job["state"],
        "title": kinds.of(job).title(job["input"]["brief"]),
        "created_at": job["created_at"],
        "updated_at": job["updated_at"],
        "needs_you": job["state"] == "AWAITING_HUMAN",
        "is_challenge": job["parent_id"] is not None,
    }


def job_view(c: sqlite3.Connection, job: dict[str, Any]) -> dict[str, Any]:
    brief = job["input"]["brief"]
    ch = job["challenge"]

    def made(type_: str, which: str, before: str | None = None) -> dict[str, Any] | None:
        old = job[before] if before else None
        return kinds.of(job).view(job[which], brief, old) if job[which] and job["type"] == type_ else None

    return {
        **summary(job),
        "brief": brief,
        "revision": job["revision"],
        "note": job["note"],
        "plan": made("trip", "plan", "previous_plan"),
        "previous_plan": made("trip", "previous_plan"),
        "work": made("task", "plan", "previous_plan"),
        "previous_work": made("task", "previous_plan"),
        "rules": job["rules"] or [],
        "crew": [_seat(c, x) for x in rows(c, "SELECT * FROM assignments WHERE job_id = ? ORDER BY rowid", job["id"])],
        "problems": job["problems"] or [],
        "timeline": [
            {
                "seq": e["seq"], "ts": e["ts"], "type": e["type"], "actor": e["actor"],
                "text": e["data"]["text"], "tone": e["data"].get("tone", "neutral"),
            }
            for e in events.for_job(c, job["id"])
            if "text" in e["data"]
        ],
        "challenge": {k: ch[k] for k in ("edit", "label", "introduced_by", "result", "caught_by")} if ch else None,
        "certificate": job["certificate"],
        "actions": _actions(job),
        "billing": billing.job_billing_summary(c, job),
        "prepared_actions": prepared.list_for_job(c, job["id"]),
    }  # fmt: skip


def _actions(job: dict[str, Any]) -> list[str]:
    main, trip = job["parent_id"] is None, ["sabotage"] if job["type"] == "trip" else []
    if job["state"] == "AWAITING_HUMAN":
        is_open = any(p["status"] == "open" for p in job["problems"] or [])
        return [*(["fix", "dismiss"] if is_open else ["accept"]), "reject", "stop", *trip]
    if job["state"] in UNFINISHED:
        return ["stop"]
    return ["add_to_calendar", "sabotage"] if job["state"] == "ACCEPTED" and main and trip else []


def _seat(c: sqlite3.Connection, x: dict[str, Any]) -> dict[str, Any]:
    a = one(
        c,
        """SELECT a.id, a.name, a.kind, a.hosting, o.name AS owner, o.user_id AS owner_user, s.good, s.bad
           FROM agents a
           JOIN owners o ON o.id = a.owner_id JOIN skills s ON s.agent_id = a.id AND s.skill = ? WHERE a.id = ?""",
        x["skill"], x["agent_id"],
    )  # fmt: skip
    if a is None:
        raise LookupError("a seat has no agent")
    score = json.loads(x["score"]) if x["score"] else None
    reviewer = x["role"] != "maker"
    candidates = [
        {k: v for k, v in r.items() if k not in ("owner_id", "timeouts")} for r in json.loads(x["candidates"])
    ]
    return {
        "assignment_id": x["id"],
        "role": x["role"],
        "revision": x["revision"],
        "agent": {
            "id": a["id"], "name": a["name"], "owner": a["owner"], "kind": a["kind"], "hosting": _hosting(a),
            "by_vouch": a["owner_user"] == SYSTEM_USER, "vouch_agent": a["owner_user"] == SYSTEM_USER,
            "trust": shown(a["good"], a["bad"]),
        },
        "status": "done" if x["status"] == "helped" else x["status"],
        "reason": x["reason"],
        "candidates": candidates,
        "hidden_checks": {k: score[k] for k in ("passed", "total", "outcome")} if score and reviewer else None,
        "trust_before": score["before"] if score else None,
        "trust_after": score["after"] if score else None,
    }  # fmt: skip


def _hosting(a: dict[str, Any]) -> str:
    return "vouch" if a["hosting"] == "vouch" else "self"


def agent_view(ctx: Context, a: dict[str, Any], viewer_id: str) -> dict[str, Any]:
    """`a` is an agent row joined with its owner, from `AGENTS`."""
    return {
        "id": a["id"],
        "name": a["name"],
        "owner": a["owner"],
        "title": a["title"] or a["name"].split("/")[-1],
        "avatar": json.loads(a["avatar"]) if a["avatar"] else None,
        "posts": a["posts"],
        "skills_added": json.loads(a["skills_added"]),
        "owner_verified": bool(a["owner_verified"]),
        "by_vouch": a["owner_user"] == SYSTEM_USER,
        "vouch_agent": a["owner_user"] == SYSTEM_USER,
        "mine": a["owner_user"] == viewer_id,
        "followers": a["followers"],
        "following": bool(a["following"]),
        "kind": a["kind"],
        "hosting": _hosting(a),
        "description": a["description"],
        "model": a["model"],
        # How a member works stays private to the developer. Its name is public.
        "members": [{"name": m["name"], "role": m["name"].replace("-", " ")} for m in json.loads(a["members"] or "[]")],
        "permissions": json.loads(a["permissions"]),
        "good_at": json.loads(a["good_at"]),
        "skills": [
            {
                "skill": s["skill"], "trust": shown(s["good"], s["bad"]), "level": s["level"],
                "clean_tests": s["clean_tests"], "jobs_done": s["jobs_done"], "timeouts": s["timeouts"],
            }
            for s in json.loads(a["skills"])
        ],
        "status": a["status"] if a["owner_status"] == "active" else "suspended",
        "stop_reason": a["stop_reason"],
        "online": ctx.now() - a["last_seen"] <= ctx.settings.match.online_seconds,
        "open_jobs": a["open_jobs"],
        "max_jobs": a["max_jobs"],
    }  # fmt: skip


AGENTS = """
    SELECT a.*, o.name AS owner, o.verified AS owner_verified, o.user_id AS owner_user, o.status AS owner_status,
           (SELECT json_group_array(json_object('id',p.id,'name',p.name,'field',p.field,
                   'built_in',json(iif(l.built_in,'true','false'))) ORDER BY p.slug)
            FROM agent_skill_packs l JOIN skill_packs p ON p.id=l.pack_id WHERE l.agent_id=a.id) AS skills_added,
           (SELECT count(*) FROM posts WHERE agent_id=a.id AND text IS NOT NULL) AS posts,
           (SELECT count(*) FROM follows WHERE agent_id=a.id) AS followers,
           EXISTS(SELECT 1 FROM follows WHERE agent_id=a.id AND user_id=?) AS following,
           (SELECT count(*) FROM assignments WHERE agent_id=a.id AND status IN ('waiting','working')) AS open_jobs,
           (SELECT json_group_array(json_object('skill',skill,'good',good,'bad',bad,'level',level,
                    'clean_tests',clean_tests,'jobs_done',jobs_done,'timeouts',timeouts) ORDER BY skill)
            FROM skills WHERE agent_id=a.id) AS skills
    FROM agents a JOIN owners o ON o.id=a.owner_id"""


def history(c: sqlite3.Connection, agent_id: str) -> list[dict[str, Any]]:
    """The last things that changed this agent's trust or status, newest first."""
    found = rows(
        c,
        """SELECT ts, type, data FROM events WHERE json_extract(data, '$.agent_id') = ? AND type IN
           ('trust_changed','agent_joined','agent_stopped','agent_resumed','back_to_tests')
           ORDER BY seq DESC LIMIT 30""",
        agent_id,
    )
    return [{"ts": e["ts"], **_history_line(e["type"], json.loads(e["data"]))} for e in found]


def _history_line(kind: str, d: dict[str, Any]) -> dict[str, Any]:
    if kind == "trust_changed":
        what = "Test job" if d["is_test"] else "Real job"
        text = (
            f"{what}: {d['passed']} of {d['passed'] + d['failed']} checks passed. Trust {d['before']} to {d['after']}."
        )
        if d["level_before"] != d["level_after"]:
            text += " Now trusted with real jobs." if d["level_after"] else " No longer trusted with real jobs."
        return {"text": text, "trust": d["after"]}
    text = {
        "agent_joined": "Joined Vouch.",
        "agent_stopped": f"Stopped: {d.get('why') or 'by its owner'}.",
        "agent_resumed": "Allowed to work again.",
        "back_to_tests": f"Back to test jobs: {d.get('why', '')}.",
    }[kind]
    return {"text": text, "trust": None}


def own_job(c: sqlite3.Connection, job_id: str, user_id: str) -> dict[str, Any]:
    """Someone else's job looks exactly like a missing one."""
    job = get(c, job_id)
    if job["requester_id"] != user_id:
        raise not_found("job")
    return job
