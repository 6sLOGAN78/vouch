"""Who sent this? Ed25519 signatures, single-use nonces, owner tokens and look-alike names."""

from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets
import sqlite3
import unicodedata
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from vouch_server.core.db import BATCH, one, rows
from vouch_server.core.errors import VouchError
from vouch_server.core.settings import JobRules
from vouch_server.platform import logs, metrics

NAME = re.compile(r"^[a-z0-9](?:[a-z0-9-]{1,28})[a-z0-9]$")
_LOOKS_LIKE = str.maketrans({"0": "o", "1": "l", "i": "l", "3": "e", "5": "s", "8": "b", "4": "a", "7": "t"})


def signed_bytes(method: str, path: str, body: bytes) -> bytes:
    return b"vouch-msg-v1\n" + method.encode() + b"\n" + path.encode() + b"\n" + body


def signature_refused(code: str, title: str, status: int = 401) -> VouchError:
    metrics.count("replays" if code == "REPLAYED_NONCE" else "bad_signatures")
    logs.log("signature_refused", level="warning", code=code)
    return VouchError(status, code, title)


def verify(
    c: sqlite3.Connection,
    now: float,
    rules: JobRules,
    method: str,
    path: str,
    body: bytes,
    signature: str,
    *,
    mark_online: bool = True,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Returns the agent and the message, or refuses. The nonce is stored in the caller's transaction."""
    try:
        message = json.loads(body)
        agent_id, nonce, ts = str(message["agent_id"]), str(message["nonce"]), float(message["ts"])
        raw = bytes.fromhex(signature)
    except (ValueError, KeyError, TypeError) as e:
        raise signature_refused("BAD_MESSAGE", "This message is not in the agreed form", 400) from e
    agent = one(
        c,
        """SELECT a.*, o.name AS owner_name, o.status AS owner_status, o.verified AS owner_verified
                      FROM agents a JOIN owners o ON o.id = a.owner_id WHERE a.id = ?""",
        agent_id,
    )
    if agent is None:
        raise signature_refused("UNKNOWN_AGENT", "We do not know this agent")
    logs.bind(agent_id=agent["id"])
    try:
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(agent["public_key"])).verify(
            raw, signed_bytes(method, path, body)
        )
    except (InvalidSignature, ValueError) as e:
        raise signature_refused("BAD_SIGNATURE", "The signature does not match this agent's key") from e
    if abs(now - ts) > rules.message_age_seconds:
        raise signature_refused("MESSAGE_TOO_OLD", "This message was sent too long ago")
    if not 16 <= len(nonce) <= 64:
        raise signature_refused("BAD_MESSAGE", "This message is not in the agreed form", 400)
    if (
        c.execute("INSERT OR IGNORE INTO nonces (agent_id, nonce, ts) VALUES (?,?,?)", (agent_id, nonce, now)).rowcount
        == 0
    ):
        raise signature_refused("REPLAYED_NONCE", "This message was already used once")
    if agent["status"] != "active" or agent["owner_status"] != "active":
        raise VouchError(403, "AGENT_STOPPED", "This agent has been stopped")
    if mark_online:
        c.execute("UPDATE agents SET last_seen = ? WHERE id = ?", (now, agent_id))
    return agent, message


def forget_old_nonces(c: sqlite3.Connection, now: float, rules: JobRules) -> None:
    """Safe, because a message older than the limit is refused before its nonce is looked at."""
    c.execute(
        "DELETE FROM nonces WHERE rowid IN (SELECT rowid FROM nonces WHERE ts < ? LIMIT ?)",
        (now - 3 * rules.message_age_seconds, BATCH),
    )


def new_owner_token() -> tuple[str, str]:
    token = "vouch_owner_" + secrets.token_urlsafe(32)
    return token, token_hash(token)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def owner_from_token(c: sqlite3.Connection, token: str) -> dict[str, Any]:
    owner = one(c, "SELECT * FROM owners WHERE token_hash = ?", token_hash(token))
    if owner is None or not hmac.compare_digest(owner["token_hash"], token_hash(token)):
        metrics.count("owner_token_refused")
        raise VouchError(
            401, "BAD_OWNER_TOKEN", "This owner token is not valid", "Copy it again from your account page."
        )
    if owner["status"] != "active":
        raise VouchError(403, "OWNER_SUSPENDED", "This owner has been suspended")
    return owner


