"""A reminder reaches only the person who set it, in Vouch and by email once their address is confirmed."""

from test_mail import resend, signup, verified  # noqa: F401 - resend is a fixture

from vouch_server.core.db import insert
from vouch_server.mail import delivery
from vouch_server.platform import notifications, reminders

URL = "/v1/reminders"


def tick(ctx):
    with ctx.db.tx() as c:
        reminders.send_due(c, ctx)
    delivery.deliver(ctx)


def notes(ctx, uid):
    with ctx.db.tx() as c:
        return [n for n in notifications.inbox(c, uid)["notifications"] if n["type"] != "sign_in"]


def test_reminder_arrives_once_in_vouch_and_by_email(client, ctx, resend, advance):  # noqa: F811
    uid, _ = verified(client, ctx, resend)
    due = ctx.now() + 600
    made = client.post(URL, json={"text": "Call <the> bank", "due_at": due}).raise_for_status().json()
    assert client.get(URL).json() == {"by_email": True, "reminders": [made]} and made["sent_at"] is None
    resend.messages.clear()
    tick(ctx)
    assert not resend.messages and not notes(ctx, uid)
    advance(601)
    tick(ctx)
    tick(ctx)
    (message,) = resend.messages
    assert message["subject"] == "Reminder: Call <the> bank" and message["to"] == [resend.email]
    assert "Call &lt;the&gt; bank" in message["html"] and message["text"].endswith("/reminders/")
    (note,) = notes(ctx, uid)
    assert note["message"] == "Reminder: Call <the> bank" and note["link"] == "/reminders/"
    assert client.get(URL).json()["reminders"][0]["sent_at"] == ctx.now()


def test_unconfirmed_people_are_reminded_in_vouch_only(client, ctx, resend, advance):  # noqa: F811
    uid, _ = signup(client, resend)
    client.post(URL, json={"text": "Pay rent", "due_at": ctx.now() + 5}).raise_for_status()
    assert client.get(URL).json()["by_email"] is False
    advance(6)
    tick(ctx)
    assert [n["message"] for n in notes(ctx, uid)] == ["Reminder: Pay rent"]
    assert not any("rent" in m["subject"] for m in resend.messages)


def test_reminder_rules(client, ctx, resend):  # noqa: F811
    assert client.get(URL).status_code == client.post(URL, json={"text": "x", "due_at": 1}).status_code == 401
    signup(client, resend)
    soon = ctx.now() + 60
    for body in (
        {"text": "", "due_at": soon},
        {"text": "two\nlines", "due_at": soon},
        {"text": "x" * 201, "due_at": soon},
        {"text": "x", "due_at": ctx.now()},
        {"text": "x", "due_at": ctx.now() + 400 * 86400},
    ):
        assert client.post(URL, json=body).status_code == 422
    assert client.post(URL, json={"text": "x", "due_at": soon, "job_id": "job_other"}).status_code == 404
    mine = client.post(URL, json={"text": "x", "due_at": soon}).json()["id"]
    client.post("/v1/auth/guest").raise_for_status()
    assert client.delete(f"{URL}/{mine}").status_code == 404  # somebody else's
    for _ in range(reminders.MAX_WAITING):
        last = client.post(URL, json={"text": "x", "due_at": soon}).raise_for_status().json()["id"]
    assert client.post(URL, json={"text": "x", "due_at": soon}).status_code == 429
    assert client.delete(f"{URL}/{last}").status_code == 204
    assert client.delete(f"{URL}/{last}", headers={"Origin": "https://other.invalid"}).status_code == 403


def test_a_job_that_waits_an_hour_reminds_once(client, ctx, resend, advance):  # noqa: F811
    uid, _ = signup(client, resend)
    now = ctx.now()
    with ctx.db.tx() as c:
        for name, state, test in (("a", "AWAITING_HUMAN", 0), ("b", "WORKING", 0), ("c", "AWAITING_HUMAN", 1)):
            insert(
                c, "jobs", id="job_" + name, type="task", requester_id=uid, input="{}", state=state,
                is_test=test, revision=1, created_at=now, updated_at=now,
            )  # fmt: skip
    advance(3599)
    tick(ctx)
    assert not notes(ctx, uid)
    advance(2)
    tick(ctx)
    tick(ctx)
    assert [(n["type"], n["link"], n["needs_you"]) for n in notes(ctx, uid)] == [
        ("job_waiting", "/job/?id=job_a", True)
    ]


def test_removing_reminders_stops_the_email_but_never_resets_the_daily_limit(client, ctx, resend, advance):  # noqa: F811
    verified(client, ctx, resend)
    resend.messages.clear()

    def remind(send_first):
        made = client.post(URL, json={"text": "x", "due_at": ctx.now() + 1}).raise_for_status().json()
        advance(2)
        with ctx.db.tx() as c:
            reminders.send_due(c, ctx)
        if send_first:
            delivery.deliver(ctx)
        client.delete(f"{URL}/{made['id']}").raise_for_status()
        delivery.deliver(ctx)

    remind(send_first=False)
    assert not resend.messages
    for _ in range(ctx.settings.mail_daily_limit + 3):
        remind(send_first=True)
    assert len(resend.messages) == ctx.settings.mail_daily_limit - 1  # the confirmation was the first of the day
