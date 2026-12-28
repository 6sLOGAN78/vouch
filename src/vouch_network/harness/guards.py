"""Check run limits and tool permissions, and wrap untrusted data."""

import json
import math
import time
from collections.abc import Callable
from typing import Any

from ..job import Job
from .tools import Obj, tool


class HarnessStopped(Exception):
    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(reason)


def check_limits(max_steps: int, max_seconds: float, max_output: int, max_result: int, max_history_turns: int) -> None:
    smallest = min(max_steps, max_seconds, max_output, max_result, max_history_turns)
    if smallest <= 0 or not math.isfinite(max_seconds):
        raise ValueError("Limits must be positive and finite")


def check_deadline(until: float) -> None:
    if time.monotonic() >= until:
        raise HarnessStopped("Time limit")


def check_output(raw: str, limit: int) -> None:
    if len(raw) > limit:
        raise HarnessStopped("Output too large")


def permission_error(
    name: str,
    args: Obj,
    selected: tool | None,
    job: Job,
    allow_tool: Callable[[str, Obj, Any], bool | str] | None,
) -> str | None:
    if selected is None:
        return "Tool is not permitted for this agent."
    if selected.permission and selected.permission not in getattr(job, "permissions", ()):
        return f"Permission denied: '{selected.permission}' is required."
    if allow_tool is None:
        return None
    try:
        verdict = allow_tool(name, args, job)
    except Exception:
        verdict = False
    if verdict is False:
        return "Permission denied by policy."
    if isinstance(verdict, str) and verdict:
        return verdict
    return None


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True)


def _data(text: str) -> Obj:
    escaped = text.replace("<", r"\u003c").replace(">", r"\u003e")
    return {"role": "user", "content": "<data>\n" + escaped + "\n</data>"}
