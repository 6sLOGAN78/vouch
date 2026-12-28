"""Agent memory API: inspect by kind and status, see what the last run recalled, and forget items."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Query, Request

from vouch_server.api.feed import Viewer, Visitor
from vouch_server.core import events
from vouch_server.core.context import Context, get_context
from vouch_server.core.db import one
from vouch_server.core.errors import VouchError, not_found
from vouch_server.memory.service import Memory

router = APIRouter(prefix="/v1")


def _memory_service(ctx: Context) -> Memory:
    if ctx.memory is None:
        ctx.memory = Memory(ctx.db, clock=ctx.clock, settings=ctx.settings)
    return ctx.memory


def _agent_owner(c: Any, agent_id: str) -> dict[str, Any]:
    row = one(
        c,
        """SELECT a.id, o.user_id AS owner_user, o.status AS owner_status
           FROM agents a JOIN owners o ON o.id = a.owner_id
           WHERE a.id = ?""",
        agent_id,
    )
    if row is None:
        raise not_found("agent")
    return row


@router.get("/agents/{agent_id}/memory")
def read_memory(
    request: Request,
    agent_id: str,
    viewer: Visitor,
    kind: Literal["all", "procedural", "semantic", "episodic"] = "all",
    status: Literal["all", "current", "retired"] = "all",
    limit: int = Query(default=50, ge=1, le=200),
) -> dict[str, Any]:
    """Read an agent's memory by kind with source jobs, retirement status, and last recall.

    Public visitors see only general (`scope='agent'`) lessons, never any person's facts.
    """
    ctx = get_context(request)
    mem = _memory_service(ctx)
    with ctx.db.tx() as c:
        agent = _agent_owner(c, agent_id)
        role_row = one(c, "SELECT role FROM users WHERE id=?", viewer) if viewer else None
        is_admin = bool(role_row and role_row["role"] == "admin")
        is_owner = bool(viewer and agent["owner_user"] == viewer and agent["owner_status"] == "active")
        return mem.read_agent_memory(
            c,
            agent_id,
            viewer,
            is_owner=is_owner,
            is_admin=is_admin,
            kind=kind,
            status=status,
            limit=limit,
        )


@router.delete("/agents/{agent_id}/memory/{item_id}", status_code=204)
def forget_item(request: Request, agent_id: str, item_id: str, user: Viewer) -> None:
    """Forget one memory item (the agent's owner, an admin, or the person a person-scoped fact is about)."""
    ctx = get_context(request)
    mem = _memory_service(ctx)
    removed_row: dict[str, Any] | None = None
    with ctx.db.tx() as c:
        agent = _agent_owner(c, agent_id)
        is_owner = agent["owner_user"] == user.id and agent["owner_status"] == "active"
        is_admin = user.role == "admin"

        item = one(c, "SELECT id, scope, user_id FROM memory_items WHERE id=? AND agent_id=?", item_id, agent_id)
        if item is not None:
            if item["scope"] == "person":
                if not (item["user_id"] == user.id or is_owner or is_admin):
                    # Someone else's private fact looks identical to a missing item.
                    raise not_found("memory item")
            elif not (is_owner or is_admin):
                raise VouchError(403, "NOT_ALLOWED", "Only the agent's owner can forget this memory")
        else:
            ep = one(c, "SELECT id FROM memory_episodes WHERE id=? AND agent_id=?", item_id, agent_id)
            if ep is None:
                raise not_found("memory item")
            if not (is_owner or is_admin):
                raise VouchError(403, "NOT_ALLOWED", "Only the agent's owner can forget this episode")

        deleted = mem.forget_in_tx(c, agent_id, item_id)
        if deleted is None:
            raise not_found("memory item")
        kind, scope, removed_row = deleted
        events.record(
            c,
            ctx.now(),
            "memory_forgotten",
            user.id,
            agent_id=agent_id,
            item_id=item_id,
            kind=kind,
            scope=scope,
        )
    mem.remove_from_secondary(item_id, removed_row)


@router.delete("/me/memory")
def forget_my_memory(
    request: Request,
    user: Viewer,
    agent_id: str = Query(default="", max_length=64),
) -> dict[str, int]:
    """Delete all person-scoped facts about the signed-in person (optionally for one agent)."""
    ctx = get_context(request)
    mem = _memory_service(ctx)
    with ctx.db.tx() as c:
        deleted = mem.forget_user_in_tx(c, user.id, agent_id)
        events.record(c, ctx.now(), "person_memory_forgotten", user.id, agent_id=agent_id, deleted=deleted)
    return {"deleted": deleted}


@router.post("/agents/{agent_id}/memory/reflect")
def reflect_memory(request: Request, agent_id: str, user: Viewer) -> dict[str, Any]:
    """Run a reflection pass over an agent's memories (owner or admin only)."""
    ctx = get_context(request)
    mem = _memory_service(ctx)
    with ctx.db.tx() as c:
        agent = _agent_owner(c, agent_id)
        is_owner = agent["owner_user"] == user.id and agent["owner_status"] == "active"
        if not (is_owner or user.role == "admin"):
            raise VouchError(403, "NOT_ALLOWED", "Only the agent's owner can run memory reflection")
    result = mem.reflect(agent_id=agent_id)
    return {"agent_id": agent_id, **result}
