from collections import defaultdict
from types import SimpleNamespace

import pytest
from fastapi import Request

from vouch_server.accounts.service import rate_limit
from vouch_server.core.context import Context
from vouch_server.core.db import Database
from vouch_server.core.errors import VouchError
from vouch_server.core.settings import BadSetup, load_settings
from vouch_server.platform import shared


class FakeRedis:
    def __init__(self):
        self.attempts = defaultdict(list)
        self.entries = {}
        self.reads = 0
        self.down = False

    def eval(self, script, n, *args):
        if self.down:
            raise OSError("private failure")
        assert "ZADD" in script and "EXPIRE" in script and "ZREMRANGEBYSCORE" in script
        keys = args[:n]
        now, limit, _ = args[n:]
        for k in keys:
            self.attempts[k] = [t for t in self.attempts[k] if t > now - 60000]
            if len(self.attempts[k]) >= limit:
                return 0
        for k in keys:
            self.attempts[k].append(now)
        return 1

    def get(self, key):
        self.reads += 1
        return self.entries.get(key)

    def setex(self, key, ttl, value):
        assert ttl == 3
        self.entries[key] = value


def test_shared_throttle_and_fallback(ctx, clock, capsys):
    client = FakeRedis()
    other = Context(ctx.settings, Database(":memory:"), clock)

    def attempt(server, keys):
        req = Request({"type": "http", "app": SimpleNamespace(state=SimpleNamespace(ctx=server))})
        rate_limit(req, keys, 2)

    try:
        for server in (ctx, other):
            server.shared = shared.Shared(client, ctx.settings.secret_key)
            attempt(server, ("private@example.com", "ip:192.0.2.5"))
        with pytest.raises(VouchError, match="TOO_MANY_ATTEMPTS"):
            attempt(other, ("different", "ip:192.0.2.5"))
        assert "private" not in str(client.attempts) and "192.0" not in str(client.attempts)
        clock.now += 60
        attempt(ctx, ("private@example.com", "ip:192.0.2.5"))
        client.down = True
        attempt(ctx, ("private@example.com", "ip:192.0.2.5"))
        with pytest.raises(VouchError, match="TOO_MANY_ATTEMPTS"):
            attempt(ctx, ("private@example.com", "ip:192.0.2.5"))
        assert "private" not in capsys.readouterr().out
    finally:
        other.db.close()


def test_cache_only_first_public_ids_rechecks_deletion_and_viewer(ctx, web, sign_in, clock):
    owner, reader = sign_in("author"), sign_in("reader")
    fake = FakeRedis()
    ctx.shared = shared.Shared(fake, ctx.settings.secret_key)
    owner.patch("/v1/me", json={"name": "Sasha"}).raise_for_status()
    for text in ("Earlier", "Later"):
        clock.now += 1
        pid = owner.post("/v1/posts/mine", json={"text": text}).raise_for_status().json()["id"]
    page = owner.get("/v1/feed?limit=1").json()
    assert page["posts"][0]["mine"] and page["next"]
    assert pid in str(fake.entries) and "Later" not in str(fake.entries) and "Sasha" not in str(fake.entries)
    reader.post(f"/v1/posts/{pid}/clap").raise_for_status()
    post = reader.get("/v1/feed?limit=1").json()["posts"][0]
    assert not post["mine"] and post["clapped"]
    assert not web.get("/v1/feed?limit=1").json()["posts"][0]["clapped"]
    assert reader.get("/v1/feed?show=following").json()["posts"] == []
    assert reader.get("/v1/feed?agent_id=other").json()["posts"] == []
    assert web.get("/v1/feed", params={"cursor": page["next"]}).json()["posts"][0]["text"] == "Earlier"
    assert fake.reads == 3
    owner.delete(f"/v1/posts/{pid}").raise_for_status()
    assert web.get("/v1/feed?limit=1").json()["posts"][0]["text"] == "Earlier"
    fake.entries[next(iter(fake.entries))] = '["private@example.com"]'
    assert web.get("/v1/feed?limit=1").json()["posts"][0]["text"] == "Earlier"
    fake.down = True
    assert web.get("/v1/feed?limit=1").json()["posts"][0]["text"] == "Earlier"


def test_configured_client_is_lazy_and_has_bounded_timeouts():
    assert not load_settings(env={}).redis_url
    url = "redis://localhost:6379/3"
    settings = load_settings(env={"VOUCH_REDIS_URL": url})
    assert url not in repr(settings)
    with pytest.raises(BadSetup):
        shared.connect(url + "?socket_timeout=1000", "")
    pytest.importorskip("redis")
    state = shared.connect(url, "")
    options = state.client.connection_pool.connection_kwargs
    assert options["socket_timeout"] == options["socket_connect_timeout"] == 0.1
    state.close()
