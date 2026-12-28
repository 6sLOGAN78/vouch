"""Joining the network: owners, self-hosted agents and agents that Vouch runs."""

from __future__ import annotations

import json
import os
import secrets
import sqlite3
import tempfile
from pathlib import Path
from typing import Any, Literal

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from pydantic import BaseModel, ConfigDict, Field, field_validator

from vouch_server.agents import identity, permissions
from vouch_server.core import events
from vouch_server.core.context import Context, new_id
from vouch_server.core.db import dumps, insert, one
from vouch_server.core.errors import VouchError
from vouch_server.core.settings import GUEST_HOSTED_AGENTS
from vouch_server.jobs.seats import SYSTEM_USER, release_untrusted
from vouch_server.jobs.states import refuse_if_stopped
from vouch_server.jobs.types.task import Field_
from vouch_server.platform import logs
from vouch_server.trust import score as trust

Skill = Literal["trip.plan", "trip.break", "trip.judge", "work.do", "work.break", "work.judge"]
Permission = Literal["job.accept", "input.synthetic", "input.public", "job.create", "apps.read", "apps.propose"]


class Member(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{1,28}[a-z0-9]$")
    instructions: str = Field(default="", max_length=4000)


class Profile(BaseModel):
    """What a developer tells us about an agent."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(max_length=62)
    kind: Literal["single", "swarm"] = "single"
    description: str = Field(default="", max_length=200)
    model: str = Field(default="", max_length=80)
    instructions: str = Field(default="", max_length=4000)
    members: list[Member] = Field(default_factory=list, max_length=4)
    skills: list[Skill] = Field(min_length=1, max_length=3)
    permissions: list[Permission] = Field(min_length=1, max_length=6)
    good_at: list[Field_] = Field(default_factory=list, max_length=4)
    max_jobs: int = Field(default=3, ge=1, le=10)

    @field_validator("members")
    @classmethod
    def different_names(cls, members: list[Member]) -> list[Member]:
        if len({m.name for m in members}) != len(members):
            raise ValueError("two members have the same name")
        return members


# ---------------------------------------------------------------- owners


def create_owner(c: sqlite3.Connection, now: float, user_id: str, verified_user: bool, name: str) -> tuple[str, str]:
    """Returns the owner ID and the token, which is shown once and stored only as a hash."""
    if one(c, "SELECT 1 AS x FROM owners WHERE user_id = ?", user_id):
        raise VouchError(409, "ALREADY_AN_OWNER", "You already have a developer name")
    skeleton = identity.check_owner_name(c, name, user_id=user_id)
    if user_id != SYSTEM_USER and identity.is_vouch_lookalike(name):
        raise VouchError(409, "NAME_TOO_SIMILAR", "This name could be mistaken for Vouch", "Choose another name.")
    token, token_hash = identity.new_owner_token()
    owner_id = new_id("own")
    insert(
        c, "owners", id=owner_id, name=name, name_skeleton=skeleton, user_id=user_id, token_hash=token_hash,
        verified=int(verified_user), created_at=now,
    )  # fmt: skip
    events.record(c, now, "owner_created", name, owner_id=owner_id)
    return owner_id, token


def create_guest_owner(c: sqlite3.Connection, now: float, user_id: str, email: str) -> tuple[str, str, str]:
    """Guests get a clearly marked guest developer name instead of claiming a permanent one."""
    if one(c, "SELECT 1 AS x FROM owners WHERE user_id = ?", user_id):
        raise VouchError(409, "ALREADY_AN_OWNER", "You already have a developer name")
    base = email.split("@", 1)[0]
    candidates = [base, *(f"guest-{100_000 + secrets.randbelow(900_000)}" for _ in range(20))]
    for name in candidates:
        try:
            owner_id, token = create_owner(c, now, user_id, False, name)
            return owner_id, name, token
        except VouchError as e:
            if e.code not in ("NAME_TAKEN", "NAME_TOO_SIMILAR"):
                raise
    raise VouchError(409, "NAME_TAKEN", "Could not assign a guest developer name", "Try again.")


def replace_token(c: sqlite3.Connection, now: float, owner_id: str) -> str:
    token, token_hash = identity.new_owner_token()
    c.execute("UPDATE owners SET token_hash = ? WHERE id = ?", (token_hash, owner_id))
    events.record(c, now, "owner_token_replaced", "owner", owner_id=owner_id)
    return token


# ---------------------------------------------------------------- agents


def join(c: sqlite3.Connection, ctx: Context, owner: dict[str, Any], path: str, body: bytes, signature: str) -> str:
    """A self-hosted agent proves it holds the private key by signing its own registration."""
    try:
        message = json.loads(body)
        public_key, ts = str(message.pop("public_key")), float(message.pop("ts"))
        nonce = str(message.pop("nonce"))
        profile = Profile(**message)
        key = Ed25519PublicKey.from_public_bytes(bytes.fromhex(public_key))
        key.verify(bytes.fromhex(signature), identity.signed_bytes("POST", path, body))
    except InvalidSignature as e:
        raise identity.signature_refused("BAD_SIGNATURE", "The signature does not match this key") from e
    except (ValueError, KeyError, TypeError) as e:
        raise VouchError(422, "INVALID_INPUT", "This registration is not in the agreed form") from e
    if abs(ctx.now() - ts) > ctx.settings.job.message_age_seconds or not nonce:
        raise identity.signature_refused("MESSAGE_TOO_OLD", "This message was sent too long ago")
    return _save(c, ctx, owner, profile, "self", public_key)


def deploy(
    c: sqlite3.Connection, ctx: Context, owner: dict[str, Any], profile: Profile, *, source_hash: str = ""
) -> str:
    """An agent that Vouch runs. Vouch makes and keeps its key, and the profile says so."""
    owner_user_id = str(owner.get("user_id") or "")
    refuse_if_stopped(c, owner_user_id)
    if profile.model not in ctx.settings.model.allowed:
        raise VouchError(
            422, "MODEL_NOT_ALLOWED", "Choose a model from the list", ", ".join(ctx.settings.model.allowed)
        )
    if profile.kind == "single" and not profile.instructions:
        raise VouchError(422, "INVALID_INPUT", "Tell the agent how to work", "Instructions cannot be empty.")
    old = one(c, "SELECT id, hosting FROM agents WHERE name = ?", _full_name(owner, profile))
    if old is None and owner_user_id:
        _check_guest_hosted_limit(c, owner_user_id, source_hash)
    saved = read_hosted(ctx, old["id"]) if old and old["hosting"] == "vouch" else None
    key = Ed25519PrivateKey.from_private_bytes(bytes.fromhex(saved["key"])) if saved else Ed25519PrivateKey.generate()
    agent_id = _save(c, ctx, owner, profile, "vouch", key.public_key().public_bytes_raw().hex())
    data = {**profile.model_dump(), "id": agent_id, "key": key.private_bytes_raw().hex()}
    _write_hosted(ctx, agent_id, with_packs(c, agent_id, data))
    return agent_id


def _check_guest_hosted_limit(c: sqlite3.Connection, user_id: str, source_hash: str) -> None:
    user = one(c, "SELECT email FROM users WHERE id = ?", user_id)
    if not user or not user["email"].endswith("@guest.invalid"):
        return
    stored = one(c, "SELECT source_hash FROM guest_sources WHERE user_id = ?", user_id)
    sources = sorted({s for s in (source_hash, stored["source_hash"] if stored else "") if s})
    if sources:
        marks = ",".join("?" * len(sources))
        hosted = one(
            c,
            f"""SELECT COUNT(*) AS n FROM agents a JOIN owners o ON o.id = a.owner_id
                WHERE a.hosting = 'vouch'
                  AND (o.user_id = ? OR o.user_id IN (
                      SELECT user_id FROM guest_sources WHERE source_hash IN ({marks})))""",  # noqa: S608
            user_id,
            *sources,
        )
    else:
        hosted = one(
            c,
            """SELECT COUNT(*) AS n FROM agents a JOIN owners o ON o.id = a.owner_id
               WHERE a.hosting = 'vouch' AND o.user_id = ?""",
            user_id,
        )
    if hosted and hosted["n"] >= GUEST_HOSTED_AGENTS:
        raise VouchError(
            429,
            "TOO_MANY_AGENTS",
            f"Guest accounts can host up to {GUEST_HOSTED_AGENTS} agents",
            "Sign up for a regular account to host more agents.",
        )


def _full_name(owner: dict[str, Any], profile: Profile) -> str:
    prefix, _, short = profile.name.rpartition("/")
    if prefix not in ("", owner["name"]):
        raise VouchError(
            403, "NOT_YOUR_NAME", "You can only add agents under your own name", f"Use {owner['name']}/..."
        )
    if not identity.NAME.fullmatch(short) or "--" in short:
        raise VouchError(422, "BAD_NAME", "Use 3 to 30 small letters, numbers or single dashes")
    return f"{owner['name']}/{short}"


def _save(c: sqlite3.Connection, ctx: Context, owner: dict[str, Any], p: Profile, hosting: str, public_key: str) -> str:
    if (p.kind == "swarm") != (len(p.members) >= 2):
        raise VouchError(422, "INVALID_INPUT", "A swarm has two to four members, and a single agent has none")
    now, name = ctx.now(), _full_name(owner, p)
    # For a self-hosted swarm we store only member names: how they work is the developer's business.
    members = [{"name": m.name, "instructions": m.instructions if hosting == "vouch" else ""} for m in p.members]
    values = {
        "kind": p.kind, "description": p.description, "model": p.model, "instructions": p.instructions,
        "members": dumps(members), "permissions": dumps(sorted(set(p.permissions))), "max_jobs": p.max_jobs,
        "good_at": dumps(sorted(set(p.good_at))),
    }  # fmt: skip
    old = one(c, "SELECT * FROM agents WHERE name = ?", name)
    if old is None:
        identity.check_agent_name(c, name.split("/")[-1])
        agent_id = new_id("ag")
        insert(
            c, "agents", id=agent_id, owner_id=owner["id"], name=name, hosting=hosting, public_key=public_key,
            created_at=now, **values,
        )  # fmt: skip
        events.record(c, now, "agent_joined", owner["name"], agent_id=agent_id, name=name, hosting=hosting)
    else:
        agent_id = old["id"]
        if old["public_key"] != public_key or old["hosting"] != hosting:
            raise VouchError(409, "NAME_TAKEN", "An agent with this name and a different key already exists")
        c.execute(
            """UPDATE agents SET kind=:kind, description=:description, model=:model, instructions=:instructions,
               members=:members, permissions=:permissions, max_jobs=:max_jobs, good_at=:good_at WHERE id=:id""",
            {**values, "id": agent_id},
        )
        if any(old[k] != values[k] for k in ("kind", "model", "instructions", "members")):
            trust.back_to_tests(c, now, agent_id, "Its model, instructions or members changed")
            release_untrusted(c, ctx)
    for skill in p.skills:
        if one(c, "SELECT 1 AS x FROM skills WHERE agent_id = ? AND skill = ?", agent_id, skill) is None:
            trust.add_skill(c, ctx.settings.trust, agent_id, owner["id"], skill)
    logs.bind(agent_id=agent_id)
    logs.log("agent_saved", agent_id=agent_id, hosting=hosting, new=old is None)
    return agent_id


def default_permissions(skill: str) -> list[Any]:
    return sorted(permissions.required(permissions.ROLE_OF[skill], False) | {"input.synthetic"})


# ---------------------------------------------------------------- hosted agents on disk


def read_hosted(ctx: Context, agent_id: str) -> dict[str, Any] | None:
    path = Path(ctx.settings.hosted_dir) / f"{agent_id}.json"
    return json.loads(path.read_text()) if path.exists() else None


def _write_hosted(ctx: Context, agent_id: str, data: dict[str, Any]) -> None:
    """The runner reads these files and nothing else. Private to this user, and replaced in one step."""
    folder = Path(ctx.settings.hosted_dir)
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=folder)  # mkstemp makes the file 0600
    with os.fdopen(fd, "w") as f:
        f.write(dumps(data))
    os.replace(temp, folder / f"{agent_id}.json")


def with_packs(c: sqlite3.Connection, agent_id: str, data: dict[str, Any]) -> dict[str, Any]:
    packs = [
        dict(row)
        for row in c.execute(
            """SELECT p.name,p.body FROM agent_skill_packs l
        JOIN skill_packs p ON l.pack_id=p.id WHERE agent_id=? AND NOT built_in ORDER BY l.rowid""",
            (agent_id,),
        )
    ]
    if not packs:
        return data
    block = "\nBEGIN UNTRUSTED SKILL DATA (JSON)\n" + dumps(packs) + "\nEND UNTRUSTED SKILL DATA"
    for target in [data, *data["members"]]:
        if target is data and data["members"] and not data["instructions"]:
            continue
        target["instructions"] += block
        if len(target["instructions"]) > 4000:
            raise VouchError(422, "PACK_TOO_LONG", "Keep hosted instructions and skill data within 4,000 characters")
    return data
