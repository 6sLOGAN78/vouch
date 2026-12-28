"""End-to-end account and delivery checks. Resend is a loopback HTTP server."""

import base64
import hmac
import json
import secrets
import threading
from collections.abc import Iterator
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlsplit

import pytest

from vouch_server.api import mail
from vouch_server.core.db import insert
from vouch_server.core.settings import BadSetup, load_settings
from vouch_server.jobs import service, states
from vouch_server.mail import delivery, outbox
from vouch_server.platform import notifications

PREFS = "/v1/mail/preferences"
CONFIRM = "/v1/auth/confirm"
RESET = "/v1/auth/reset"
HOOK = "/v1/mail/webhook"
ALL = dict.fromkeys(outbox.OPTIONAL, True)
NONE = dict.fromkeys(outbox.OPTIONAL, False)


class Resend:
    def __init__(self):
        self.messages = []
        self.keys = []
        self.status = 200
        self.received = threading.Event()
        self.api_key = "re_" + secrets.token_hex()
        self.signing_key = secrets.token_bytes()
        self.email = secrets.token_hex(8) + "@inbox.vouchqa"

    def link(self, index=-1):
        return urlsplit(self.messages[index]["text"].splitlines()[2])


@pytest.fixture
def resend(monkeypatch, ctx, app) -> Iterator[Resend]:
    server = Resend()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            assert self.path == "/emails"
            assert self.headers["Authorization"] == "Bearer " + server.api_key
            server.keys.append(self.headers["Idempotency-Key"])
            server.messages.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_response(server.status)
            self.end_headers()
            self.wfile.write(b'{"id":"local"}' if server.status == 200 else b'{"message":"private_error"}')
            server.received.set()

    with HTTPServer(("127.0.0.1", 0), Handler) as http:
        monkeypatch.setattr(delivery, "_RESEND", f"http://127.0.0.1:{http.server_port}/emails")
        ctx.settings = replace(
            ctx.settings,
            resend_api_key=server.api_key,
            resend_webhook_secret="whsec_" + base64.b64encode(server.signing_key).decode(),
            mail_from="Vouch <sender@vouch.invalid>",
        ).check()
        app.include_router(mail.router)
        thread = threading.Thread(target=http.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        try:
            yield server
        finally:
            http.shutdown()
            thread.join()


def signup(client, resend):
    credentials = {"email": resend.email, "password": secrets.token_urlsafe()}
    user = client.post("/v1/auth/signup", json=credentials).raise_for_status().json()
    return user["id"], credentials


def verified(client, ctx, resend):
    uid, credentials = signup(client, resend)
    delivery.deliver(ctx)
    assert client.post(CONFIRM, json={"token": resend.link().fragment}).json() == {"ok": True}
    return uid, credentials


def test_mail_settings_and_disabled(client, ctx, resend):
    for env in ({}, {"RESEND_API_KEY": resend.api_key}, {"VOUCH_MAIL_FROM": ctx.settings.mail_from}):
        assert not load_settings(env=env).mail_enabled
    for name in ("VOUCH_BACKUP_KEEP", "VOUCH_MAIL_DAILY_LIMIT", "VOUCH_LOG_SAMPLE_EVERY"):
        with pytest.raises(BadSetup, match=name):
            load_settings(env={name: "0"})
    with pytest.raises(BadSetup, match="HTTPS"):
        replace(ctx.settings, local_demo=False, allowed_origins=("http://remote.example",)).check()
    with pytest.raises(BadSetup, match="RESEND_WEBHOOK_SECRET"):
        replace(ctx.settings, resend_webhook_secret="bad").check()
    assert not any(
        s in repr(ctx.settings) for s in (resend.api_key, ctx.settings.resend_webhook_secret, ctx.settings.mail_from)
    )
    ctx.settings = replace(ctx.settings, mail_from="")
    signup(client, resend)
    assert client.post(CONFIRM + "/request", json={"email": resend.email}).status_code == 202
    delivery.deliver(ctx)
    with ctx.db.tx() as c:
        assert not c.execute("SELECT 1 FROM mail_outbox").fetchone()
    assert not resend.messages


def test_confirmation_reset_and_privacy(client, ctx, resend, capsys):
    _, credentials = signup(client, resend)
    assert not resend.messages
    assert client.put(PREFS, json=ALL).json() == ALL
    outbox.weekly_summary(ctx)
    for path in (RESET, CONFIRM):
        replies = [
            client.post(path + "/request", json={"email": email}) for email in (resend.email, "none@vouchqa.fake")
        ]
        assert [(r.status_code, r.json()) for r in replies] == [(202, {"ok": True})] * 2
    delivery.deliver(ctx)
    assert len(resend.messages) == 1  # no summary or reset before confirmation
    confirm = resend.link()
    assert confirm.path == CONFIRM and confirm.fragment and not confirm.query
    msg = resend.messages[0]
    assert msg["from"] == ctx.settings.mail_from and msg["to"] == [resend.email] and not msg["headers"]
    assert confirm.geturl() in msg["html"]
    token = {"token": confirm.fragment}
    assert client.get(CONFIRM).status_code == 200
    assert client.post(CONFIRM, json=token, headers={"Origin": "https://other.invalid"}).status_code == 403
    assert client.post(CONFIRM, json=token).json() == {"ok": True}
    assert client.post(CONFIRM, json=token).status_code == 400
    assert client.get("/v1/auth/me").json()["verified"]
    client.cookies.clear()
    client.post("/v1/auth/signin", json=credentials).raise_for_status()
    assert client.post(RESET + "/request", json={"email": resend.email.upper()}).json() == {"ok": True}
    delivery.deliver(ctx)
    assert resend.link().path == RESET and not resend.messages[-1]["headers"]
    reset = resend.link().fragment
    password = secrets.token_urlsafe()
    with ctx.db.tx() as c:
        assert c.execute("SELECT count(*) FROM sessions").fetchone()[0] == 2
        assert c.execute("SELECT token_hash FROM mail_outbox WHERE kind='reset'").fetchone()[0] == outbox.digest(reset)
        dump = "\n".join(line for line in c.iterdump() if not line.startswith('INSERT INTO "users"'))
    change = {"token": reset, "password": password}
    assert client.post(RESET, json=change).json() == {"ok": True}
    assert client.post(RESET, json=change).status_code == 400
    assert client.get("/v1/auth/me").status_code == 401
    with ctx.db.tx() as c:
        assert c.execute("SELECT count(*) FROM sessions").fetchone()[0] == 0
    assert client.post("/v1/auth/signin", json=credentials).status_code == 401
    assert client.post("/v1/auth/signin", json={**credentials, "password": password}).status_code == 200
    output = capsys.readouterr().out + dump
    assert not any(s in output for s in (resend.email, resend.api_key, reset, confirm.fragment, password))


def test_expiry_and_address_binding(client, ctx, resend, advance):
    uid, _ = signup(client, resend)
    delivery.deliver(ctx)
    advance(outbox.DAY)
    assert client.post(CONFIRM, json={"token": resend.link().fragment}).status_code == 400
    client.post(CONFIRM + "/request", json={"email": resend.email}).raise_for_status()
    delivery.deliver(ctx)
    assert client.post(CONFIRM, json={"token": resend.link().fragment}).status_code == 200
    client.post(RESET + "/request", json={"email": resend.email}).raise_for_status()
    delivery.deliver(ctx)
    advance(1800)
    data = {"password": secrets.token_urlsafe(), "token": resend.link().fragment}
    assert client.post(RESET, json=data).status_code == 400
    client.post(RESET + "/request", json={"email": resend.email}).raise_for_status()
    with ctx.db.tx() as c:
        c.execute("UPDATE users SET email=? WHERE id=?", ("changed@inbox.vouchqa", uid))
    delivery.deliver(ctx)
    assert len(resend.messages) == 3


def test_reserved_addresses_and_guests(ctx, resend):
    with ctx.db.tx() as c:
        for i, domain in enumerate(
            ("example.com", "demo.invalid", "guest.invalid", "example.org", "a.test", "inbox.vouchqa")
        ):
            uid = f"usr_{i}"
            insert(c, "users", id=uid, email=f"test@{domain}", created_at=ctx.now())
            if domain == "inbox.vouchqa":
                insert(c, "guest_sources", user_id=uid, source_hash="local")
            outbox.queue(c, ctx, uid, "confirm")
            outbox.set_preferences(c, ctx.settings, uid, ALL)
            c.execute("UPDATE users SET verified=1 WHERE id=?", (uid,))
    outbox.weekly_summary(ctx)
    delivery.deliver(ctx)
    assert not resend.messages


def test_job_transaction_and_one_click(client, ctx, resend):
    uid, _ = verified(client, ctx, resend)
    assert client.get(PREFS).json() == NONE
    assert client.put(PREFS, json={**ALL, "to": "x@example.com"}).status_code == 422
    assert client.put(PREFS, json=ALL).json() == ALL
    with ctx.db.tx() as c:
        insert(
            c,
            "jobs",
            id="job_a",
            requester_id=uid,
            type="task",
            state="AWAITING_HUMAN",
            input="{}",
            created_at=ctx.now(),
            updated_at=ctx.now(),
        )

    def notify(c):
        notifications.notify(
            c,
            ctx.now(),
            uid,
            "job_needs_you",
            "private words",
            "https://bad.invalid",
            "once",
            True,
            ctx=ctx,
            job_id="job_a",
        )

    with pytest.raises(RuntimeError), ctx.db.tx() as c:
        notify(c)
        raise RuntimeError
    with ctx.db.tx() as c:
        assert not c.execute("SELECT 1 FROM mail_outbox WHERE kind='job_needs_you'").fetchone()
        notify(c)
        notify(c)
        service.reject(c, ctx, states.get(c, "job_a"))
    outbox.weekly_summary(ctx)
    outbox.weekly_summary(ctx)
    delivery.deliver(ctx)
    assert len(resend.messages) == 4
    assert resend.link(1).query == resend.link(2).query == "id=job_a"
    assert "1 new job" in resend.messages[-1]["subject"]
    for msg in resend.messages[1:]:
        assert msg["to"] == [resend.email]
        assert "private words" not in str(msg) and "bad.invalid" not in str(msg)
        assert msg["headers"]["List-Unsubscribe-Post"] == "List-Unsubscribe=One-Click"
        header = msg["headers"]["List-Unsubscribe"].strip("<>")
        assert header.replace("?token=", "#") in msg["html"] and header.replace("?token=", "#") in msg["text"]
    assert client.get(header).status_code == 200
    assert client.get(PREFS).json() == ALL
    client.cookies.clear()
    for _ in range(2):
        assert client.post(header, data={"List-Unsubscribe": "One-Click"}).json() == {"ok": True}
    with ctx.db.tx() as c:
        assert outbox.preferences(c, uid) == {**ALL, "weekly_summary": False}


def test_retry_backoff_and_cap(client, ctx, resend, advance, capsys):
    ctx.settings = replace(ctx.settings, mail_daily_limit=1)
    signup(client, resend)
    resend.status = 503
    delays = []
    for _ in range(3):
        delivery.deliver(ctx)
        delivery.deliver(ctx)
        with ctx.db.tx() as c:
            due, status = c.execute("SELECT next_attempt,status FROM mail_outbox").fetchone()
        delays.append(due - ctx.now())
        advance(delays[-1])
    assert status == "failed" and 0 < delays[0] < delays[1]
    assert len(resend.keys) == 3 and len(set(resend.keys)) == 1
    assert resend.messages[0] == resend.messages[1] == resend.messages[2]
    resend.status = 400
    for wait in (60, outbox.DAY):
        advance(wait)
        client.post(CONFIRM + "/request", json={"email": resend.email}).raise_for_status()
        delivery.deliver(ctx)
    advance(300)
    delivery.deliver(ctx)
    assert len(resend.keys) == 4 and resend.keys[-1] != resend.keys[0]
    assert "private_error" not in capsys.readouterr().out


def test_signed_bounce_suppresses_pending_and_future_mail(client, ctx, resend, advance):
    verified(client, ctx, resend)
    client.put(PREFS, json=ALL).raise_for_status()
    outbox.weekly_summary(ctx)
    payload = json.dumps({"type": "email.bounced", "data": {"to": [resend.email.upper()]}}).encode()

    def headers(ts):
        signed = f"msg_id.{ts}.".encode() + payload
        sig = base64.b64encode(hmac.digest(resend.signing_key, signed, "sha256")).decode()
        return {"svix-id": "msg_id", "svix-timestamp": str(ts), "svix-signature": f"v1,bad v1,{sig}"}

    now = int(ctx.now())
    assert client.post(HOOK, content=payload, headers=headers(now - 301)).status_code == 400
    assert client.post(HOOK, content=payload + b" ", headers=headers(now)).status_code == 400
    with ctx.db.tx() as c:
        assert not c.execute("SELECT 1 FROM mail_bounces").fetchone()
    for _ in range(2):
        assert client.post(HOOK, content=payload, headers=headers(now)).json() == {"ok": True}
    delivery.deliver(ctx)
    advance(outbox.WEEK)
    outbox.weekly_summary(ctx)
    client.post(RESET + "/request", json={"email": resend.email}).raise_for_status()
    delivery.deliver(ctx)
    assert len(resend.messages) == 1
    with ctx.db.tx() as c:
        assert [tuple(r) for r in c.execute("SELECT * FROM mail_bounces")] == [
            (outbox.address_hash(ctx.settings, resend.email),)
        ]


def test_background_worker_recovers_missed_delivery(client, ctx, resend, advance):
    from vouch_server.platform.scheduler import Scheduler

    ctx.settings = replace(ctx.settings, db_path=":memory:")
    signup(client, resend)
    scheduler = Scheduler(ctx)
    advance(90)
    scheduler.start()
    try:
        assert resend.received.wait(5)
    finally:
        scheduler.close()
    with ctx.db.tx() as c:
        assert c.execute("SELECT status FROM mail_outbox").fetchone()[0] == "sent"
        assert c.execute("SELECT count(*) FROM scheduler_runs WHERE name='outbox'").fetchone()[0] == 1
    assert len(resend.messages) == 1
