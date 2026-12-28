"""The hosted runner and the demo agents against the real signed API, in process, with no network."""

import json
import os
import signal
import subprocess
import sys
import threading
from dataclasses import replace
from pathlib import Path
from typing import Any

import httpx
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient

from agents import fairview, nitpick
from vouch_host import runner
from vouch_llm.budget import Budget
from vouch_llm.replay import ReplayStore
from vouch_network import Job
from vouch_network.job import Apps
from vouch_server.agents import identity
from vouch_server.api.app import create_app
from vouch_server.core.context import Context
from vouch_server.core.db import Database, insert, one, rows
from vouch_server.core.settings import Settings
from vouch_server.trust.score import of

PERMISSIONS = ["job.accept", "input.synthetic", "input.public", "job.create"]
DRAFT = {"summary": "Easy days.", "hotel": "H1", "days": []}
MODEL = "anthropic/claude-haiku-5.5"


class OpenRouterStub:
    """Plays the model provider: counts calls and answers with a fixed draft."""

    def __init__(self) -> None:
        self.calls = 0
        self.status = 200
        self.client = httpx.Client(transport=httpx.MockTransport(self.answer))

    def answer(self, request: httpx.Request) -> httpx.Response:
        self.calls += 1
        return httpx.Response(
            self.status,
            json={
                "choices": [{"message": {"content": json.dumps(DRAFT)}}],
                "usage": {"prompt_tokens": 100, "completion_tokens": 20, "cost": 0.0001},
            },
        )


class World:
    def __init__(self, tmp: Path, mode: str) -> None:
        self.settings = Settings(
            db_path=str(tmp / "vouch.db"), mode=mode, hosted_dir=str(tmp / "hosted"), web_dir=str(tmp / "none")
        )
        app = create_app(self.settings)
        self.ctx: Context = app.state.ctx
        self.http = TestClient(app)
        self.model = OpenRouterStub()
        self.services = runner.Services(self.settings, ReplayStore(tmp / "recordings"))
        if mode == "live":
            self.services.api_key = "planted-fake-key"
            self.services.db = Database(self.settings.db_path)
            self.services.budget = Budget(tmp / "budget.json", 0.10, 12)
            self.services.http = self.model.client

    def owner(self, name: str) -> str:
        token, token_hash = identity.new_owner_token()
        with self.ctx.db.tx() as c:
            insert(c, "users", id=f"u_{name}", email=f"{name}@example.com", verified=1, created_at=0)
            insert(
                c, "owners", id=f"own_{name}", name=name, name_skeleton=identity.skeleton(name), user_id=f"u_{name}",
                token_hash=token_hash, verified=1, created_at=0,
            )  # fmt: skip
        return token

    def deploy(self, skill: str = "trip.plan") -> dict[str, Any]:
        body = {"name": "wander/planner", "model": MODEL, "instructions": "Plan calmly.", "skills": [skill]}
        reply = self.http.post(
            "/v1/hosted-agents",
            json={**body, "permissions": PERMISSIONS},
            headers={"Authorization": f"Bearer {self.owner('wander')}"},
        )
        path = Path(self.settings.hosted_dir) / f"{reply.json()['id']}.json"
        profile: dict[str, Any] = json.loads(path.read_text())
        return profile

    def all(self, table: str) -> list[dict[str, Any]]:
        with self.ctx.db.tx() as c:
            return rows(c, f"SELECT * FROM {table}")  # noqa: S608

    def scored(self, agent_id: str, skill: str) -> int:
        with self.ctx.db.tx() as c:
            assert one(c, "SELECT 1 AS x FROM assignments WHERE agent_id = ? AND submission IS NOT NULL", agent_id)
            return int(of(c, agent_id, skill)["trust"])


def one_turn(wait_log: list[float]) -> threading.Event:
    """A stop flag that ends the loop after its first pause and remembers how long that pause was."""
    stop = threading.Event()

    def wait(timeout: float | None = None) -> bool:
        wait_log.append(timeout or 0.0)
        stop.set()
        return True

    stop.wait = wait  # type: ignore[method-assign]
    return stop


