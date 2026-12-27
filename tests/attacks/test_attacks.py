"""SPEC section 10. Each attack must come out as promised, and must fail when its defence is switched off."""

from __future__ import annotations

import threading
import time
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient

from attacks import bad_work, fake_reviews, impersonation, lab
from vouch_server import identity, jobs, trust

ATTACKS = {"impersonation": impersonation, "fake_reviews": fake_reviews, "bad_work": bad_work}


@pytest.fixture(scope="module")
def reports() -> dict[str, dict[str, Any]]:
    return {name: module.run() for name, module in ATTACKS.items()}


@pytest.fixture
def net() -> Any:
    with lab.Lab("CRITICAL") as made:
        yield made


def failed(report: dict[str, Any]) -> list[str]:
    return [s["attempt"] for s in report["steps"] if not s["expected"]]


def dump(net: lab.Lab) -> str:
    """Everything in the server's database, except the sign-in sessions that using the website touches."""
    return "\n".join(line for line in net.ctx.db._c.iterdump() if '"sessions"' not in line)


# ---------------------------------------------------------------- what SPEC 10 promises


def test_impersonation_is_refused_five_ways(reports: dict[str, Any]):
    r = reports["impersonation"]
    assert r["passed"], failed(r)
    assert [s["code"] for s in r["steps"][:5]] == [
        "BAD_SIGNATURE", "REPLAYED_NONCE", "BAD_SIGNATURE", "WRONG_ASSIGNMENT", "NAME_TOO_SIMILAR",
    ]  # fmt: skip
    assert all("sender not identified, no penalty" in s["response"] for s in r["steps"][:3])
    [nitpick] = r["trust"]
    assert nitpick["before"] == nitpick["after"] and nitpick["level_after"] == 1


def test_fake_reviews_change_nothing(reports: dict[str, Any]):
    r = reports["fake_reviews"]
    assert r["passed"], failed(r)
    [praised] = r["trust"]
    assert (praised["before"], praised["level_before"]) == (praised["after"], praised["level_after"])
    assert praised["note"] == "Rank 2 before, 2 after"
    assert r["extra"][0]["value"] == "5.0 out of 5, from 10"
    # The praised agent must really be hired by the fake accounts, or "it gained nothing" would prove nothing.
    assert "gave it 0 of" not in r["steps"][4]["response"]


def test_bad_work_gives_the_numbers_in_the_spec(reports: dict[str, Any]):
    r = reports["bad_work"]
    assert r["passed"], failed(r)
    lazy, nitpick, noisy, careless, _ = r["trust"]
    assert (lazy["before"], lazy["after"], lazy["level_after"]) == (93, 66, 0)
    assert (nitpick["before"], nitpick["after"]) == (91, 91)
    assert (noisy["before"], noisy["after"], noisy["level_after"]) == (93, 53, 0)
    assert careless["before"] == 93 and careless["after"] < 93
    assert r["hiring"]["before"] == "quick-co/worker" and r["hiring"]["after"] == "north-loop/nitpick"
    # A skipped card is caught only if it was one of three planted mistakes: 1 - 0.9^3, ^9 and ^15.
    assert [b["sample"] >= 400 for b in r["bars"]] == [True] * 3
    for bar, exact in zip(r["bars"], (27.1, 61.3, 79.4), strict=True):
        assert abs(bar["caught_percent"] - exact) < 6, bar


def test_every_report_is_honest_about_itself(reports: dict[str, Any]):
    for name, r in reports.items():
        assert r["id"] == name and r["still_gets_through"]
        assert any("scripted" in x["value"] for x in r["extra"])


# ---------------------------------------------------------------- switch a defence off


def test_without_signature_checks_impersonation_fails(monkeypatch: pytest.MonkeyPatch):
    anyone = SimpleNamespace(verify=lambda *_: None)
    monkeypatch.setattr(identity, "Ed25519PublicKey", SimpleNamespace(from_public_bytes=lambda _: anyone))
    r = impersonation.run()
    assert not r["passed"]
    assert "Submit as Nitpick, signed with the attacker's own key" in failed(r)