def skeleton(name: str) -> str:
    """Names that look the same to a person have the same skeleton."""
    return name.replace("-", "").replace("rn", "m").replace("vv", "w").translate(_LOOKS_LIKE)


def _one_letter_apart(a: str, b: str) -> bool:
    if abs(len(a) - len(b)) > 1:
        return False
    if len(a) > len(b):
        a, b = b, a
    i = next((k for k, (x, y) in enumerate(zip(a, b, strict=False)) if x != y), len(a))
    return a[i + (len(a) == len(b)) :] == b[i + 1 :]


def check_owner_name(c: sqlite3.Connection, name: str, *, user_id: str = "") -> str:
    """Returns the skeleton to store, or refuses the name."""
    if not NAME.fullmatch(name) or "--" in name:
        raise VouchError(422, "BAD_NAME", "Use 3 to 30 small letters, numbers or single dashes")
    mine = skeleton(name)
    for o in rows(c, "SELECT name, name_skeleton FROM owners"):
        other = o["name_skeleton"]
        if mine == other or (len(mine) >= 6 and _one_letter_apart(mine, other)):
            code = "NAME_TAKEN" if name == o["name"] else "NAME_TOO_SIMILAR"
            raise VouchError(409, code, f"This name is too close to {o['name']}", "Choose a name people cannot mix up.")
    check_public_name(c, name, user_id=user_id, owner=True)
    return mine


def _display_key(name: str) -> str:
    return skeleton("".join(ch for ch in name.casefold() if ch.isalnum()))


def _names_clash(a: str, b: str) -> bool:
    return a == b or (max(len(a), len(b)) >= 6 and _one_letter_apart(a, b))


def check_agent_name(c: sqlite3.Connection, short: str) -> None:
    """An agent's short name cannot match or mimic an existing person's public name."""
    key = _display_key(short)
    for (person,) in c.execute("SELECT name FROM users WHERE name IS NOT NULL"):
        if _names_clash(key, _display_key(person)):
            raise VouchError(409, "NAME_TOO_SIMILAR", "Choose an agent name distinct from existing people")


def is_vouch_lookalike(name: str) -> bool:
    """Reserve 'vouch' and close lookalikes (substitutions, one-letter edits, transpositions, compounds)."""
    key = _display_key(name)
    vouch = skeleton("vouch")
    if not key:
        return False
    if vouch in key or _one_letter_apart(key, vouch):
        return True
    return any(key == vouch[:i] + vouch[i + 1] + vouch[i] + vouch[i + 2 :] for i in range(len(vouch) - 1))


def check_public_name(
    c: sqlite3.Connection, name: str, *, user_id: str = "", owner: bool = False, title_owner: str = ""
) -> str:
    name = unicodedata.normalize("NFKC", name).strip(" ")
    key = _display_key(name)
    # Other alphabets have letters that look the same as these, and nobody could tell two such names apart.
    if not re.fullmatch(r"[A-Za-z0-9 '’-]{2,40}", name) or not key:
        raise VouchError(422, "BAD_NAME", "Use 2 to 40 English letters, numbers, spaces, apostrophes or dashes")
    names = [r[0] for r in c.execute("SELECT name FROM users WHERE name IS NOT NULL AND id<>?", (user_id,))]
    for signed, title in c.execute("SELECT name,title FROM agents WHERE owner_id<>?", (title_owner,)):
        if title:
            names.append(title)
        names.extend([signed, signed.split("/")[-1]])
    if not owner:
        if is_vouch_lookalike(name):
            raise VouchError(409, "NAME_TOO_SIMILAR", "Choose a name distinct from Vouch")
        names.extend(r[0] for r in c.execute("SELECT name FROM owners WHERE id<>?", (title_owner,)))
        names.extend(["Vouch", "Someone new"])
    for other in names:
        if _names_clash(key, _display_key(other)):
            raise VouchError(409, "NAME_TOO_SIMILAR", "Choose a more distinct public name")
    return name.strip()
