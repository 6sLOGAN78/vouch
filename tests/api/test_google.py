"""A fake provider signs real ID tokens with a disposable, in-memory key."""

import base64
import hashlib
import secrets
import time
from contextlib import closing
from urllib.parse import parse_qsl, urlsplit

import httpx
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from vouch_server.accounts import google
from vouch_server.api.app import create_app
from vouch_server.core.settings import BadSetup, load_settings

ORIGIN = "https://vouch.example"
START = "/v1/auth/google/start"
CALLBACK = "/v1/auth/google/callback"


class Provider:
    def __init__(self, jwt, settings, private):
        self.jwt = jwt
        self.settings = settings
        self.private = private
        self.signer = private
        self.changes = {}
        self.requests = []
        self.kid = "primary"
        self.code = secrets.token_urlsafe()
        self.down = False

    def start(self, web):
        response = web.get(START, follow_redirects=False)
        assert response.status_code == 302
        url = urlsplit(response.headers["location"])
        assert url.scheme == "https" and url.netloc == "accounts.google.com"
        self.params = dict(parse_qsl(url.query))
        assert self.params["scope"] == "openid email profile"
        assert self.params["response_type"] == "code" and self.params["code_challenge_method"] == "S256"
        assert self.params["redirect_uri"] == ORIGIN + CALLBACK
        assert self.params["client_id"] == self.settings.google_client_id
        assert self.settings.google_client_secret not in url.query
        cookie = response.headers["set-cookie"]
        assert "HttpOnly" in cookie and "Secure" in cookie and "SameSite=lax" in cookie
        assert response.headers["cache-control"] == "no-store"
        return {"state": self.params["state"], "code": self.code}

    def reply(self, request):
        self.requests.append(request)
        if self.down:
            return httpx.Response(503, json={"error": "private@example.com"})
        if str(request.url) == "https://www.googleapis.com/oauth2/v3/certs":
            public = self.jwt.algorithms.RSAAlgorithm.to_jwk(self.private.public_key(), as_dict=True)
            return httpx.Response(200, json={"keys": [dict(public, kid="primary", use="sig", alg="RS256")]})
        assert str(request.url) == "https://oauth2.googleapis.com/token"
        assert request.method == "POST"
        data = dict(parse_qsl(request.content.decode()))
        digest = hashlib.sha256(data.pop("code_verifier").encode()).digest()
        assert base64.urlsafe_b64encode(digest).rstrip(b"=").decode() == self.params["code_challenge"]
        assert data == dict(
            grant_type="authorization_code",
            code=self.code,
            client_id=self.settings.google_client_id,
            client_secret=self.settings.google_client_secret,
            redirect_uri=ORIGIN + CALLBACK,
        )
        now = int(time.time())
        payload = dict(
            iss="https://accounts.google.com",
            aud=self.settings.google_client_id,
            iat=now,
            exp=now + 300,
            nonce=self.params["nonce"],
            sub="test-account",
            email="Case@Example.com",
            email_verified=True,
            hd="example.com",
        )
        payload.update(self.changes)
        signed = self.jwt.encode(payload, self.signer, algorithm="RS256", headers={"kid": self.kid})
        return httpx.Response(200, json={"id_token": signed, "access_token": secrets.token_urlsafe()})

    def finish(self, web):
        return web.get(CALLBACK, params=self.start(web), follow_redirects=False)


@pytest.fixture(scope="module")
def private():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture
def provider(private, monkeypatch, clock):
    jwt = pytest.importorskip("jwt")
    settings = load_settings(
        env={
            "VOUCH_GOOGLE_CLIENT_ID": "client.example",
            "VOUCH_GOOGLE_CLIENT_SECRET": secrets.token_urlsafe(),
            "VOUCH_ALLOWED_ORIGINS": ORIGIN,
            "VOUCH_SECRET_KEY": secrets.token_urlsafe(),
            "VOUCH_DB": ":memory:",
        }
    )
    fake = Provider(jwt, settings, private)
    app = create_app(settings, clock)
    with TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN}) as browser:
        make = httpx.Client
        monkeypatch.setattr(
            google.httpx, "Client", lambda **kwargs: make(transport=httpx.MockTransport(fake.reply), **kwargs)
        )
        yield browser, fake, app.state.ctx


def test_off_by_default_and_missing_settings(web):
    assert web.get("/v1/meta").json()["google_signin"] is False
    assert web.get(START).status_code == web.get(CALLBACK).status_code == 404
    with pytest.raises(BadSetup, match="together"):
        load_settings(env={"VOUCH_GOOGLE_CLIENT_ID": "client.example"})


