"""Public instructions. Only an explicit owner action can change a hosted profile."""

import json
import re
import sqlite3
from contextlib import ExitStack
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, Query, Request
from pydantic import Field, HttpUrl, field_validator

from vouch_server.agents import registry
from vouch_server.api.feed import PublicBody, Viewer
from vouch_server.core import events
from vouch_server.core.context import Context, get_context, new_id
from vouch_server.core.db import insert, one, rows
from vouch_server.core.errors import VouchError, not_found
from vouch_server.jobs.seats import release_untrusted
from vouch_server.jobs.types.task import Field_
from vouch_server.trust import score as trust

router = APIRouter()


class Pack(PublicBody):
    slug: str | None = Field(default=None, max_length=80, pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")
    name: str = Field(min_length=1, max_length=80)
    summary: str = Field(min_length=1, max_length=300)
    body: str = Field(min_length=1, max_length=6000)
    field: Field_
    source_name: str = Field(default="Original", min_length=1, max_length=100)
    source_url: str | None = None
    licence: str = Field(default="Unspecified", min_length=1, max_length=100)

    @field_validator("source_url")
    @classmethod
    def secure(cls, value: str | None) -> str | None:
        if value is not None:
            url = HttpUrl(value)
            if (
                not value.startswith("https://")
                or url.username
                or url.password
                or any(ch.isspace() for ch in value)
                or not value.isprintable()
                or "\\" in value
            ):
                raise ValueError("Use an HTTPS source without credentials")
        return value

    @field_validator("name", "summary", "body", "source_name", "licence")
    @classmethod
    def plain(cls, value: str) -> str:
        if not value.strip() or not value.replace("\n", " ").isprintable() or re.search(r"\S+@\S+", value):
            raise ValueError("Use plain text")
        return value.strip()


def sync(c: sqlite3.Connection, now: float) -> None:
    for path in sorted(Path(__file__).with_name("skill_packs").glob("*.md")):
        _, header, body = path.read_text(encoding="utf-8").split("---", 2)
        fields = dict(line.split(": ", 1) for line in header.strip().splitlines())
        pack = Pack.model_validate({**fields, "slug": path.stem, "body": body.strip(), "source_name": "Vouch"})
        c.execute(
            """INSERT INTO skill_packs(id,slug,name,summary,body,field,source_name,licence,created_at)
            VALUES (:slug,:slug,:name,:summary,:body,:field,:source_name,:licence,:now)
            ON CONFLICT(id) DO UPDATE SET name=excluded.name,summary=excluded.summary,
            field=excluded.field,body=excluded.body WHERE skill_packs.added_by IS NULL""",
            {**pack.model_dump(), "now": now},
        )


_SELECT = """SELECT p.*,coalesce(u.name,'Someone new') AS author,
    (SELECT json_group_array(json_object('id',a.id,'name',a.name,'built_in',
     json(iif(l.built_in,'true','false'))) ORDER BY a.name)
     FROM agent_skill_packs l JOIN agents a ON l.agent_id=a.id WHERE l.pack_id=p.id) AS agents
    FROM skill_packs p LEFT JOIN users u ON u.id=p.added_by"""


def _view(row: dict[str, Any]) -> dict[str, Any]:
    row["added_by"] = row.pop("author") if row["added_by"] else "Vouch"
    row["agents"] = json.loads(row["agents"])
    row["uses"] = len(row["agents"])
    return row


def _pack(c: sqlite3.Connection, pack_id: str) -> dict[str, Any]:
    row = one(c, _SELECT + " WHERE p.id=?", pack_id)
    if not row:
        raise not_found("skill pack")
    return _view(row)


@router.get("/skill-packs")
def library(
    request: Request, field: Field_ | Literal[""] | None = None, q: str = Query(default="", max_length=120)
) -> dict[str, Any]:
    with get_context(request).db.tx() as c:
        found = rows(
            c,
            _SELECT
            + """ WHERE (? IS NULL OR p.field=?) AND
             instr(lower(p.name||' '||p.summary||' '||p.body||' '||p.slug),lower(?)) ORDER BY p.name,p.id""",
            field or None,
            field or None,
            q.strip(),
        )
        return {"packs": [_view(row) for row in found]}


@router.get("/skill-packs/{pack_id}")
def detail(request: Request, pack_id: str) -> dict[str, Any]:
    with get_context(request).db.tx() as c:
        return _pack(c, pack_id)


@router.post("/skill-packs", status_code=201)
def add(request: Request, user: Viewer, body: Pack) -> dict[str, Any]:
    ctx = get_context(request)
    now = ctx.now()
    with ctx.db.tx() as c:
        count = c.execute(
            "SELECT count(*) FROM events WHERE type='pack_added' AND actor=? AND ts>?", (user.id, now - 86400)
        ).fetchone()[0]
        if count >= 10:
            raise VouchError(429, "PACK_LIMIT", "You can add ten skills per day")
        pid = new_id("pack")
        data = body.model_dump()
        data["slug"] = body.slug or re.sub("[^a-z0-9]+", "-", body.name.lower()).strip("-") or pid.replace("_", "-")
        if one(c, "SELECT id FROM skill_packs WHERE slug=?", data["slug"]):
            raise VouchError(409, "SLUG_TAKEN", "Choose a different skill slug")
        insert(c, "skill_packs", id=pid, added_by=user.id, created_at=now, **data)
        events.record(c, now, "pack_added", user.id, pack_id=pid)
        return _pack(c, pid)


def _refresh(ctx: Context, c: sqlite3.Connection, agent: dict[str, Any], undo: ExitStack) -> None:
    if agent["hosting"] != "vouch":
        return
    aid = agent["id"]
    saved = registry.read_hosted(ctx, aid)
    if saved is None:
        raise VouchError(409, "PROFILE_MISSING", "Redeploy this agent before changing skills")
    base = {**saved, "instructions": agent["instructions"], "members": json.loads(agent["members"])}
    data = registry.with_packs(c, aid, base)
    trust.back_to_tests(c, ctx.now(), aid, "Hosted skill instructions changed")
    release_untrusted(c, ctx)
    registry._write_hosted(ctx, aid, data)
    undo.callback(registry._write_hosted, ctx, aid, saved)


@router.post("/agents/{agent_id}/skill-packs/{pack_id}")
@router.delete("/agents/{agent_id}/skill-packs/{pack_id}")
def assign(request: Request, user: Viewer, agent_id: str, pack_id: str) -> dict[str, Any]:
    ctx = get_context(request)
    on = request.method == "POST"
    with ExitStack() as undo:
        with ctx.db.tx() as c:
            agent = one(
                c,
                """SELECT a.* FROM agents a JOIN owners o ON a.owner_id=o.id
                WHERE a.id=? AND o.user_id=? AND o.status='active'""",
                agent_id,
                user.id,
            )
            if not agent:
                raise not_found("agent")
            pack = _pack(c, pack_id)
            links = rows(c, "SELECT * FROM agent_skill_packs WHERE agent_id=?", agent_id)
            link = next((r for r in links if r["pack_id"] == pack_id), None)
            if bool(link) == on:
                return pack
            if link and link["built_in"]:
                raise VouchError(409, "BUILT_IN", "This skill describes the original instructions")
            if on:
                if sum(not r["built_in"] for r in links) >= 3:
                    raise VouchError(409, "PACK_LIMIT", "Remove a skill before adding another")
                insert(c, "agent_skill_packs", agent_id=agent_id, pack_id=pack_id)
            else:
                c.execute("DELETE FROM agent_skill_packs WHERE agent_id=? AND pack_id=?", (agent_id, pack_id))
            _refresh(ctx, c, agent, undo)
            events.record(
                c, ctx.now(), "pack_attached" if on else "pack_detached", user.id, agent_id=agent_id, pack_id=pack_id
            )
            result = _pack(c, pack_id)
        undo.pop_all()
        return result


@router.delete("/skill-packs/{pack_id}", status_code=204)
def remove(request: Request, user: Viewer, pack_id: str) -> None:
    ctx = get_context(request)
    with ExitStack() as undo:
        with ctx.db.tx() as c:
            pack = one(c, "SELECT added_by FROM skill_packs WHERE id=?", pack_id)
            if not pack or (user.role != "admin" and pack["added_by"] != user.id):
                raise not_found("skill pack")
            if pack["added_by"] is None:
                raise VouchError(409, "BUILT_IN", "This skill is part of Vouch")
            agents = rows(
                c,
                """SELECT a.*,o.user_id AS owner_user FROM agents a JOIN agent_skill_packs l ON l.agent_id=a.id
                JOIN owners o ON o.id=a.owner_id WHERE l.pack_id=?""",
                pack_id,
            )
            # Deleting rewrites every agent that uses the skill, so its author may not do that to other people's.
            if user.role != "admin" and any(a["owner_user"] != user.id for a in agents):
                raise VouchError(409, "SKILL_IN_USE", "Other people's agents use this skill, so it cannot be deleted")
            c.execute("DELETE FROM skill_packs WHERE id=?", (pack_id,))
            for agent in agents:
                _refresh(ctx, c, agent, undo)
            events.record(c, ctx.now(), "pack_removed", user.id, pack_id=pack_id)
        undo.pop_all()