def test_live_plan_is_signed_accepted_and_metered(tmp_path: Path) -> None:
    world = World(tmp_path, "live")
    profile = world.deploy()
    assert runner.build_agent(profile, world.services, world.http).step() is True
    world.scored(profile["id"], "trip.plan")
    # An empty draft has faults, so it was repaired once: two calls, two rows, no text in them.
    assert world.model.calls == 2
    calls = world.all("model_calls")
    assert [(r["status"], r["tokens_in"], r["tokens_out"], r["cost"]) for r in calls] == [("ok", 100, 20, 0.0001)] * 2
    assert all(r["agent_id"] == profile["id"] and r["job_id"] and r["duration"] >= 0 for r in calls)
    assert "Easy days" not in json.dumps(calls)


def test_replay_answers_from_recordings_without_rows_or_calls(tmp_path: Path) -> None:
    (tmp_path / "a").mkdir()
    live = World(tmp_path / "a", "live")
    profile = live.deploy()
    assert runner.build_agent(profile, live.services, live.http).step()

    (tmp_path / "b").mkdir()
    again = World(tmp_path / "b", "replay")
    again.services.store = live.services.store
    profile = again.deploy()
    assert runner.build_agent(profile, again.services, again.http).step() is True
    assert again.all("model_calls") == []


