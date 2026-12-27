"""Structured logs. Placeholder with the final interface; the platform track replaces the inside."""

from __future__ import annotations

import traceback
from typing import Any


def log(event: str, level: str = "info", **fields: Any) -> None: ...


def configure(level: str) -> None: ...


def bind(**fields: Any) -> None: ...


def where(e: BaseException) -> str:
    frames = traceback.extract_tb(e.__traceback__)
    return f"{frames[-1].filename.rsplit('/', 1)[-1]}:{frames[-1].lineno}" if frames else ""
