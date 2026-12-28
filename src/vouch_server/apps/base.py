"""App boundary. Only named, typed actions are exposed to the gateway."""

from collections.abc import Callable
from dataclasses import dataclass
from sqlite3 import Connection
from typing import Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict, ValidationError

from vouch_server.core.errors import VouchError

type Data = dict[str, Any]


class Parameters(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)


@dataclass(frozen=True)
class Action:
    label: str
    kind: Literal["read", "change"]
    schema: type[Parameters]
    execute: Callable[[Connection, str, Data], Data]

    # Some changes need more than a catalog ID to make the consent screen meaningful.
    preview: Callable[[Data], Data] = dict

    def validate(self, params: Data) -> Data:
        try:
            return self.schema.model_validate(params).model_dump(mode="json")
        except ValidationError:
            raise VouchError(422, "INVALID_PARAMETERS", "Check the details for this action") from None


class App(Protocol):
    category: str
    name: str
    description: str
    never: tuple[str, ...]
    actions: dict[str, Action]

    def run(self, c: Connection, user_id: str, token: str, action: str, params: Data) -> Data: ...
