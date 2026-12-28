"""What every part of the server shares. Passed in, never imported as a global, so tests can use their own."""

from __future__ import annotations

import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from fastapi import Request

from vouch_server.core.db import Database
from vouch_server.core.settings import Settings
from vouch_server.memory.service import Memory
from vouch_server.platform.exports import Worker
from vouch_server.platform.shared import Shared
from vouch_server.social.store import Replica


@dataclass
class Context:
    settings: Settings
    db: Database
    clock: Callable[[], float] = field(default=time.time)
    shutting_down: bool = False
    replica: Replica | None = None
    exports: list[Worker] = field(default_factory=list)
    shared: Shared | None = None
    memory: Memory | None = None

    def now(self) -> float:
        return self.clock()


def new_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(8)}"


def get_context(request: Request) -> Context:
    ctx: Context = request.app.state.ctx
    return ctx
