"""Short-lived, optional Redis state. SQLite always checks visibility and ownership."""

import hmac
import json
import re
import secrets
import time
from contextlib import suppress
from importlib import import_module
from typing import Any
from urllib.parse import urlsplit

from vouch_server.core.settings import BadSetup
from vouch_server.platform import logs

# Match the existing sliding window. An attempt consumes either all budgets or none.
_WINDOW = """
for _, key in ipairs(KEYS) do
    redis.call('ZREMRANGEBYSCORE', key, '-inf', tonumber(ARGV[1]) - 60000)
    if redis.call('ZCARD', key) >= tonumber(ARGV[2]) then return 0 end
end
for _, key in ipairs(KEYS) do
    redis.call('ZADD', key, ARGV[1], ARGV[3])
    redis.call('EXPIRE', key, 60)
end
return 1
"""


class Shared:
    def __init__(self, client: Any, secret: str):
        self.client = client
        self.secret = secret.encode()
        self.retry_at = 0.0

    def _key(self, key: str) -> str:
        # No addresses, user IDs or unsalted email hashes in Redis.
        return "vouch:" + hmac.digest(self.secret, key.encode(), "sha256").hex()

    def _call(self, method: str, *args: Any) -> Any:
        if time.monotonic() < self.retry_at:
            return None
        try:
            return getattr(self.client, method)(*args)
        except Exception:
            self.retry_at = time.monotonic() + 5
            logs.log("redis_unavailable", "warning")
            return None

    def refused(self, keys: tuple[str, ...], limit: int, now: float) -> bool:
        names = [self._key("rate:" + k) for k in keys]
        result = self._call("eval", _WINDOW, len(keys), *names, int(now * 1000), limit, secrets.token_hex(12))
        return bool(result == 0)

    def first_page(self, limit: int) -> list[str] | None:
        raw = self._call("get", self._key(f"first:{limit}"))
        if not isinstance(raw, str) or len(raw) > 2048:
            return None
        try:
            ids = json.loads(raw)
        except (ValueError, RecursionError):
            return None
        if (
            isinstance(ids, list)
            and 0 < len(ids) <= limit + 1
            and all(isinstance(i, str) and re.fullmatch("post_[0-9a-f]{16}", i) for i in ids)
        ):
            return ids
        return None

    def cache_page(self, limit: int, ids: list[str]) -> None:
        if ids:
            self._call("setex", self._key(f"first:{limit}"), 3, json.dumps(ids))

    def close(self) -> None:
        with suppress(Exception):
            self.client.close()


def connect(url: str, secret: str) -> Shared | None:
    try:
        endpoint = urlsplit(url)
        if endpoint.scheme not in ("redis", "rediss") or not endpoint.hostname or endpoint.query or endpoint.fragment:
            raise ValueError
        redis = import_module("redis")
        retry = import_module("redis.retry").Retry(import_module("redis.backoff").NoBackoff(), 0)
        client = redis.Redis.from_url(
            url, decode_responses=True, socket_connect_timeout=0.1, socket_timeout=0.1, retry=retry
        )
    except ImportError:
        logs.log("redis_extra_missing", "warning")
        return None
    except ValueError:
        raise BadSetup("VOUCH_REDIS_URL needs a redis or rediss URL without query options") from None
    return Shared(client, secret)
