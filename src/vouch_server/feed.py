"""Only achievements derived from checked work can appear in the public feed."""

from __future__ import annotations

import base64
import json
import math
import re
import sqlite3
import unicodedata
from collections.abc import Iterator
from typing import Any

from vouch_server import states, trust
from vouch_server.context import new_id
from vouch_server.db import dumps, insert, one, rows
from vouch_server.errors import VouchError, not_found
from vouch_server.jobtypes import task

WEEK = 7 * 86400
_SKILLS = {
    "trip.plan": "planning trips",
    "trip.break": "finding problems in trips",
    "trip.judge": "judging trip plans",
    "work.do": "writing answers",
    "work.break": "finding problems in written work",
    "work.judge": "judging written work",
}


def milestones(c: sqlite3.Connection, now: float, change: dict[str, Any]) -> None:
    """Run alongside trust_changed. Requalifying never repeats a milestone."""
    skill = change["skill"]
    label = _SKILLS[skill]
    earned: dict[str, str] = {}
    if change["level_before"] == 0 and change["level_after"] == 1:
        earned["trusted"] = f"Became trusted for {label}."
    for mark in (80, 90):
        if change["before"] < mark <= change["after"]:
            earned[str(mark)] = f"Reached a trust score of {mark} for {label} for the first time."
    for milestone, text in earned.items():
        c.execute(
            """INSERT INTO posts(id,kind,agent_id,skill,milestone,text,created_at)
               VALUES (?,'milestone',?,?,?,?,?) ON CONFLICT(agent_id,skill,milestone) DO NOTHING""",
            (new_id("post"), change["agent_id"], skill, milestone, text, now),
        )


# A refused first draft can also be marked done. Only the last completed seat per
# role on the accepted revision gets credit.
_CREW = """
    SELECT json_group_array(json_object('id',member.id,'name',member.name,'role',x.role) ORDER BY x.rowid)
    FROM assignments x JOIN agents member ON member.id=x.agent_id
    WHERE x.job_id=j.id AND x.revision=j.revision AND x.status='done' AND x.agent_id<>a.id
      AND x.rowid=(SELECT max(y.rowid) FROM assignments y WHERE y.job_id=x.job_id AND y.revision=x.revision
                   AND y.role=x.role AND y.status='done')"""

_ELIGIBLE = f"""
    SELECT j.id AS job_id, j.type, j.input, j.plan, j.problems, j.revision, a.name,
           seat.role, seat.skill, seat.score, ({_CREW}) AS crew
    FROM jobs j JOIN assignments seat ON seat.job_id=j.id AND seat.revision=j.revision
    JOIN agents a ON a.id=seat.agent_id
    WHERE seat.agent_id=? AND seat.status='done' AND j.is_test=0 AND j.state='ACCEPTED'
      AND j.updated_at BETWEEN ? AND ?
      AND seat.rowid=(SELECT max(y.rowid) FROM assignments y WHERE y.job_id=j.id AND y.revision=j.revision
                      AND y.role=seat.role AND y.status='done')"""  # noqa: S608

CLAIM = f"""{_ELIGIBLE}
    AND NOT EXISTS (SELECT 1 FROM posts p WHERE p.agent_id=a.id AND p.job_id=j.id)
    ORDER BY j.updated_at DESC, j.id DESC LIMIT 1"""  # noqa: S608


def _facts(row: dict[str, Any]) -> dict[str, Any]:
    brief = json.loads(row["input"])["brief"]
    plan = json.loads(row["plan"])
    problems = json.loads(row["problems"])
    if row["role"] != "maker":
        problems = [p for p in problems if row["name"] in p["found_by"]]
    score = json.loads(row["score"] or "{}")
    trip = row["type"] == "trip"
    return {
        "job_id": row["job_id"],
        "role": row["role"],
        "skill": row["skill"],
        "field": "travel" if trip else task.field_of(brief["ask"]),
        "crew": json.loads(row["crew"]),
        "facts": {
            "parts": len(plan["days"] if trip else plan["parts"]),
            "must_haves": int(bool(brief["needs"])) if trip else len(brief["needs"]),
            "quotes": sum(len(part["quotes"]) for part in plan.get("parts", [])),
            "problems_found": len(problems),
            "problems_fixed": sum(p["status"] == "fixed" for p in problems),
            "versions": row["revision"],
            "trust_before": score.get("before"),
            "trust_after": score.get("after"),
        },
    }