def test_new_account_revocable_session_and_no_credentials_in_storage_or_logs(provider, capsys):
    web, fake, ctx = provider
    assert web.get("/v1/meta").json()["google_signin"] is True
    assert fake.settings.google_client_secret not in repr(fake.settings)
    assert web.get(START, headers={"Host": "other.example"}).status_code == 403
    assert web.get(START, headers={"Origin": "https://other.example"}).status_code == 403
    query = fake.start(web)
    verifier = web.cookies["__Host-vouch_google"]
    assert verifier not in str(fake.params)
    with ctx.db.tx() as c:
        stored = str(tuple(c.execute("SELECT * FROM google_flows").fetchone()))
        assert all(v not in stored for v in (query["state"], verifier, fake.params["nonce"]))
    response = web.get(CALLBACK, params=query, follow_redirects=False)
    assert response.status_code == 303 and response.headers["location"] == "/"
    assert "__Host-vouch_google" not in web.cookies
    assert "HttpOnly" in response.headers["set-cookie"] and "Secure" in response.headers["set-cookie"]
    me = web.get("/v1/auth/me").json()
    assert me["verified"] and me["email"] == "case@example.com" and me["role"] == "user"
    old = web.cookies["vouch_session"]
    assert fake.finish(web).status_code == 303
    assert web.get("/v1/auth/me").json()["id"] == me["id"] and web.cookies["vouch_session"] != old
    assert web.post("/v1/auth/signout").status_code == 204
    with ctx.db.tx() as c:
        assert c.execute("SELECT count(*) FROM sessions").fetchone()[0] == 0
        assert c.execute("SELECT count(*) FROM google_accounts").fetchone()[0] == 1
        stored = "\n".join(c.iterdump())
    output = capsys.readouterr().out
    for raw in (
        old,
        fake.code,
        verifier,
        query["state"],
        fake.params["nonce"],
        fake.settings.google_client_secret,
        "test-account",
    ):
        assert raw not in stored and raw not in output
    assert "@example.com" not in output.lower()


@pytest.mark.parametrize(
    "local,remote,status", [(True, True, 303), (True, False, 403), (False, True, 409), (False, False, 403)]
)
def test_both_addresses_must_be_verified(provider, local, remote, status):
    web, fake, ctx = provider
    user = web.post("/v1/auth/signup", json={"email": "case@example.com", "password": secrets.token_urlsafe()}).json()
    web.post("/v1/auth/signout")
    if local:
        with ctx.db.tx() as c:
            c.execute("UPDATE users SET verified=1 WHERE id=?", (user["id"],))
    fake.changes["email_verified"] = remote
    result = fake.finish(web)
    assert result.status_code == status
    if status == 303:
        assert web.get("/v1/auth/me").json()["id"] == user["id"]
    else:
        assert "verified" in result.json()["title"]
        assert web.get("/v1/auth/me").status_code == 401
        with ctx.db.tx() as c:
            assert c.execute("SELECT count(*) FROM google_accounts").fetchone()[0] == 0


@pytest.mark.parametrize(
    "changes,status",
    [
        ({"hd": None}, 403),  # a Google account made with someone's work address proves nothing today
        ({"hd": " "}, 403),
        ({"hd": None, "email": "case@gmail.com.example.com"}, 403),
        ({"hd": None, "email": "Case@Gmail.com"}, 303),
    ],
)
def test_only_addresses_google_runs_are_trusted(provider, changes, status):
    web, fake, ctx = provider
    fake.changes = changes
    assert fake.finish(web).status_code == status
    with ctx.db.tx() as c:
        assert c.execute("SELECT count(*) FROM google_accounts").fetchone()[0] == (status == 303)


def test_subject_cannot_move_or_be_replaced(provider):
    web, fake, _ = provider
    assert fake.finish(web).status_code == 303
    web.post("/v1/auth/signout")
    for changes in ({"sub": "another-subject"}, {"email": "other@example.com"}):
        fake.changes = changes
        assert fake.finish(web).json()["code"] == "GOOGLE_MISMATCH"
        assert web.get("/v1/auth/me").status_code == 401


def test_state_is_browser_bound_single_use_and_expiring(provider, clock):
    web, fake, _ = provider
    query = fake.start(web)
    verifier = web.cookies["__Host-vouch_google"]
    with closing(TestClient(web.app, base_url=ORIGIN)) as other:
        assert other.get(CALLBACK, params=query).status_code == 400
    assert web.get(CALLBACK, params=dict(query, state="wrong")).status_code == 400
    assert not fake.requests
    assert web.get(CALLBACK, params=query, follow_redirects=False).status_code == 303
    web.cookies.set("__Host-vouch_google", verifier, domain="vouch.example")
    assert web.get(CALLBACK, params=query).status_code == 400
    query = fake.start(web)
    clock.now += 301
    assert web.get(CALLBACK, params=query).status_code == 400
    assert len(fake.requests) == 2


@pytest.mark.parametrize(
    "bad", ["issuer", "audience", "signature", "kid", "nonce", "expiry", "azp", "subject", "email", "verified"]
)
def test_invalid_identity_refused(provider, bad):
    web, fake, _ = provider
    if bad == "signature":
        fake.signer = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    elif bad == "kid":
        fake.kid = "unknown"
    else:
        fake.changes = {
            "issuer": {"iss": "https://other.example"},
            "audience": {"aud": "other"},
            "nonce": {"nonce": "old"},
            "expiry": {"exp": 1},
            "azp": {"azp": "other"},
            "subject": {"sub": ""},
            "email": {"email": "demo@example.com"},
            "verified": {"email_verified": "true"},
        }[bad]
    assert fake.finish(web).status_code in (401, 403)
    assert web.get("/v1/auth/me").status_code == 401


def test_outage_and_cancellation_do_not_reuse_state_or_disclose_details(provider, capsys):
    web, fake, _ = provider
    query = fake.start(web)
    assert web.get(CALLBACK, params=dict(query, error="access_denied")).status_code == 400
    assert web.get(CALLBACK, params=query).status_code == 400 and not fake.requests
    fake.down = True
    result = fake.finish(web)
    assert result.status_code == 503 and "request_id" in result.json()
    assert "private@example.com" not in result.text + capsys.readouterr().out
    assert len(fake.requests) == 1
