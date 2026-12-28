"""`vouch demo`: the network it fills, the files it keeps and the programs it starts. No network, no models."""

from __future__ import annotations

import json
import os
import shutil
import signal
import socket
import sqlite3
import stat
import subprocess
import sys
from collections.abc import Iterator
from contextlib import suppress
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from agents import fairview, nitpick
from tests.demo import fake_replies
from vouch_host.runner import build_agent, build_services
from vouch_llm.replay import ReplayStore
from vouch_server import cli, demo
from vouch_server.api.app import create_app
from vouch_server.core.context import Context
from vouch_server.core.db import Database, one, rows
from vouch_server.core.settings import ROOT, BadSetup, Settings, demo_origins
from vouch_server.jobs.types import trip

ORIGIN = "http://127.0.0.1:8000"


@pytest.fixture(autouse=True)
def keep_signal_handlers() -> Iterator[None]:
    """The command installs its own Ctrl-C handling; give pytest its handlers back afterwards."""
    before = {n: signal.getsignal(n) for n in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)}
    yield
    for number, handler in before.items():
        signal.signal(number, handler)


@pytest.mark.parametrize("recorded", [False, True], ids=["made-up replies", "the recordings we ship"])
def test_the_first_run_earns_every_trust_number(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, recorded: bool):
    """The second run fails when a change makes a recording stop matching, which is what a judge would meet."""
    if recorded:
        shutil.copytree(ROOT / "recordings", tmp_path / "recordings")
    else:
        monkeypatch.setattr(ReplayStore, "get", fake_replies.answer)
    settings = Settings(
        db_path=str(tmp_path / "demo.db"),
        hosted_dir=str(tmp_path / "hosted"),
        recordings_dir=str(tmp_path / "recordings"),
        local_demo=True,
        secret_key=cli.secret_key(tmp_path),
    )
    app = create_app(settings)
    ctx: Context = app.state.ctx
    tokens = demo.owner_tokens(ctx)

    def http() -> TestClient:
        return TestClient(app, base_url=ORIGIN)

    # The same agent code the demo's child processes run, taking turns in this process.
    own = [
        module.build(owner_token=tokens[owner], key_file=tmp_path / f"{owner}.key", http=http())
        for owner, module in (("north-loop", nitpick), ("kiran-works", fairview))
    ]
    services, hosted = build_services(settings), {}

    def pause() -> None:
        for path in Path(settings.hosted_dir).glob("*.json"):
            if path not in hosted:
                hosted[path] = build_agent(json.loads(path.read_text()), services, http())
        for agent in own:
            if not agent.id:
                agent.register()
        for agent in [*own, *hosted.values()]:
            agent.step()

    # Someone opens the page and starts an example before any agent has joined. It fails for them, not for the set-up.
    early = TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN}, client=("127.0.0.1", 2))
    early.post("/v1/auth/guest").raise_for_status()
    started = early.post("/v1/work", json={"brief": demo.EXAMPLES[0].model_dump(mode="json")})
    early_id = started.raise_for_status().json()["id"]
    assert early.get(f"/v1/jobs/{early_id}").json()["state"] == "FAILED"

    said: list[str] = []
    demo.fill(ctx, pause, 5, said.append)

    # In the recordings the checkers still found something missing in two of the thirteen, so those two were refused.
    approved = 11 if recorded else 13
    everyone = {**demo.FIRST, **demo.RIVALS}
    trust = {name: demo.trust_of(ctx, name, skill) for name, skill in everyone.items()}
    assert all(level == 1 for _, level in trust.values())
    assert 91 <= trust[demo.NITPICK][0] <= 93
    # General work is done, checked and closed too, and its agents earned their trust the same way.
    general = {name: demo.trust_of(ctx, name, skill) for name, skill in demo.WORKERS.items()}
    assert all(level == 1 for _, level in general.values()) and max(t for t, _ in general.values()) > 74
    with ctx.db.tx() as c:
        assert one(c, "SELECT COUNT(*) AS n FROM jobs WHERE type = 'task' AND state = 'ACCEPTED'") == {"n": approved}
    for rival, first in zip(demo.RIVALS, demo.FIRST, strict=True):
        assert trust[rival][0] < trust[first][0], said

    with ctx.db.tx() as c:
        # Every number is the end of an unbroken chain of scored work that starts at a new agent's 25.
        for name, (now, _) in trust.items():
            skill = everyone[name]
            agent = one(c, "SELECT id FROM agents WHERE name = ?", name)
            assert agent
            events = [json.loads(e["data"]) for e in rows(c, "SELECT data FROM events WHERE type = 'trust_changed'")]
            chain = [(e["before"], e["after"]) for e in events if (e["agent_id"], e["skill"]) == (agent["id"], skill)]
            assert [before for before, _ in chain] == [25, *(after for _, after in chain[:-1])]
            assert chain[-1][1] == now
        owners = rows(c, "SELECT o.name, o.user_id, u.verified FROM owners o JOIN users u ON u.id = o.user_id")
        assert len({o["user_id"] for o in owners}) == len(owners) == 14 and all(o["verified"] for o in owners)
        assert {o["name"]: o["user_id"] for o in owners}["vouch"] == "u_vouch"
        jobs_before = one(c, "SELECT COUNT(*) AS n FROM jobs")

    visitor = TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN}, client=("127.0.0.1", 1))
    visitor.post("/v1/auth/demo").raise_for_status()
    assert visitor.get("/v1/jobs").json() == {"jobs": []}

    if recorded:  # "Try to fool us" has to work without a key too: every prepared change is found
        trip_id = visitor.post("/v1/jobs", json={"brief": trip.EXAMPLE.model_dump(mode="json")}).json()["id"]

        def finished(job_id: str) -> dict[str, Any]:
            for _ in range(12):
                pause()
            return dict(visitor.get(f"/v1/jobs/{job_id}").json())

        assert finished(trip_id)["state"] == "AWAITING_HUMAN"
        visitor.post(f"/v1/jobs/{trip_id}/accept").raise_for_status()
        for edit in ("steps", "price", "closed"):
            changed = visitor.post(f"/v1/jobs/{trip_id}/sabotage", json={"edit": edit}).raise_for_status().json()
            assert finished(changed["id"])["challenge"]["result"] == "caught", edit

    with ctx.db.tx() as c:
        jobs_before = one(c, "SELECT COUNT(*) AS n FROM jobs")

    # A second start finds the same network and has nothing to add.
    again = Context(settings, Database(settings.db_path))
    assert demo.is_ready(again)
    demo.fill(again, pause, 5, said.append)
    with again.db.tx() as c:
        assert one(c, "SELECT COUNT(*) AS n FROM jobs") == jobs_before
        assert one(c, "SELECT COUNT(*) AS n FROM agents") == {"n": 19}


