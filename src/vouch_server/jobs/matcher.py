"""Who gets the work? Rules first, then one short formula. Every candidate and reason is kept."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from vouch_server.agents import permissions
from vouch_server.core.db import rows
from vouch_server.core.settings import SYSTEM_USER, VOUCH_PRO_AGENTS, Settings
from vouch_server.trust.score import shown

OPEN = ("waiting", "working")


def candidates(
    c: sqlite3.Connection,
    now: float,
    s: Settings,
    *,
    skill: str,
    requester_id: str,
    taken_owners: set[str],
    used_agents: set[str],
    field: str = "",
    tier: str = "auto",
) -> list[dict[str, Any]]:
    """Every agent with the skill, best first. The formula never sees the owner's name."""
    role = permissions.ROLE_OF[skill]
    found = rows(
        c,
        """
        SELECT a.id, a.name, a.owner_id, a.permissions, a.max_jobs, a.status, a.last_seen, a.hosting, a.kind, a.good_at,
               o.name AS owner, o.user_id AS owner_user, o.status AS owner_status, s.good, s.bad, s.level, s.timeouts,
               (SELECT COUNT(*) FROM assignments x
                WHERE x.agent_id = a.id AND x.status IN ('waiting','working')) AS open_jobs
        FROM agents a JOIN skills s ON s.agent_id = a.id AND s.skill = ? JOIN owners o ON o.id = a.owner_id""",
        skill,
    )
    out = []
    for a in found:
        why_not = _excluded(a, now, s, role, requester_id, taken_owners, used_agents, tier)
        trust = 100 * a["good"] / (a["good"] + a["bad"])
        rank = s.match.trust_weight * trust / 100 + s.match.capacity_weight * (1 - a["open_jobs"] / a["max_jobs"])
        knows = field if field and field in json.loads(a["good_at"]) else ""
        rank += s.match.field_weight if knows else 0
        out.append(
            {
                "agent_id": a["id"],
                "name": a["name"],
                "owner": a["owner"],
                "owner_id": a["owner_id"],
                "trust": shown(a["good"], a["bad"]),
                "level": a["level"],
                "open_jobs": a["open_jobs"],
                "max_jobs": a["max_jobs"],
                "good_at": knows,
                "timeouts": a["timeouts"],
                "score": None if why_not else round(rank, 4),
                "chosen": False,
                "excluded": why_not,
            }
        )
    out.sort(key=lambda x: (x["excluded"] is not None, -(x["score"] or 0), x["timeouts"], x["agent_id"]))
    if out and out[0]["excluded"] is None:
        out[0]["chosen"] = True
    return out


def _excluded(
    a: dict[str, Any],
    now: float,
    s: Settings,
    role: str,
    requester_id: str,
    taken: set[str],
    used: set[str],
    tier: str = "auto",
) -> str | None:
    if a["status"] != "active" or a["owner_status"] != "active":
        return "Stopped"
    if a["id"] in used:
        return "Already replaced on this job"
    if a["owner_user"] == requester_id:
        return "Belongs to the person who asked"
    if a["owner_id"] in taken:
        return "Its owner already has a seat on this job"
    is_pro_vouch = a["owner_user"] == SYSTEM_USER and a["name"] in VOUCH_PRO_AGENTS
    if tier == "network" and is_pro_vouch:
        return "Requires a Vouch agent job (Vouch Pro)"
    if tier == "vouch" and not is_pro_vouch:
        return "Only Vouch agents can take a Vouch agent job"
    if a["level"] < 1:
        return "Not trusted yet: still doing test jobs"
    if lacking := permissions.missing(set(json.loads(a["permissions"])), a["level"], role, False):
        return f"Did not ask for the permission {sorted(lacking)[0]}"
    if now - a["last_seen"] > s.match.online_seconds:
        return "Offline"
    if a["open_jobs"] >= a["max_jobs"]:
        return "Busy"
    return None


def reason(ranked: list[dict[str, Any]]) -> str:
    """One sentence, written by code from the numbers."""
    chosen, able = ranked[0], [r for r in ranked if r["excluded"] is None]
    knows = f"is good at {chosen['good_at']} work, " if chosen.get("good_at") else ""
    load = f"{chosen['open_jobs']} of {chosen['max_jobs']} jobs open"
    text = f"Chosen because it {knows}has trust {chosen['trust']} and {load}."
    if len(able) > 1:
        return f"{text} Next best was {able[1]['name']} with trust {able[1]['trust']}."
    return f"{text} It was the only agent that met every rule."