def test_a_failed_call_is_logged_by_kind_and_not_repeated(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    world = World(tmp_path, "live")
    world.model.status = 400
    agent = runner.build_agent(world.deploy(), world.services, world.http)
    for _ in range(3):
        runner.work_loop(agent, one_turn([]))
    assert world.model.calls == 1
    assert [r["status"] for r in world.all("model_calls")] == ["refused"]
    assert "model call failed (refused)" in caplog.text
    assert "planted-fake-key" not in caplog.text


def test_missing_recording_sends_nothing(tmp_path: Path) -> None:
    world = World(tmp_path, "replay")
    agent = runner.build_agent(world.deploy(), world.services, world.http)
    runner.work_loop(agent, one_turn([]))
    assert [a["submission"] for a in world.all("assignments")] == [None]


def test_stopped_agent_makes_no_model_call_and_looks_again_later(tmp_path: Path) -> None:
    world = World(tmp_path, "live")
    agent = runner.build_agent(world.deploy(), world.services, world.http)
    with world.ctx.db.tx() as c:
        c.execute("UPDATE agents SET status = 'stopped'")
    waits: list[float] = []
    runner.work_loop(agent, one_turn(waits))
    assert (world.model.calls, waits) == (0, [5.0])


def test_connection_failure_does_not_end_the_loop(tmp_path: Path) -> None:
    def down(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down", request=request)

    world = World(tmp_path, "replay")
    offline = httpx.Client(transport=httpx.MockTransport(down), base_url="http://vouch.test")
    agent = runner.build_agent(world.deploy(), world.services, offline)
    waits: list[float] = []
    runner.work_loop(agent, one_turn(waits))
    assert waits


@pytest.mark.parametrize(("status", "expected"), [("waiting", None), ("denied", []), ("ok", ["08:00"])])
def test_planner_asks_for_busy_times_first(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, status: str, expected: list[str] | None
) -> None:
    world = World(tmp_path, "replay")
    agent = runner.build_agent(world.deploy(), world.services, world.http)
    seen: list[list[str]] = []
    monkeypatch.setattr(runner, "make_plan", lambda ask, work, i, m, busy: seen.append([b["start"] for b in busy]))
    asked: list[dict[str, Any]] = []

    def send(what: str, message: dict[str, Any]) -> Any:
        asked.append(message)
        slot = {"start": "2027-01-12T08:00:00+05:30", "end": "2027-01-12T08:30:00+05:30"}
        return {"status": status, "data": {"busy": [slot]}}

    dates = ["2027-01-12", "2027-01-13"]
    job = Job("job_1", "as_1", 1, "trip.plan", [], 0, {"brief": {"dates": dates}}, Apps(["calendar"], send))
    assert agent._work["trip.plan"](job) is None
    assert asked[0]["params"] == {"start": dates[0], "end": dates[1]}
    assert seen == ([] if expected is None else [expected])


def write(folder: Path, name: str, text: str) -> Path:
    path = folder / f"{name}.json"
    path.write_text(text)
    return path


def hosted_file(name: str, **changes: Any) -> str:
    profile = {
        "id": f"ag_{name}", "name": f"wander/{name}", "model": MODEL, "instructions": "x", "members": [],
        "skills": ["trip.plan"], "permissions": PERMISSIONS,
        "key": Ed25519PrivateKey.generate().private_bytes_raw().hex(),
    }  # fmt: skip
    return json.dumps({**profile, **changes})


def test_host_follows_added_changed_removed_and_broken_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setattr(runner, "work_loop", lambda agent, stop: stop.wait(5))
    settings = Settings(hosted_dir=str(tmp_path))
    host = runner.Host(runner.Services(settings, ReplayStore(tmp_path / "recordings")))
    good = write(tmp_path, "one", hosted_file("one"))
    broken = write(tmp_path, "bad", "{not json")
    write(tmp_path, "odd", hosted_file("odd", skills=["trip.unknown"]))
    write(tmp_path, "list", "[]")
    host.sync()
    first = host.running[good]
    assert first.thread and first.thread.is_alive()
    assert [p.name for p, r in host.running.items() if r.thread] == ["one.json"]

    caplog.clear()
    host.sync()
    assert host.running[good] is first
    assert "Skipping" not in caplog.text

    good.write_text(hosted_file("one", instructions="new"))
    broken.write_text(hosted_file("bad"))
    host.sync()
    second = host.running[good]
    assert first.stop.is_set() and second is not first and second.thread and second.thread.is_alive()
    assert host.running[broken].thread

    good.unlink()
    host.sync()
    assert second.stop.is_set() and good not in host.running

    host.close()
    assert not any(r.thread and r.thread.is_alive() for r in host.running.values())


def test_live_mode_without_a_key_stops_with_a_sentence(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.setattr(runner, "read_env_file", lambda path: {})
    with pytest.raises(SystemExit, match="OPENROUTER_API_KEY"):
        runner.build_services(replace(Settings(), mode="live"))


def test_sigterm_ends_the_program_within_two_seconds(tmp_path: Path) -> None:
    write(tmp_path, "one", hosted_file("one"))
    # Settings are built here, so the child never reads a .env file. Nothing listens on port 1.
    code = (
        "from vouch_host import runner; from vouch_server.core.settings import Settings; "
        f"runner.load_settings = lambda: Settings(hosted_dir={str(tmp_path)!r}); runner.main()"
    )
    env = {"PYTHONPATH": os.pathsep.join(sys.path), "VOUCH_SERVER": "http://127.0.0.1:1"}
    child = subprocess.Popen([sys.executable, "-c", code], env=env, stderr=subprocess.PIPE, text=True)  # noqa: S603
    try:
        assert child.stderr
        assert "Running wander/one" in child.stderr.readline()
        child.send_signal(signal.SIGTERM)
        assert child.wait(timeout=2) == 0
    finally:
        child.kill()
        child.wait()


@pytest.mark.parametrize(("module", "owner", "skill"), [(nitpick, "north-loop", "trip.break"),
                                                        (fairview, "kiran-works", "trip.judge")])  # fmt: skip
def test_demo_agents_join_and_answer_every_card(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, module: Any, owner: str, skill: str
) -> None:
    world = World(tmp_path, "replay")
    monkeypatch.setenv("VOUCH_MODE", "replay")
    seen: list[str] = []

    def answer(client: Any, store: Any, mode: str, role: str, model: str, instructions: str, needs: str,
               cards: list[dict[str, Any]]) -> dict[str, Any]:  # fmt: skip
        seen.append(needs)
        reply: dict[str, Any] = (
            {"claim": None, "evidence": {"quote": "", "expected": None, "items": []}, "explanation": ""}
            if role == "breaker"
            else {"verdict": "pass", "reason": "Fine."}
        )
        return {card["card_id"]: reply for card in cards}

    monkeypatch.setattr("agents.common.review_cards", answer)
    agent = module.build(
        owner_token=world.owner(owner), key_file=tmp_path / "agent.key", http=world.http, recordings=tmp_path
    )
    agent.register()
    assert agent.step() is True
    assert seen == ["My mother can't climb stairs."]
    world.scored(agent.id, skill)
