"""Structured application logs. Never stringify arbitrary objects or exceptions."""

import json
import logging
import re
import sys
import traceback
import unicodedata
from contextvars import ContextVar, Token
from datetime import UTC, datetime
from logging.handlers import RotatingFileHandler
from typing import Any
from urllib.parse import unquote

from vouch_server.core.settings import LOG_LEVELS, BadSetup, Settings

_minimum = 1
_file: RotatingFileHandler | None = None
_context: ContextVar[dict[str, Any] | None] = ContextVar("log_fields", default=None)
_PRIVATE = re.compile(
    r"password|passwd|^pass$|pwd|secret|token|key|cookie|auth|session|email|prompt|reply|response|body|payload|"
    r"content|completion|result|arguments|query|data|params?|parameters|input|output|instructions|message|brief|"
    r"headers?|text|request(?!_id)|url|signature|credential",
    re.I,
)
_SECRET = re.compile(
    r"sk-[\w-]+|(?:sk|pk|rk)_(?:test|live)_\w+|whsec_\w+|vouch_owner_|(?:bearer|basic)\s+\S+|@[^\s@]+|-----BEGIN .*KEY|"
    r"(?:cookie|pass(?:word|wd)?|pwd|token|secret|api[\s_-]?key|authorization|session|prompt|signature)"
    r"""['"]?\s*[:=]|\b[\w.-]+=\S+|[a-z0-9+/_=-]{28,}""",
    re.I,
)
_MASK = "[redacted]"
_UUID = re.compile(r"[a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12}")


def _secret(value: str) -> bool:
    plain = unicodedata.normalize("NFKC", unquote(value))
    return bool(_SECRET.search(re.sub(r"[\u200b-\u200f\ufeff]", "", plain)))


def safe_request_id(value: str) -> bool:
    return bool(
        _UUID.fullmatch(value) or (re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", value) and not _secret(value))
    )


class _Uvicorn(logging.Handler):
    def emit(self, record: logging.LogRecord) -> None:
        # Even exception messages can contain a URL, query, or user-supplied body.
        events = {
            "Started server process": "uvicorn_started",
            "Uvicorn running": "uvicorn_listening",
            "Shutting down": "uvicorn_stopping",
            "Finished server process": "uvicorn_stopped",
            "Application startup complete": "uvicorn_ready",
            "Application shutdown complete": "uvicorn_shutdown_complete",
            "Cancel ": "uvicorn_shutdown_timeout",
        }
        event = "uvicorn"
        if isinstance(record.msg, str):
            event = next((name for prefix, name in events.items() if record.msg.startswith(prefix)), event)
        log(event, record.levelname.lower() if record.levelno >= logging.DEBUG else "debug")


def configure(
    level: str, path: str | None = None, max_bytes: int = Settings.log_max_bytes, backups: int = Settings.log_backups
) -> None:
    global _minimum, _file
    # The attack lab builds its private app inside a request. It must not redirect the server's logs.
    if request_id() and path is None and _file is not None:
        return
    try:
        handler = RotatingFileHandler(path, maxBytes=max_bytes, backupCount=backups, encoding="utf-8") if path else None
    except OSError:
        raise BadSetup("Cannot write VOUCH_LOG_FILE. Check its directory and permissions.") from None
    if _file:
        _file.close()
    _file = handler
    _minimum = LOG_LEVELS.index(level.lower())
    for name in ("uvicorn", "uvicorn.error", "uvicorn.asgi", "uvicorn.access"):
        logger = logging.getLogger(name)
        logger.handlers = [] if name == "uvicorn.access" else [_Uvicorn()]
        logger.propagate = False
        logger.disabled = name == "uvicorn.access"
        logger.setLevel(level.upper())


def flush() -> None:
    if _file:
        _file.flush()
    else:
        sys.stdout.flush()


def bind(**fields: Any) -> None:
    # A sync endpoint runs in a copy of the context. Share only this request's dictionary.
    current = _context.get()
    if current is not None:
        current.update(fields)


def request_id() -> str | None:
    return (_context.get() or {}).get("request_id")


def start_request(request_id: str) -> Token[dict[str, Any] | None]:
    return _context.set({"request_id": request_id})


def reset(token: Token[dict[str, Any] | None]) -> None:
    _context.reset(token)


def _safe(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            key: _MASK if _PRIVATE.search(key) else _safe(item)
            for key, item in value.items()
            if isinstance(key, str) and not _secret(key)
        }
    if isinstance(value, (tuple, list)):
        return [_safe(item) for item in value]
    if isinstance(value, str):
        return _MASK if _secret(value) else value
    if value is None or isinstance(value, (bool, int, float)):
        return value
    return _MASK


def log(event: str, level: str = "info", **fields: Any) -> None:
    try:
        level = level.lower()
        if LOG_LEVELS.index(level) < _minimum:
            return
        data = {**(_context.get() or {}), **fields}
        for name, prefix in (("job_id", "job"), ("agent_id", "ag")):
            if name in data and not re.fullmatch(prefix + r"_[0-9a-f]{1,16}", data[name]):
                del data[name]
        entry = _safe(data)
        rid = request_id()
        entry.update(ts=datetime.now(UTC).isoformat(), level=level, event=_safe(event), request_id=rid)
        line = json.dumps(entry, allow_nan=False)
        if _file:
            _file.handle(logging.makeLogRecord({"msg": line}))
        else:
            sys.stdout.write(line + "\n")
    except Exception:
        # A broken stream or malformed diagnostic must never interrupt a transaction.
        return


def where(e: BaseException) -> str:
    frames = traceback.extract_tb(e.__traceback__)
    return f"{frames[-1].filename.rsplit('/', 1)[-1]}:{frames[-1].lineno}" if frames else ""
