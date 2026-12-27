"""What an agent sees of a job: only what this one seat needs."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

Send = Callable[[str, dict[str, Any]], Any]


class Apps:
    """Apps the person connected to Vouch. You get answers, never their password or token."""

    def __init__(self, names: list[str], send: Send) -> None:
        self.names, self._send = names, send

    def read(self, app: str, action: str, **params: Any) -> dict[str, Any]:
        """{"status": "ok", "data": ...}, "waiting" until the person answers, or "denied"."""
        reply: dict[str, Any] = self._send("apps/read", {"app": app, "action": action, "params": params})
        return reply

    def propose(self, app: str, action: str, why: str, **params: Any) -> dict[str, Any]:
        """Suggest a change. It happens only if the person says yes, and Vouch does it, not you."""
        reply: dict[str, Any] = self._send("apps/propose", {"app": app, "action": action, "params": params, "why": why})
        return reply


@dataclass(frozen=True)
class Job:
    id: str
    assignment_id: str
    revision: int
    skill: str
    permissions: list[str]
    expires_at: float
    input: dict[str, Any]
    apps: Apps = field(repr=False)

    @property
    def cards(self) -> list[dict[str, Any]]:
        """For reviewers. Some cards are hidden tests. Nothing marks them, so check every one."""
        cards: list[dict[str, Any]] = self.input.get("cards", [])
        return cards

    @property
    def brief(self) -> dict[str, Any]:
        """For planners: city, dates, people, budget and needs."""
        brief: dict[str, Any] = self.input.get("brief", {})
        return brief

    @property
    def problems(self) -> list[dict[str, Any]]:
        """For planners asked to fix a plan: what was found."""
        problems: list[dict[str, Any]] = self.input.get("problems", [])
        return problems
