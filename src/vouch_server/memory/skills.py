"""Procedural memory backed by skill files and deterministic trigger matching."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable
from pathlib import Path

from vouch_network.memory import parse_skill_file
from vouch_server.core.db import rows

from .types import Row

_CODE_SKILL_TRIGGERS: dict[str, str] = {
    "WRONG_TOTAL": "every-sum",
    "WRONG_SUM": "every-sum",
    "MISREADS_SOURCE": "quote-source",
    "MISSED": "missing-facts",
    "CONFLICTS_WITH_NEED": "calm-days",
    "OVERLAP": "check-schedule",
    "NO_TRAVEL_TIME": "check-schedule",
    "BREAKS_NEED": "rule-map",
    "NOT_MET": "rule-map",
}
SKILL_DIR = Path(__file__).resolve().parents[1] / "agents" / "skill_packs"


class ProceduralStore:
    """Skills as files, matched deterministically by trigger, never by similarity."""

    def __init__(self, skill_dir: Path = SKILL_DIR) -> None:
        self.skill_dir = skill_dir

    def _triggers_for(self, slug: str, field: str) -> list[str]:
        triggers = [field]
        if field == "planning":
            triggers.append("travel")
        for code, target_slug in _CODE_SKILL_TRIGGERS.items():
            if target_slug == slug:
                triggers.append(code)
        path = self.skill_dir / f"{slug}.md"
        if path.is_file():
            doc = parse_skill_file(path)
            for t in doc.triggers:
                if t not in triggers:
                    triggers.append(t)
        return triggers

    def list_for_agent(self, c: sqlite3.Connection, agent_id: str) -> list[Row]:
        linked = rows(
            c,
            """SELECT p.id, p.slug, p.name, p.field, p.summary, l.built_in
               FROM agent_skill_packs l
               JOIN skill_packs p ON p.id = l.pack_id
               WHERE l.agent_id = ?
               ORDER BY p.slug""",
            agent_id,
        )
        return [
            {
                "id": r["id"],
                "kind": "procedural",
                "slug": r["slug"],
                "name": r["name"],
                "field": r["field"],
                "summary": r["summary"],
                "triggers": self._triggers_for(r["slug"], r["field"]),
                "built_in": bool(r["built_in"]),
                "status": "current",
                "source_job_id": None,
                "source_step": "skill_file",
            }
            for r in linked
        ]

    def match(
        self,
        c: sqlite3.Connection,
        agent_id: str,
        *,
        field: str,
        role: str,
        open_codes: Iterable[str] = (),
    ) -> tuple[Row | None, str]:
        """Match an attached skill pack deterministically by trigger (code -> field -> general)."""
        packs = self.list_for_agent(c, agent_id)
        if not packs:
            return None, ""
        by_slug = {p["slug"]: p for p in packs}
        for code in sorted(set(open_codes)):
            target = _CODE_SKILL_TRIGGERS.get(code)
            if target and target in by_slug:
                return by_slug[target], f"Triggered by issue code {code}"
        for pack in packs:
            if pack["field"] == field:
                return pack, f"Triggered by field {field}"
            if field == "travel" and pack["field"] == "planning":
                return pack, "Triggered by field travel -> planning"
        for pack in packs:
            if pack["field"] == "general":
                return pack, f"Triggered by general skill for {role}"
        return None, ""