def test_missing_recordings_end_the_wait_with_one_sentence(tmp_path: Path):
    now = [1_798_700_000.0]
    settings = Settings(db_path=":memory:", hosted_dir=str(tmp_path))
    ctx = Context(settings, Database(":memory:"), lambda: now[0])
    with ctx.db.tx() as c:
        c.execute("INSERT INTO users (id, email, verified, created_at) VALUES ('u_vouch', 'a@example.com', 1, 0)")

    def nothing_happens() -> None:
        now[0] += 1

    with pytest.raises(demo.DemoFailed, match=r"recorded AI replies are missing .*--record"):
        demo.fill(ctx, nothing_happens, 20, lambda _: None)


def test_start_up_reuses_the_network_and_keeps_tokens_to_their_owners(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    started: list[tuple[str, dict[str, str]]] = []
    filled: list[bool] = []

    def start(self: cli.Children, name: str, command: list[str], env: dict[str, str]) -> None:
        started.append((name, env))

    def fill(ctx: Context, *_: object) -> None:
        filled.append(True)
        with ctx.db.tx() as c:
            demo.packs.sync(c, ctx.now())
            demo._person(c, ctx, demo.SYSTEM_USER)
            demo._owner(c, ctx, "vouch")
            c.execute("INSERT INTO flags (name, value) VALUES ('demo_ready', '1')")

    def ctrl_c(self: cli.Children) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr(cli.Children, "start", start)
    monkeypatch.setattr(cli.Children, "watch", ctrl_c)
    monkeypatch.setattr(cli, "_wait_for_server", lambda *_: None)
    monkeypatch.setattr(cli, "check_port", lambda _: None)
    monkeypatch.setattr(cli, "read_env_file", lambda _: {"VOUCH_LOG_BACKUPS": "4"})
    monkeypatch.delenv("VOUCH_LOG_BACKUPS", raising=False)
    monkeypatch.setattr(demo, "fill", fill)
    monkeypatch.setenv("VOUCH_OWNER_TOKEN", "planted-fake-token")

    for _ in range(2):
        with pytest.raises(KeyboardInterrupt):
            cli.run_demo(tmp_path, 8000, fresh=False, live=False)

    assert filled == [True]
    with sqlite3.connect(tmp_path / "demo.db") as c:  # a network without Vouch's own agents gets them, and only once
        joined = [x[0] for x in c.execute("SELECT name FROM agents ORDER BY name")]
    assert joined == ["vouch/assistant", "vouch/concierge", "vouch/scheduler"]
    tokens = [env.get("VOUCH_OWNER_TOKEN") for name, env in started if name.startswith("agents.")]
    assert len(set(tokens)) == 4 and all(t and t.startswith("vouch_owner_") for t in tokens)
    others = [env for name, env in started if not name.startswith("agents.")]
    assert len(others) == 4 and not any("VOUCH_OWNER_TOKEN" in env for env in others)
    assert all(env["VOUCH_LOG_BACKUPS"] == "4" for name, env in started if name == "web server")


def test_the_secret_key_is_private_and_reused(tmp_path: Path):
    key = cli.secret_key(tmp_path)
    assert stat.S_IMODE((tmp_path / "demo.key").stat().st_mode) == 0o600
    assert cli.secret_key(tmp_path) == key and len(key) == 44


def test_fresh_deletes_only_what_the_command_made(tmp_path: Path):
    (tmp_path / "hosted").mkdir()
    with sqlite3.connect(tmp_path / "demo.db") as c:
        c.execute("CREATE TABLE agents (id TEXT, hosting TEXT)")
        c.execute("INSERT INTO agents VALUES ('ag_ours', 'vouch'), ('ag_self', 'self')")
    c.close()
    keep = ["demo.key", "vouch.db", "model-budget.json", "hosted/ag_someone_else.json", "hosted/ag_self.json"]
    for name in [*keep, "demo.db-wal", "hosted/ag_ours.json"]:
        (tmp_path / name).write_text("x")

    cli.start_over(tmp_path)

    left = {str(p.relative_to(tmp_path)) for p in tmp_path.rglob("*") if p.is_file()}
    assert left == set(keep)


def test_a_taken_port_is_explained(capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    monkeypatch.setattr(cli, "DATA", tmp_path / "data")
    with socket.socket() as busy:
        busy.bind(("127.0.0.1", 0))
        busy.listen()
        assert cli.main(["demo", "--fresh", "--port", str(busy.getsockname()[1])]) == 1
    out = capsys.readouterr().out.strip()
    assert "--port" in out and "\n" not in out
    assert not (tmp_path / "data").exists()


def test_live_mode_without_a_key_starts_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.setattr(cli, "read_env_file", lambda _: {})
    monkeypatch.setattr(cli, "check_port", lambda _: None)
    with pytest.raises(demo.DemoFailed, match="OPENROUTER_API_KEY"):
        cli.run_demo(tmp_path / "data", 8000, fresh=False, live=True)
    assert not (tmp_path / "data").exists()


def test_the_web_server_starts_on_this_computer_only_and_is_ended(tmp_path: Path):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = {
        **os.environ,
        "PYTHONPATH": os.pathsep.join([str(ROOT / "src"), str(ROOT)]),  # only needed for a git worktree
        "VOUCH_DB": str(tmp_path / "demo.db"),
        "VOUCH_DEMO_PORT": str(port),
        "VOUCH_MODE": "replay",
    }
    command = [sys.executable, "-m", "uvicorn", "--factory", "vouch_server.demo:web_app", "--port", str(port)]
    children = cli.Children(tmp_path)
    web = children.start("web server", command, env)
    try:
        cli._wait_for_server(f"http://127.0.0.1:{port}", web)
    finally:
        children.stop()
    assert web.process.poll() is not None
    assert "database_closed" in web.log.read_text()
    cli.check_port(port)


def _until_logged(child: cli.Child, word: str) -> None:
    while word not in child.log.read_text():
        assert child.process.poll() is None, child.log.read_text()
        with suppress(subprocess.TimeoutExpired):
            child.process.wait(0.02)


def test_stopping_ends_even_a_child_that_ignores_the_request(tmp_path: Path):
    stubborn = "import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); print('up'); time.sleep(60)"
    polite = "import time; print('up'); time.sleep(60)"
    children = cli.Children(tmp_path)
    started = [children.start(f"c{i}", [sys.executable, "-u", "-c", code], {}) for i, code in
               enumerate([stubborn, polite])]  # fmt: skip
    for child in started:
        _until_logged(child, "up")
    began = os.times().elapsed
    children.stop()
    assert os.times().elapsed - began < 3
    assert all(child.process.poll() is not None for child in started)


def test_a_child_that_dies_is_named_and_restarted_three_times(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    children = cli.Children(tmp_path)
    child = children.start("hosted runner", [sys.executable, "-c", "print('ran')"], {})
    for _ in range(6):
        child.process.wait(5)
        children.watch()
    assert child.restarts == 3 and child.log.read_text().count("ran") == 4
    out = capsys.readouterr().out
    assert out.count("hosted runner") == 4 and out.count(str(child.log)) == 4


def test_a_public_address_turns_off_sign_in_without_a_password(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("VOUCH_PUBLIC_URL", "https://vouch.example")
    monkeypatch.setenv("VOUCH_DEMO_PORT", "8000")
    monkeypatch.setenv("VOUCH_DB", str(tmp_path / "demo.db"))
    # The worst case: the proxy hides the visitor, so everybody seems to be on this computer.
    with TestClient(demo.web_app(), base_url="https://vouch.example", client=("127.0.0.1", 1)) as web:
        assert web.get("/v1/meta").json()["local_demo"] is False
        own = {"Origin": "https://vouch.example"}
        assert web.post("/v1/auth/demo", headers=own).status_code == 403
        assert web.post("/v1/auth/demo", headers={"Origin": "http://127.0.0.1:8000"}).status_code == 403
        new = {"email": "visitor@example.com", "password": "made-up-words"}
        joined = web.post("/v1/auth/signup", headers=own, json=new)
        assert joined.is_success and "secure" in joined.headers["set-cookie"].lower()
        # Not the network: only their own work, of which there is none.
        assert web.post("/v1/stop-all", headers=own).json() == {"stopped": 0}
        assert web.get("/v1/meta").json()["stopped"] is False


@pytest.mark.parametrize("url", ["http://vouch.example", "https://vouch.example/path", "https://localhost", "vouch"])
def test_a_public_address_must_be_a_real_https_address(url: str, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("VOUCH_PUBLIC_URL", url)
    with pytest.raises(BadSetup, match="VOUCH_PUBLIC_URL"):
        demo_origins("8000")
