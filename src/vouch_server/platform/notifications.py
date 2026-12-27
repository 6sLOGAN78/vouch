"""Placeholder with the final interface; the platform track replaces the inside."""

import sqlite3


def notify(
    c: sqlite3.Connection,
    now: float,
    user_id: str,
    type: str,
    message: str,
    link: str,
    dedupe_key: str,
    needs_you: bool = False,
) -> None: ...