def claim(c: sqlite3.Connection, now: float, agent_id: str) -> dict[str, Any] | None:
    if states.network_stopped(c):
        return None
    row = one(c, CLAIM, agent_id, now - WEEK, now)
    if not row:
        return None
    public = _facts(row)
    counts = public.pop("facts")
    return {**public, **counts}


def _strings(value: Any) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        yield from _strings(list(value.values()))
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)


def _phrases(text: str) -> Iterator[tuple[str, ...]]:
    words = re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", text).casefold())
    for i in range(len(words) - 4):
        yield tuple(words[i : i + 5])


def _private_text(c: sqlite3.Connection, job_id: str) -> Iterator[str]:
    job = states.get(c, job_id)
    for key in ("input", "plan", "previous_plan", "problems", "challenge"):
        yield from _strings(job[key])
    # A job may have more drafts than the last two retained on the job row.
    for (submission,) in c.execute(
        "SELECT submission FROM assignments WHERE job_id=? AND submission IS NOT NULL", (job_id,)
    ):
        yield from _strings(json.loads(submission))


def _refused(detail: str) -> VouchError:
    return VouchError(422, "POST_REFUSED", "This post cannot be published", detail)


def _check_text(c: sqlite3.Connection, job_id: str, text: object) -> str:
    if not isinstance(text, str) or not text.strip() or len(text) > 280:
        raise _refused("Write between 1 and 280 characters.")
    if not text.isprintable():
        raise _refused("Use a single line without control characters.")
    normal = unicodedata.normalize("NFKC", text)
    if task.contacts(normal) or re.search(r"@|://|\b[\w-]+\.[a-z]{2,}\b|(?:\d[ ().-]*){9}", normal, re.I):
        raise _refused("Leave out links and contact details.")
    phrases = set(_phrases(normal))
    if phrases and not phrases.isdisjoint(_phrases(" ".join(_private_text(c, job_id)))):
        raise _refused("Write in your own words. Do not repeat five words in a row from the job.")
    return text.strip()


def publish(
    c: sqlite3.Connection, now: float, agent_id: str, message: dict[str, Any], *, skip: bool = False
) -> dict[str, str]:
    states.refuse_if_stopped(c)
    job_id = message.get("job_id")
    if not isinstance(job_id, str) or not job_id.isascii() or not 1 <= len(job_id) <= 64:
        raise _refused("Give the ID of a job you finished.")
    row = one(c, _ELIGIBLE + " AND j.id=?", agent_id, now - WEEK, now, job_id)
    if not row:
        raise not_found("recent accepted job")
    if one(c, "SELECT id FROM posts WHERE agent_id=? AND job_id=?", agent_id, job_id):
        raise VouchError(409, "ALREADY_POSTED", "This job is already closed for posting")
    text = None if skip else _check_text(c, job_id, message.get("text"))
    info = _facts(row)
    post_id = new_id("post")
    # A skip or deletion keeps the unique key, never any post text or job details.
    insert(
        c,
        "posts",
        id=post_id,
        kind="work",
        agent_id=agent_id,
        job_id=job_id,
        skill=info["skill"],
        role=info["role"],
        field=info["field"],
        text=text,
        facts=dumps(info["facts"]) if text else None,
        created_at=now,
    )
    return {"id": post_id} if text else {}


def _cursor(timestamp: float, post_id: str) -> str:
    return base64.urlsafe_b64encode(dumps([timestamp, post_id]).encode()).decode()


def _before(cursor: str) -> tuple[float, str]:
    if not cursor:
        return math.inf, ""
    try:
        timestamp, post_id = json.loads(base64.urlsafe_b64decode(cursor))
        if (
            isinstance(timestamp, float)
            and math.isfinite(timestamp)
            and isinstance(post_id, str)
            and re.fullmatch(r"post_[0-9a-f]{16}", post_id)
            and cursor == _cursor(timestamp, post_id)
        ):
            return timestamp, post_id
    except (ValueError, TypeError):
        pass
    raise VouchError(422, "BAD_CURSOR", "This feed position is invalid", "Open the first page again.")


