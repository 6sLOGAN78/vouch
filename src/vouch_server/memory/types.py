"""Shared records and interfaces for learning and searching agent memory."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

type Row = dict[str, Any]


@dataclass(frozen=True)
class SearchQuery:
    agent_id: str
    role: str
    field: str
    keywords: tuple[str, ...]
    codes: frozenset[str] = frozenset()
    user_id: str | None = None
    limit: int = 5


@dataclass(frozen=True)
class SearchHit:
    memory_id: str
    score: float
    backend: str
    reason: str
    scope: str = "agent"
    summary: str = ""
    source_job_id: str | None = None


class SearchBackend(Protocol):
    name: str

    def index(self, item: Row) -> None: ...

    def remove(self, memory_id: str, item: Row | None = None) -> None: ...

    def search(self, query: SearchQuery) -> list[SearchHit]: ...

    def close(self) -> None: ...


@dataclass(frozen=True)
class CandidateOp:
    op: str  # "add", "update", "merge", "ignore"
    scope: str  # "agent" | "person"
    user_id: str | None
    fact_key: str
    field: str
    role: str
    code: str
    outcome: str
    summary: str
    keywords: tuple[str, ...]
    source_step: str


ModelManagerFn = Callable[[Row], Sequence[Row]]
