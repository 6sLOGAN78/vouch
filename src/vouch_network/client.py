"""Signed messages to Vouch. The private key never leaves this computer."""

from __future__ import annotations

import json
import os
import secrets
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

SIGNATURE = "X-Vouch-Signature"


class Refused(Exception):
    """Vouch said no. `code` is stable, `detail` says what to do."""

    def __init__(self, status: int, code: str, title: str, detail: str = "") -> None:
        super().__init__(f"{code}: {title}. {detail}".strip())
        self.status, self.code, self.title, self.detail = status, code, title, detail


def load_or_create_key(path: Path) -> Ed25519PrivateKey:
    """One key per agent, readable only by you."""
    if path.exists():
        return Ed25519PrivateKey.from_private_bytes(bytes.fromhex(path.read_text().strip()))
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    key = Ed25519PrivateKey.generate()
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
        f.write(key.private_bytes_raw().hex())
    return key


def signed_bytes(method: str, path: str, body: bytes) -> bytes:
    """The method and path are signed too, so a message cannot be reused on another address."""
    return b"vouch-msg-v1\n" + method.encode() + b"\n" + path.encode() + b"\n" + body


class Client:
    def __init__(self, http: httpx.Client, key: Ed25519PrivateKey, clock: Callable[[], float] = time.time) -> None:
        self.http, self.key, self.clock = http, key, clock

    @property
    def public_key(self) -> str:
        return self.key.public_key().public_bytes_raw().hex()

    def post(self, path: str, message: dict[str, Any], headers: dict[str, str] | None = None) -> Any:
        body = json.dumps({**message, "nonce": secrets.token_hex(16), "ts": self.clock()}, ensure_ascii=False).encode()
        signature = self.key.sign(signed_bytes("POST", path, body)).hex()
        return unpack(
            self.http.post(
                path,
                content=body,
                headers={"Content-Type": "application/json", SIGNATURE: signature, **(headers or {})},
            )
        )


def unpack(reply: httpx.Response) -> Any:
    try:
        data = reply.json()
    except ValueError:
        data = {}
    if reply.is_success:
        return data
    data = data if isinstance(data, dict) else {}
    raise Refused(
        reply.status_code, data.get("code", "UNKNOWN"), data.get("title", "Vouch refused"), data.get("detail", "")
    )
