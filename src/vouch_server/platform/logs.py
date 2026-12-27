"""Structured application logs. Never stringify arbitrary objects or exceptions."""

import json
import re
import sys
import traceback
from contextvars import ContextVar, Token
from datetime import UTC, datetime
from typing import Any

_LEVELS = ("debug", "info", "warning", "error", "critical")
_minimum = 1
_context: ContextVar[dict[str, Any] | None] = ContextVar("log_fields", default=None)
_PRIVATE = re.compile(
    r"password|passwd|^pass$|pwd|secret|token|key|cookie|auth|session|email|prompt|reply|response|body|payload|"
    r"content|completion|result|arguments|query|data|params?|parameters|input|output|instructions|message|brief|headers?|text|request(?!_id)|url",
    re.I,
)
_SECRET = re.compile(
    r"sk-[\w-]+|bearer\s+\S+|@[^\s@]+|(?:cookie|password|token|secret|api[_-]?key)\s*[:=]|"
    r"\b[\w.-]+=\S+|[a-z0-9+/_=-]{28,}",
    re.I,
)
_MASK = "[redacted]"


def configure(level: str) -> None:
    global _minimum
    name = level.lower()
    _minimum = _LEVELS.index(name) if name in _LEVELS else 1


def bind(**fields: Any) -> None:
    _context.set({**(_context.get() or {}), **fields})


def start_request(request_id: str) -> Token[dict[str, Any] | None]:
    return _context.set({"request_id": request_id})


def reset(token: Token[dict[str, Any] | None]) -> None:
    _context.reset(token)


def _safe(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            key: _MASK if _PRIVATE.search(key) else _safe(item)
            for key, item in value.items()
            if isinstance(key, str) and not _SECRET.search(key)
        }
    if isinstance(value, (tuple, list)):
        return [_safe(item) for item in value]
    if isinstance(value, str):
        return _MASK if _SECRET.search(value) else value
    if value is None or isinstance(value, (bool, int, float)):
        return value
    return _MASK


def log(event: str, level: str = "info", **fields: Any) -> None:
    try:
        level = level.lower()
        if _LEVELS.index(level) < _minimum:
            return
        entry = _safe({**(_context.get() or {}), **fields})
        entry.update(ts=datetime.now(UTC).isoformat(), level=level, event=_safe(event))
        sys.stdout.write(json.dumps(entry, allow_nan=False) + "\n")
    except Exception:
        # A broken stream or malformed diagnostic must never interrupt a transaction.
        return


def where(e: BaseException) -> str:
    frames = traceback.extract_tb(e.__traceback__)
    return f"{frames[-1].filename.rsplit('/', 1)[-1]}:{frames[-1].lineno}" if frames else ""
