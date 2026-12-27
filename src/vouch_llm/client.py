"""Shared model boundary for hosted and self-hosted agents."""

from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

type Object = dict[str, Any]


@dataclass(frozen=True, slots=True, repr=False)
class Request:
    role: str
    model: str
    prompt_version: str
    system: str
    user: str
    json_schema: Object
    max_tokens: int
    temperature: float


@dataclass(frozen=True, slots=True)
class Reply:
    data: Object = field(repr=False)
    model: str = field(repr=False)
    tokens_in: int
    tokens_out: int
    cost: float
    duration: float  # seconds, including retries
    source: Literal["recorded", "live"]


class ModelClient(Protocol):
    def ask(self, request: Request) -> Reply: ...


_MESSAGES = {
    "timeout": "The model took too long. Try again later.",
    "unavailable": "The model is unavailable. Try again later.",
    "circuit_open": "The model is temporarily paused. Try again later.",
    "refused": "The model refused this request. Check the inputs and model settings.",
    "invalid_reply": "The model returned an incomplete or invalid answer. Try again.",
    "invalid_request": "Check the model settings and review cards.",
    "daily_limit": "The daily model budget is exhausted. Use replay or try tomorrow.",
    "job_limit": "This job has reached its model call limit. Stop this job.",
    "storage": "Check the local model files before trying again.",
    "unsafe_recording": "Remove private details and identifiers before recording.",
    "missing_recording": "No recorded answer matches. Use a prepared example or run once in live mode.",
    "stopped": "The job was stopped.",
}


class ModelError(Exception):
    """Only local messages cross the boundary, never provider exception text."""

    def __init__(self, kind: str, retryable: bool = False) -> None:
        self.kind = kind
        self.retryable = retryable
        super().__init__(_MESSAGES.get(kind, "The model call failed. Check the model settings."))
