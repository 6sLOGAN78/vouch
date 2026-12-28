"""Only code-defined labels and measurements belong here. Never pass a payload."""

import re
import time
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Label = Annotated[str, Field(pattern=r"^[a-zA-Z0-9_.-]{1,80}$")]
Count = Annotated[int, Field(ge=0, le=10**9)]
Number = Annotated[float, Field(ge=0, le=10**11)]
Word = Literal["ok", "error", "failed", "recorded", "live", "pass", "fail", "waiting", "stopped", "timeout"]


class Span(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    id: Label
    parent_id: Label | None
    kind: Literal["run", "step", "model", "tool", "check", "agent", "app"]
    name: Label
    start: Number
    end: Number
    status: Word
    model: Annotated[str, Field(pattern=r"^[a-zA-Z0-9_.:/-]{1,80}$")] | None = None
    tokens_in: Count | None = None
    tokens_out: Count | None = None
    cost: Number | None = None
    facts: dict[Label, bool | Number | Word] = Field(max_length=12)

    @model_validator(mode="after")
    def safe_labels(self) -> "Span":
        labels = (self.id, self.name, self.model or "", *self.facts)
        if (self.status == "recorded" and self.cost is not None) or any(_PRIVATE.search(word) for word in labels):
            raise ValueError("Only public code labels belong in traces")
        return self


_PRIVATE = re.compile(
    r"sk-|vouch_owner_|c_[a-f0-9]{12}|[a-f0-9]{32,}|password|secret|token|prompt|arguments|"
    r"hidden|plant|control|card_id|truth|payload",
    re.I,
)


type Row = dict[str, Any]
_current = ContextVar[tuple[list[Row], str | None] | None]("trace", default=None)


@contextmanager
def trace() -> Iterator[list[Row]]:
    spans: list[Row] = []
    token = _current.set((spans, None))
    try:
        yield spans
    finally:
        _current.reset(token)


@contextmanager
def span(kind: str, name: str, **facts: Any) -> Iterator[Row]:
    active = _current.get()
    if active is None or len(active[0]) >= 60:
        yield {}
        return
    spans, parent = active
    row: Row = dict(
        id=str(len(spans) + 1), parent_id=parent, kind=kind, name=name, start=time.time(), status="ok", facts=facts
    )
    # Discard invalid metadata locally as well as enforcing the schema at the server.
    try:
        Span.model_validate({**row, "end": row["start"]})
    except ValueError:
        yield {}
        return
    original = row.copy()
    spans.append(row)
    token = _current.set((spans, row["id"]))
    try:
        yield row
    except BaseException:
        row["status"] = "error"
        raise
    finally:
        row["end"] = time.time()
        try:
            Span.model_validate(row)
        except ValueError:
            row.clear()
            row.update(original, end=time.time())
            row.update(status="error", facts={}, name="invalid")
        _current.reset(token)
