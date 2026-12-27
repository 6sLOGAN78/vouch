"""Only a digest and the individual answer belong in a recording."""

import hashlib
import json
import re
from collections.abc import Iterable
from pathlib import Path

from . import storage
from .client import ModelError, Object


class MissingRecording(ModelError):
    def __init__(self) -> None:
        super().__init__("missing_recording")


def recording_key(key_parts: Object) -> str:
    identity = {k: key_parts[k] for k in ("role", "model", "prompt_version", "instructions", "needs")}
    card = key_parts.get("card", key_parts)
    identity["content"] = card["content"]
    if "type" in card:
        identity["type"] = card["type"]
    canonical = json.dumps(identity, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(canonical.encode()).hexdigest()


_PRIVATE = re.compile(
    r"@|-----BEGIN|\b(?:sk-|req[_-]|request[_ -]?id|bearer\s|(?:password|api[_ -]?key|access[_ -]?token)\s*[:=])"
    r"|\b[\w-]{32,}\b|\+\d[\d ().-]{8,}\d|\b\d{10}\b",
    re.IGNORECASE,
)
_METADATA = {"id", "request_id", "card_id", "job_id", "key", "token", "email", "phone", "name", "address"}


def _check_public(value: object) -> None:
    if isinstance(value, dict):
        for field, item in value.items():
            if field.lower() in _METADATA:
                raise ModelError("unsafe_recording")
            _check_public(field)
            _check_public(item)
    elif isinstance(value, list):
        for item in value:
            _check_public(item)
    elif isinstance(value, str) and _PRIVATE.search(value):
        raise ModelError("unsafe_recording")


class ReplayStore:
    def __init__(self, directory: str | Path, keep_work: bool = True) -> None:
        """`keep_work=False`: answers about a person's own work are never written down."""
        self._directory, self._keep_work = Path(directory), keep_work

    def _path(self, role: str) -> Path:
        if role not in ("maker", "breaker", "judge", "writer", "work_breaker", "work_judge"):
            raise ModelError("invalid_request")
        return self._directory / f"{role}.json"

    def get(self, key_parts: Object) -> Object | None:
        path = self._path(key_parts["role"])
        with storage.locked(path):
            entries = storage.read(path)
            key = recording_key(key_parts)
            if key not in entries:
                return None
            answer = entries[key]
            if not isinstance(answer, dict):
                raise ModelError("storage")
            _check_public(answer)
            return answer

    def put(self, key_parts: Object, reply: Object) -> None:
        self.put_many([(key_parts, reply)])

    def put_many(self, entries: Iterable[tuple[Object, Object]]) -> None:
        changes: dict[Path, Object] = {}
        for parts, reply in entries:
            path = self._path(parts["role"])
            if parts["role"] not in ("maker", "breaker", "judge") and not self._keep_work:
                continue
            _check_public(reply)
            updates = changes.setdefault(path, {})
            key = recording_key(parts)
            if key in updates and updates[key] != reply:
                raise ModelError("invalid_reply")
            updates[key] = reply
        for path, updates in changes.items():
            with storage.locked(path):
                storage.write(path, storage.read(path) | updates)
