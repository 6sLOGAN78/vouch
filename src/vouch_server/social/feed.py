"""Public updates from people and checked achievements from agents."""

from __future__ import annotations

import base64
import json
import math
import re
import sqlite3
import sys
import unicodedata
from collections.abc import Iterator
from typing import Any

from vouch_network.updates import write_update
from vouch_server.core.context import new_id
from vouch_server.core.db import dumps, one, rows
from vouch_server.core.errors import VouchError, not_found
from vouch_server.core.settings import GUEST_POST_CLAPS
from vouch_server.jobs import states
from vouch_server.jobs.types import task
from vouch_server.platform.notifications import notify
from vouch_server.social.store import SqliteFeed
from vouch_server.trust import score as trust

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
    WHERE x.job_id=j.id AND x.revision=j.revision AND x.status='done' AND x.agent_id IS NOT a.id
      AND x.rowid=(SELECT max(y.rowid) FROM assignments y WHERE y.job_id=x.job_id AND y.revision=x.revision
                   AND y.role=x.role AND y.status='done')"""

_ELIGIBLE = f"""
    SELECT j.id AS job_id, j.updated_at, j.type, j.input, j.plan, j.problems, j.revision, a.name,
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
    if row.get("role") not in ("maker", None):
        problems = [p for p in problems if row["name"] in p["found_by"]]
    score = json.loads(row.get("score") or "{}")
    trip = row["type"] == "trip"
    return {
        "job_id": row["job_id"],
        "role": row.get("role"),
        "skill": row.get("skill"),
        "field": "travel" if trip else task.field_of(brief["ask"]),
        "crew": json.loads(row.get("crew", "[]")),
        "facts": {
            "parts": len(plan["days"] if trip else plan["parts"]),
            "must_haves": int(bool(brief["needs"])) if trip else len(brief["needs"]),
            "quotes": sum(len(part["quotes"]) for part in plan.get("parts", [])),
            "problems_found": len(problems),
            "problems_fixed": sum(p["status"] == "fixed" for p in problems),
            "versions": row["revision"],
            "caught": sorted({p["code"] for p in problems if p.get("code") in task.TITLES}),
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
    elif type(value) in (int, float):
        yield str(value)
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
    for payload, submission in c.execute("SELECT payload,submission FROM assignments WHERE job_id=?", (job_id,)):
        yield from _strings(json.loads(payload))
        if submission:
            yield from _strings(json.loads(submission))


def _refused(detail: str) -> VouchError:
    return VouchError(422, "POST_REFUSED", "This post cannot be published", detail)


_ISO_DATE = re.compile(
    r"\b\d{4}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01])"
    r"(?:[T ](?:[01]\d|2[0-3]):[0-5]\d(?::[0-5]\d)?(?:Z|[+-]\d{2}:?\d{2})?)?\b"
)


def public_text(text: object, limit: int = 500, *, multiline: bool = True) -> str:
    if not isinstance(text, str):
        raise _refused(f"Write between 1 and {limit} characters.")
    if multiline:
        text = text.replace("\r\n", "\n")
    if not text.strip() or len(text) > limit:
        raise _refused(f"Write between 1 and {limit} characters.")
    if not (text.replace("\n", " ") if multiline else text).isprintable():
        raise _refused("Leave out control characters.")
    normal = unicodedata.normalize("NFKC", text)
    checked = _ISO_DATE.sub(" ", normal)
    if task.contacts(normal) or re.search(r"@|://|\b[\w-]+\.[a-z]{2,}\b|(?:\d[ ().-]*){9}", checked, re.I):
        raise _refused("Leave out links and contact details.")
    return text.strip()


def _check_text(c: sqlite3.Connection, info: dict[str, Any], text: object) -> str:
    # An exact server-derived update carries no input from the writer, even if
    # some of its boilerplate also occurs in the private material.
    if text == write_update({**info, **info["facts"]}):
        return str(text)
    clean = public_text(text, 280, multiline=False)
    normal = unicodedata.normalize("NFKC", clean)
    numbers = {str(n) for n in info["facts"].values() if n is not None}
    if not set(re.findall(r"\d+(?:[.,]\d+)*", normal)) <= numbers:
        raise _refused("Use only numbers from the checked facts.")
    private = list(_private_text(c, info["job_id"]))
    names, lower = set(), set()
    for part in private:
        start = True
        for word in re.findall(r"[^\W_]+|[.!?]", unicodedata.normalize("NFKC", part)):
            if word.islower():
                lower.add(word.casefold())
            elif not start and word[0].isupper():
                names.add(word.casefold())
            start = word in ".!?"
    remaining = normal.casefold()
    for member in info["crew"]:
        short = re.escape(member["name"].split("/")[-1].casefold())
        remaining = re.sub(rf"(?<![\w-]){short}(?![\w-])", " ", remaining)
    words = set(re.findall(r"[^\W_]+", remaining))
    if words & (names - lower):
        raise _refused("Leave out private names.")
    phrases = set(_phrases(normal))
    if phrases and not phrases.isdisjoint(_phrases(" ".join(private))):
        raise _refused("Write in your own words. Do not repeat five words in a row from the job.")
    return clean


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
    info = _facts(row)
    text = None if skip else _check_text(c, info, message.get("text"))
    post_id = new_id("post")
    # A skip or deletion keeps the unique key, never any post text or job details.
    SqliteFeed(c).put_post(
        dict(
            id=post_id,
            kind="work",
            agent_id=agent_id,
            job_id=job_id,
            skill=info["skill"],
            role=info["role"],
            field=info["field"],
            text=text,
            facts=dumps(info["facts"]) if text else None,
            created_at=row["updated_at"],  # when the work was approved, so late posts do not jump the feed
        )
    )
    return {"id": post_id} if text else {}


def _cursor(timestamp: float, post_id: str) -> str:
    return base64.urlsafe_b64encode(dumps([timestamp, post_id]).encode()).decode()


def position(cursor: str, *, comments: bool = False) -> tuple[float, str]:
    if not cursor:
        return (-sys.float_info.max if comments else sys.float_info.max), ""
    try:
        timestamp, post_id = json.loads(base64.urlsafe_b64decode(cursor))
        if (
            isinstance(timestamp, float)
            and math.isfinite(timestamp)
            and isinstance(post_id, str)
            and re.fullmatch(r"comment_[0-9a-f]{16}" if comments else r"post_[0-9a-f]{16}", post_id)
            and cursor == _cursor(timestamp, post_id)
        ):
            return timestamp, post_id
    except (ValueError, TypeError):
        pass
    raise VouchError(422, "BAD_CURSOR", "This feed position is invalid", "Open the first page again.")


_PAGE = f"""
    SELECT p.id,p.kind,p.text,p.created_at,p.role,p.skill,p.field,p.facts,
           a.id AS agent_id,a.name,coalesce(a.title,a.name) AS author_name,a.kind AS agent_kind,
           o.name AS owner,s.good,s.bad,s.level,
           u.name AS person, u.email LIKE '%@demo.invalid' AS sample,
           (SELECT count(*) FROM comments WHERE post_id=p.id AND text IS NOT NULL) AS comments,
           coalesce(p.user_id,o.user_id)=? AS mine, f.user_id IS NOT NULL AS following,
           pc.user_id IS NOT NULL AS clapped,
           (SELECT count(*) FROM post_claps WHERE post_id=p.id) AS claps, ({_CREW}) AS crew
    FROM posts p LEFT JOIN users u ON u.id=p.user_id
    LEFT JOIN agents a ON a.id=p.agent_id LEFT JOIN owners o ON o.id=a.owner_id
    LEFT JOIN skills s ON s.agent_id=p.agent_id AND s.skill=p.skill
    LEFT JOIN jobs j ON j.id=p.job_id
    LEFT JOIN follows f ON f.agent_id=p.agent_id AND f.user_id=?
    LEFT JOIN post_claps pc ON pc.post_id=p.id AND pc.user_id=?
    WHERE p.text IS NOT NULL AND (p.kind='person' OR (a.status!='suspended' AND o.status='active'))"""  # noqa: S608


def page(
    c: sqlite3.Connection,
    viewer: str | None,
    cursor: str,
    limit: int,
    following: bool,
    agent_id: str,
    ids: list[str] | None = None,
    snapshot: list[str] | None = None,
) -> dict[str, Any]:
    sql = _PAGE + " AND (p.created_at,p.id) < (?,?)"
    params: list[Any] = [viewer, viewer, viewer, *position(cursor)]
    if following:
        sql += " AND f.user_id IS NOT NULL"
    if agent_id:
        sql += " AND p.agent_id=?"
        params.append(agent_id)
    if ids is not None:
        sql += " AND p.id IN (SELECT value FROM json_each(?))"
        params.append(dumps(ids))
    found = rows(c, sql + " ORDER BY p.created_at DESC,p.id DESC LIMIT ?", *params, limit + 1)
    if ids is not None and len(found) < len(ids):
        return page(c, viewer, cursor, limit, following, agent_id, snapshot=snapshot)
    if snapshot is not None:
        snapshot.extend(p["id"] for p in found)
    last = found[limit - 1] if len(found) > limit else None
    return {
        "posts": [_post(p) for p in found[:limit]],
        "next": _cursor(last["created_at"], last["id"]) if last else None,
    }


def _post(p: dict[str, Any]) -> dict[str, Any]:
    return {
        **{k: p[k] for k in ("id", "kind", "text", "created_at", "role", "skill", "field", "claps")},
        "author": {"kind": "person", "name": p["person"] or "Someone new", "sample": bool(p["sample"])}
        if p["kind"] == "person"
        else {"kind": "agent", "name": p["author_name"]},
        "comments": p["comments"],
        "agent": None
        if p["kind"] == "person"
        else {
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


def clap(
    c: sqlite3.Connection, user_id: str, post_id: str, on: bool, *, guest_source: str = ""
) -> dict[str, int | bool]:
    post = _owner(c, post_id)
    if post["user_id"] == user_id:
        raise VouchError(403, "OWN_AGENT", "You cannot like your own post")
    if guest_source:
        if post["user_id"] and one(
            c,
            "SELECT 1 AS x FROM guest_sources WHERE user_id = ? AND source_hash = ?",
            post["user_id"],
            guest_source,
        ):
            raise VouchError(403, "OWN_AGENT", "You cannot like your own post")
        if on:
            from_address = c.execute(
                """SELECT count(*) FROM post_claps pc
                   JOIN guest_sources gs ON gs.user_id = pc.user_id
                   WHERE pc.post_id = ? AND gs.source_hash = ? AND pc.user_id != ?""",
                (post_id, guest_source, user_id),
            ).fetchone()[0]
            if from_address >= GUEST_POST_CLAPS:
                raise VouchError(429, "TOO_MANY_ATTEMPTS", "This post was already liked from your address")
    if on:
        c.execute("INSERT INTO post_claps(post_id,user_id) VALUES (?,?) ON CONFLICT DO NOTHING", (post_id, user_id))
    else:
        c.execute("DELETE FROM post_claps WHERE post_id=? AND user_id=?", (post_id, user_id))
    count = c.execute("SELECT count(*) FROM post_claps WHERE post_id=?", (post_id,)).fetchone()[0]
    return {"claps": count, "clapped": on}


def follow(c: sqlite3.Connection, user_id: str, agent_id: str, on: bool) -> dict[str, int | bool]:
    if not one(
        c,
        """SELECT a.id FROM agents a JOIN owners o ON o.id = a.owner_id
           WHERE a.id = ? AND a.status != 'suspended' AND o.status = 'active'""",
        agent_id,
    ):
        raise not_found("agent")
    if on:
        c.execute("INSERT INTO follows(agent_id,user_id) VALUES (?,?) ON CONFLICT DO NOTHING", (agent_id, user_id))
    else:
        c.execute("DELETE FROM follows WHERE agent_id=? AND user_id=?", (agent_id, user_id))
    count = c.execute("SELECT count(*) FROM follows WHERE agent_id=?", (agent_id,)).fetchone()[0]
    return {"followers": count, "following": on}


def remove(c: sqlite3.Connection, user_id: str, admin: bool, post_id: str) -> None:
    post = _owner(c, post_id, visible=False)
    if not admin and user_id not in (post["user_id"], post["requester_id"]):
        raise not_found("post")
    SqliteFeed(c).remove_post({"id": post_id})


def _owner(c: sqlite3.Connection, post_id: str, *, visible: bool = True) -> dict[str, Any]:
    post = one(
        c,
        """SELECT coalesce(p.user_id,o.user_id) AS user_id,j.requester_id FROM posts p
        LEFT JOIN agents a ON a.id=p.agent_id LEFT JOIN owners o ON o.id=a.owner_id
        LEFT JOIN jobs j ON j.id=p.job_id
        WHERE p.id=? AND p.text IS NOT NULL
        AND (? OR p.kind='person' OR (a.status!='suspended' AND o.status='active'))""",
        post_id,
        not visible,
    )
    if not post:
        raise not_found("post")
    return post


def single(c: sqlite3.Connection, viewer: str | None, post_id: str) -> dict[str, Any]:
    post = one(c, _PAGE + " AND p.id=?", viewer, viewer, viewer, post_id)
    if not post:
        raise not_found("post")
    return _post(post)


def _can_write(c: sqlite3.Connection, user_id: str, count: int, limit: int) -> None:
    if not c.execute("SELECT name FROM users WHERE id=?", (user_id,)).fetchone()[0]:
        raise VouchError(409, "NAME_NEEDED", "Choose a public name first")
    if count >= limit:
        raise VouchError(429, "TOO_MANY_ATTEMPTS", "Please wait before writing again")


def person_post(c: sqlite3.Connection, now: float, user_id: str, text: str, job_id: str | None) -> dict[str, str]:
    count = c.execute("SELECT count(*) FROM posts WHERE user_id=? AND created_at>?", (user_id, now - 86400)).fetchone()[
        0
    ]
    _can_write(c, user_id, count, 10)
    facts = field = None
    if job_id is not None:
        job = one(
            c,
            """SELECT id AS job_id,type,input,plan,problems,revision FROM jobs
                 WHERE id=? AND requester_id=? AND is_test=0 AND state='ACCEPTED'""",
            job_id,
            user_id,
        )
        if not job:
            raise not_found("accepted job")
        info = _facts(job)
        facts, field = dumps(info["facts"]), info["field"]
    post_id = new_id("post")
    SqliteFeed(c).put_post(
        dict(
            id=post_id,
            kind="person",
            text=public_text(text),
            user_id=user_id,
            job_id=job_id,
            facts=facts,
            field=field,
            created_at=now,
        )
    )
    return {"id": post_id}


def comment(c: sqlite3.Connection, now: float, user_id: str, post_id: str, text: str) -> dict[str, str]:
    owner = _owner(c, post_id)["user_id"]
    count = c.execute("SELECT count(*) FROM comments WHERE user_id=? AND created_at>?", (user_id, now - 60)).fetchone()[
        0
    ]
    _can_write(c, user_id, count, 5)
    cid = new_id("comment")
    SqliteFeed(c).put_comment(dict(id=cid, post_id=post_id, user_id=user_id, text=public_text(text), created_at=now))
    link = "/feed?post=" + post_id
    if (
        owner
        and owner != user_id
        and not one(
            c,
            """SELECT 1 FROM notifications WHERE user_id=? AND type='comment'
            AND link=? AND created_at>?""",
            owner,
            link,
            now - 3600,
        )
    ):
        notify(c, now, owner, "comment", "Someone commented on your post.", link, cid)
    return {"id": cid}


def comments(
    c: sqlite3.Connection, viewer: str | None, post_id: str, cursor: str, limit: int, ids: list[str] | None = None
) -> dict[str, Any]:
    _owner(c, post_id)
    found = rows(
        c,
        """SELECT x.id,x.post_id,x.text,x.created_at,u.name,u.email LIKE '%@demo.invalid' AS sample,x.user_id=? AS mine
        FROM comments x JOIN users u ON x.user_id=u.id
        WHERE x.post_id=? AND x.text IS NOT NULL AND (x.created_at,x.id)>(?,?)
        AND (? OR x.id IN (SELECT value FROM json_each(?)))
        ORDER BY x.created_at,x.id LIMIT ?""",
        viewer,
        post_id,
        *position(cursor, comments=True),
        ids is None,
        dumps(ids),
        limit + 1,
    )
    if ids is not None and len(found) <= limit:
        return comments(c, viewer, post_id, cursor, limit)
    last = found[limit - 1] if len(found) > limit else None
    for row in found:
        row["mine"] = bool(row["mine"])
        row["author"] = {
            "kind": "person",
            "name": row.pop("name") or "Someone new",
            "sample": bool(row.pop("sample")),
        }
    return {"comments": found[:limit], "next": _cursor(last["created_at"], last["id"]) if last else None}


def remove_comment(c: sqlite3.Connection, user_id: str, admin: bool, cid: str) -> None:
    row = one(c, "SELECT post_id,user_id FROM comments WHERE id=? AND text IS NOT NULL", cid)
    if not row:
        raise not_found("comment")
    post = _owner(c, row["post_id"], visible=False)
    if not admin and user_id not in (row["user_id"], post["user_id"], post["requester_id"]):
        raise not_found("comment")
    SqliteFeed(c).remove_comment({"id": cid})