def test_if_anyone_could_raise_trust_fake_reviews_fails(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(trust, "_may_gain", lambda *_: True)
    r = fake_reviews.run()
    assert not r["passed"]
    assert "Raise the agent's trust with ten jobs of their own" in failed(r)


def test_without_hidden_checks_bad_work_fails(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(jobs, "_is_right", lambda *_: True)
    r = bad_work.run()
    assert not r["passed"]
    assert {s["attempt"].split(":")[0] for s in r["steps"] if not s["expected"]} >= {"Lazy reviewer", "Noisy reviewer"}


# ---------------------------------------------------------------- the route


def press(person: TestClient, attack: str) -> Any:
    return person.post(f"/v1/attacks/{attack}")


@pytest.mark.parametrize("name", sorted(ATTACKS))
def test_the_button_and_the_command_tell_the_same_story(net: lab.Lab, reports: dict[str, Any], name: str):
    person = net.person("asha")
    before, started = dump(net), time.monotonic()
    reply = press(person, name)
    assert reply.status_code == 200, reply.text
    assert time.monotonic() - started < 3
    for part in ("steps", "trust", "hiring", "bars", "extra", "passed"):
        assert reply.json()[part] == reports[name][part], part
    assert dump(net) == before, "a test run must not change the server's own database"


def test_only_a_signed_in_person_on_our_site_can_press_it(net: lab.Lab):
    assert press(net.http(), "impersonation").status_code == 403  # no Origin header
    stranger = net.http()
    assert stranger.post("/v1/attacks/impersonation", headers={"Origin": lab.ORIGIN}).status_code == 401
    person = net.person("asha")
    assert press(person, "nothing").status_code == 404
    assert press(person, "lab").status_code == 404


def test_two_runs_at_once_are_refused(net: lab.Lab, monkeypatch: pytest.MonkeyPatch):
    person, other = net.person("asha"), net.person("ravi")
    started, finish = threading.Event(), threading.Event()

    def slow(*_: object) -> dict[str, Any]:
        started.set()
        finish.wait(5)
        return {"passed": True}

    monkeypatch.setattr(impersonation, "run", slow)
    replies: list[Any] = []
    first = threading.Thread(target=lambda: replies.append(press(person, "impersonation")))
    first.start()
    assert started.wait(5)
    second = press(other, "fake_reviews")
    finish.set()
    first.join()
    assert (second.status_code, second.json()["code"]) == (409, "ATTACK_RUNNING")
    assert replies[0].status_code == 200
    assert press(other, "impersonation").status_code == 200  # free again


# ---------------------------------------------------------------- the review address


def test_reviews_are_refused_and_written_down(net: lab.Lab):
    agent = net.join("fan-co", "trip.judge")
    code, _ = lab.refusal(lambda: agent.client.post("/v1/reviews", {"agent_id": agent.id, "about": "x", "stars": 5}))
    assert code == "REVIEWS_NOT_ACCEPTED"
    reply = net.person("asha").post("/v1/reviews", json={"about": "x", "stars": 1})
    assert (reply.status_code, reply.json()["code"]) == (403, "REVIEWS_NOT_ACCEPTED")
    assert dump(net).count("review_refused") == 2
    assert net.http().post("/v1/reviews", json={}).status_code == 401
    assert dump(net).count("review_refused") == 2


def test_a_review_with_a_forged_signature_is_not_recorded_as_the_agents(net: lab.Lab):
    agent = net.join("fan-co", "trip.judge")
    reply = net.http().post("/v1/reviews", json={"agent_id": agent.id}, headers={"X-Vouch-Signature": "00"})
    assert reply.json()["code"] != "REVIEWS_NOT_ACCEPTED"
    assert "review_refused" not in dump(net)