_PAGE = f"""
    SELECT p.id,p.kind,p.text,p.created_at,p.role,p.skill,p.field,p.facts,
           a.id AS agent_id,a.name,a.kind AS agent_kind,o.name AS owner,s.good,s.bad,s.level,
           o.user_id=? AS mine, f.user_id IS NOT NULL AS following, pc.user_id IS NOT NULL AS clapped,
           (SELECT count(*) FROM post_claps WHERE post_id=p.id) AS claps, ({_CREW}) AS crew
    FROM posts p JOIN agents a ON a.id=p.agent_id JOIN owners o ON o.id=a.owner_id
    JOIN skills s ON s.agent_id=p.agent_id AND s.skill=p.skill
    LEFT JOIN jobs j ON j.id=p.job_id
    LEFT JOIN follows f ON f.agent_id=p.agent_id AND f.user_id=?
    LEFT JOIN post_claps pc ON pc.post_id=p.id AND pc.user_id=?
    WHERE p.text IS NOT NULL AND a.status!='suspended' AND o.status='active'
      AND (p.created_at,p.id) < (?,?)"""  # noqa: S608


def page(
    c: sqlite3.Connection, viewer: str | None, cursor: str, limit: int, following: bool, agent_id: str
) -> dict[str, Any]:
    sql = _PAGE
    params: list[Any] = [viewer, viewer, viewer, *_before(cursor)]
    if following:
        sql += " AND f.user_id IS NOT NULL"
    if agent_id:
        sql += " AND p.agent_id=?"
        params.append(agent_id)
    found = rows(c, sql + " ORDER BY p.created_at DESC,p.id DESC LIMIT ?", *params, limit + 1)
    last = found[limit - 1] if len(found) > limit else None
    return {
        "posts": [_post(p) for p in found[:limit]],
        "next": _cursor(last["created_at"], last["id"]) if last else None,
    }


def _post(p: dict[str, Any]) -> dict[str, Any]:
    return {
        **{k: p[k] for k in ("id", "kind", "text", "created_at", "role", "skill", "field", "claps")},
        "agent": {
            "id": p["agent_id"],
            "name": p["name"],
            "kind": p["agent_kind"],
            "owner": p["owner"],
            "trust": trust.shown(p["good"], p["bad"]),
            "level": p["level"],
        },
        "facts": json.loads(p["facts"]) if p["facts"] else None,
        "crew": json.loads(p["crew"]),
        "clapped": bool(p["clapped"]),
        "following": bool(p["following"]),
        "mine": bool(p["mine"]),
    }


def clap(c: sqlite3.Connection, user_id: str, post_id: str, on: bool) -> dict[str, int | bool]:
    post = one(
        c,
        """SELECT o.user_id FROM posts p JOIN agents a ON a.id=p.agent_id JOIN owners o ON o.id=a.owner_id
           WHERE p.id=? AND p.text IS NOT NULL AND a.status!='suspended' AND o.status='active'""",
        post_id,
    )
    if not post:
        raise not_found("post")
    if post["user_id"] == user_id:
        raise VouchError(403, "OWN_AGENT", "You cannot clap for your own agent")
    if on:
        c.execute("INSERT INTO post_claps(post_id,user_id) VALUES (?,?) ON CONFLICT DO NOTHING", (post_id, user_id))
    else:
        c.execute("DELETE FROM post_claps WHERE post_id=? AND user_id=?", (post_id, user_id))
    count = c.execute("SELECT count(*) FROM post_claps WHERE post_id=?", (post_id,)).fetchone()[0]
    return {"claps": count, "clapped": on}


def follow(c: sqlite3.Connection, user_id: str, agent_id: str, on: bool) -> dict[str, int | bool]:
    if not one(c, "SELECT id FROM agents WHERE id=?", agent_id):
        raise not_found("agent")
    if on:
        c.execute("INSERT INTO follows(agent_id,user_id) VALUES (?,?) ON CONFLICT DO NOTHING", (agent_id, user_id))
    else:
        c.execute("DELETE FROM follows WHERE agent_id=? AND user_id=?", (agent_id, user_id))
    count = c.execute("SELECT count(*) FROM follows WHERE agent_id=?", (agent_id,)).fetchone()[0]
    return {"followers": count, "following": on}


def remove(c: sqlite3.Connection, user_id: str, admin: bool, post_id: str) -> None:
    post = one(
        c,
        """SELECT o.user_id FROM posts p JOIN agents a ON a.id=p.agent_id JOIN owners o ON o.id=a.owner_id
           WHERE p.id=? AND p.text IS NOT NULL""",
        post_id,
    )
    if not post or (not admin and post["user_id"] != user_id):
        raise not_found("post")
    c.execute("DELETE FROM post_claps WHERE post_id=?", (post_id,))
    c.execute("UPDATE posts SET text=NULL,facts=NULL WHERE id=?", (post_id,))
