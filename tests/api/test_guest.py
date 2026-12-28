"""The judges' way in: a private account without an email or password."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from tests.api.test_network import new_agent
from vouch_server.context import Context
from vouch_server.db import one

ORIGIN = "http://127.0.0.1:8000"


def browser(web: TestClient, address: str, origin: str = ORIGIN) -> TestClient:
    return TestClient(web.app, base_url=ORIGIN, headers={"Origin": origin}, client=(address, 1))


def enter(web: TestClient, address: str = "127.0.0.2") -> TestClient:
    person = browser(web, address)
    assert person.post("/v1/auth/guest").status_code == 201
    return person


def test_a_guest_is_private_named_and_never_trusted_or_admin(web: TestClient, ctx: Context) -> None:
    one_guest, other = enter(web), enter(web)
    me = one_guest.get("/v1/auth/me").json()
    assert me["guest"] and me["role"] == "user" and not me["verified"]
    assert me["id"] != other.get("/v1/auth/me").json()["id"]
    assert one_guest.get("/v1/me").json()["name"].startswith("Guest ")
    # A name is there already, so a guest can post at once.
    assert one_guest.post("/v1/posts/mine", json={"text": "Hello from a visitor"}).status_code == 201
    assert one_guest.get("/v1/monitoring").status_code == 200
    with ctx.db.tx() as c:
        assert one(c, "SELECT password_hash FROM users WHERE id=?", me["id"]) == {"password_hash": ""}


def test_guest_accounts_need_our_page_and_are_limited(web: TestClient) -> None:
    stranger = browser(web, "127.0.0.7", "https://elsewhere.example")
    assert stranger.post("/v1/auth/guest").json()["code"] == "BAD_ORIGIN"
    for _ in range(30):
        enter(web, "127.0.0.8")
    assert browser(web, "127.0.0.8").post("/v1/auth/guest").status_code == 429
    # Nobody can take a guest's address with a password.
    for email in ("guest-123456@guest.invalid", "someone@demo.invalid"):
        new = {"email": email, "password": "made-up-words"}
        assert browser(web, "127.0.0.9").post("/v1/auth/signup", json=new).status_code == 409


def test_stop_everything_stops_only_that_persons_work(
    web: TestClient, sign_in: Callable[..., TestClient], tmp_path: Path, clock: Any
) -> None:
    makers = new_agent(web, sign_in, tmp_path, clock, "plan-co", "trip.plan")
    for _ in range(4):
        makers.step()
    mine, theirs = enter(web), enter(web)
    example = mine.get("/v1/meta").json()["example_brief"]
    job, other = (x.post("/v1/jobs", json={"brief": example}).json() for x in (mine, theirs))
    assert mine.post("/v1/stop-all").json() == {"stopped": 1}
    assert mine.get(f"/v1/jobs/{job['id']}").json()["state"] == "STOPPED"
    assert theirs.get(f"/v1/jobs/{other['id']}").json()["state"] != "STOPPED"
    meta = mine.get("/v1/meta").json()
    assert meta["stopped_by_you"] and not meta["stopped"]
    assert not theirs.get("/v1/meta").json()["stopped_by_you"]
    assert mine.post("/v1/jobs", json={"brief": example}).json()["code"] == "YOU_STOPPED"
    assert theirs.post("/v1/jobs", json={"brief": example}).status_code == 201
    mine.post("/v1/resume-all").raise_for_status()
    assert mine.post("/v1/jobs", json={"brief": example}).status_code == 201
