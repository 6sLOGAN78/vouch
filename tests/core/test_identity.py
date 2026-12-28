"""Identity: who sent this? Each refusal below is worked out from the rules in the job brief."""

from __future__ import annotations

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from tests.core.conftest import Net
from vouch_server.agents import identity
from vouch_server.core.context import new_id
from vouch_server.core.db import insert, one
from vouch_server.core.errors import VouchError
from vouch_server.core.settings import Settings

RULES = Settings().job
PATH = "/api/jobs"
METHOD = "POST"
NOW = 1_798_700_000.0


def public_hex(key: Ed25519PrivateKey) -> str:
    raw = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return raw.hex()


def sign(key: Ed25519PrivateKey, method: str, path: str, body: bytes) -> str:
    return key.sign(identity.signed_bytes(method, path, body)).hex()


def message(agent_id: str, ts: float, nonce: str = "n" * 20) -> bytes:
    return f'{{"agent_id":"{agent_id}","nonce":"{nonce}","ts":{ts},"text":"hello"}}'.encode()


@pytest.fixture
def key() -> Ed25519PrivateKey:
    return Ed25519PrivateKey.generate()


@pytest.fixture
def agent(net: Net, key: Ed25519PrivateKey) -> str:
    """A real agent with a real key, under an active owner."""
    agent_id = new_id("ag")
    with net.ctx.db.tx() as c:
        insert(
            c,
            "owners",
            id="own_wander",
            name="wander",
            name_skeleton="wander",
            user_id="u_asha",
            token_hash="x",
            verified=1,
            created_at=NOW,
        )
        insert(
            c,
            "agents",
            id=agent_id,
            owner_id="own_wander",
            name="wander/planner",
            kind="single",
            hosting="external",
            public_key=public_hex(key),
            permissions="[]",
            last_seen=NOW,
            created_at=NOW,
        )
    return agent_id


def check(net: Net, *, now: float = NOW, method: str = METHOD, path: str = PATH, body: bytes, sig: str) -> dict:
    with net.ctx.db.tx() as c:
        agent, _ = identity.verify(c, now, RULES, method, path, body, sig)
    return agent


def expect_refused(net: Net, code: str, **kwargs: object) -> None:
    with pytest.raises(VouchError) as refused:
        check(net, **kwargs)  # type: ignore[arg-type]
    assert refused.value.code == code


def test_a_good_message_returns_the_agent(net: Net, key: Ed25519PrivateKey, agent: str) -> None:
    body = message(agent, NOW)
    assert check(net, body=body, sig=sign(key, METHOD, PATH, body))["id"] == agent


def test_a_changed_body_is_refused(net: Net, key: Ed25519PrivateKey, agent: str) -> None:
    signed = message(agent, NOW)
    sent = message(agent, NOW).replace(b"hello", b"HELLO")
    expect_refused(net, "BAD_SIGNATURE", body=sent, sig=sign(key, METHOD, PATH, signed))


def test_another_agents_key_is_refused(net: Net, agent: str) -> None:
    intruder = Ed25519PrivateKey.generate()
    body = message(agent, NOW)
    expect_refused(net, "BAD_SIGNATURE", body=body, sig=sign(intruder, METHOD, PATH, body))


def test_the_same_signature_on_a_different_path_is_refused(net: Net, key: Ed25519PrivateKey, agent: str) -> None:
    body = message(agent, NOW)
    sig = sign(key, METHOD, "/api/jobs/1", body)
    expect_refused(net, "BAD_SIGNATURE", path="/api/jobs/2", body=body, sig=sig)


def test_a_nonce_used_twice_is_refused(net: Net, key: Ed25519PrivateKey, agent: str) -> None:
    body = message(agent, NOW)
    sig = sign(key, METHOD, PATH, body)
    check(net, body=body, sig=sig)
    expect_refused(net, "REPLAYED_NONCE", body=body, sig=sig)


@pytest.mark.parametrize("offset", [61, -61], ids=["61s-old", "61s-future"])
def test_messages_61_seconds_away_from_now_are_too_old(
    net: Net, key: Ed25519PrivateKey, agent: str, offset: int
) -> None:
    body = message(agent, NOW + offset)
    expect_refused(net, "MESSAGE_TOO_OLD", body=body, sig=sign(key, METHOD, PATH, body))


def test_an_unknown_agent_is_refused(net: Net, key: Ed25519PrivateKey, agent: str) -> None:
    body = message("ag_nobody", NOW)
    expect_refused(net, "UNKNOWN_AGENT", body=body, sig=sign(key, METHOD, PATH, body))


def test_a_stopped_agent_is_refused(net: Net, key: Ed25519PrivateKey, agent: str) -> None:
    with net.ctx.db.tx() as c:
        c.execute("UPDATE agents SET status = 'stopped' WHERE id = ?", (agent,))
    body = message(agent, NOW)
    expect_refused(net, "AGENT_STOPPED", body=body, sig=sign(key, METHOD, PATH, body))


def test_an_agent_of_a_suspended_owner_is_refused(net: Net, key: Ed25519PrivateKey, agent: str) -> None:
    with net.ctx.db.tx() as c:
        c.execute("UPDATE owners SET status = 'suspended' WHERE id = 'own_wander'")
    body = message(agent, NOW)
    expect_refused(net, "AGENT_STOPPED", body=body, sig=sign(key, METHOD, PATH, body))


def test_an_old_nonce_cleaned_up_still_cannot_be_replayed(net: Net, key: Ed25519PrivateKey, agent: str) -> None:
    body = message(agent, NOW)
    sig = sign(key, METHOD, PATH, body)
    check(net, body=body, sig=sig)

    later = NOW + 200
    with net.ctx.db.tx() as c:
        identity.forget_old_nonces(c, later, RULES)
        assert one(c, "SELECT nonce FROM nonces WHERE agent_id = ?", agent) is None

    expect_refused(net, "MESSAGE_TOO_OLD", now=later, body=body, sig=sig)
