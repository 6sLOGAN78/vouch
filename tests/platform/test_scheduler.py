import json
import multiprocessing
import secrets
import sqlite3
import threading
from contextlib import closing

from fastapi.testclient import TestClient

from tests.platform.conftest import ORIGIN
from vouch_server.api.app import create_app
from vouch_server.core.context import Context
from vouch_server.core.db import Database, insert
from vouch_server.core.settings import Settings
from vouch_server.platform import logs
from vouch_server.platform.scheduler import Scheduler

ADMIN = "/v1/admin/scheduler"


def test_admin_jobs_backup_and_cleanup(tmp_path, clock, monkeypatch):
    path = tmp_path / "main.db"
    settings = Settings(db_path=str(path), secret_key=secrets.token_urlsafe(), local_demo=True, backup_keep=2)
    app = create_app(settings, clock)
    ctx = app.state.ctx
    reflected = []
    monkeypatch.setattr(ctx.memory, "reflect", lambda: reflected.append(1))
    with TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN}, client=("127.0.0.1", 1234)) as client:
        run = ADMIN + "/reflect/run"
        assert client.get(ADMIN).status_code == 401
        client.post("/v1/auth/guest").raise_for_status()
        assert client.get(ADMIN).status_code == client.post(run).status_code == 403
        client.post("/v1/auth/demo").raise_for_status()
        jobs = {j["name"]: j for j in client.get(ADMIN).json()["jobs"]}
        assert set(jobs) == {"outbox", "weekly_summary", "backup", "cleanup", "reflect"}
        assert not jobs["outbox"]["enabled"] and jobs["outbox"]["next_run"] is None
        assert client.post(ADMIN + "/outbox/run").status_code == 409
        assert client.post(ADMIN + "/unknown/run").status_code == 404
        assert client.post(run, headers={"Origin": "https://elsewhere.invalid"}).status_code == 403
        assert not reflected
        result = client.post(run).json()
        assert result["result"] == "ok" and result["started_at"] == result["ended_at"] == clock()
        assert result["next_run"] > clock() and reflected == [1]
        copies = tmp_path / "main.db.backups"
        copies.mkdir()
        other = copies / "manual.db"
        other.touch()
        for _ in range(3):
            assert client.post(ADMIN + "/backup/run").json()["result"] == "ok"
        files = list(copies.glob("nightly-*.db"))
        assert len(files) == 2 and other.exists()
        for target in files:
            assert target.stat().st_mode & 0o077 == 0
            with closing(sqlite3.connect(target)) as saved:
                assert saved.execute("PRAGMA integrity_check").fetchone() == ("ok",)
                assert saved.execute("SELECT count(*) FROM scheduler_runs WHERE name='reflect'").fetchone()[0] == 1
        with ctx.db.tx() as c:
            insert(c, "sessions", token_hash="old", user_id="u_vouch", created_at=0, last_seen=0, expires_at=1)
        assert client.post(ADMIN + "/cleanup/run").json()["result"] == "ok"
        with ctx.db.tx() as c:
            assert not c.execute("SELECT 1 FROM sessions WHERE token_hash='old'").fetchone()
            assert c.execute("SELECT count(*) FROM scheduler_runs WHERE ended_at IS NOT NULL").fetchone()[0] == 5
    assert not app.state.scheduler.engine.running


def _worker(path, started, release):
    with closing(Database(path)) as database:
        ctx = Context(Settings(db_path=path), database)
        scheduler = Scheduler(ctx)

        def block(ctx):
            started.set()
            assert release.wait(10)

        scheduler.jobs["cleanup"] = (scheduler.jobs["cleanup"][0], block, True)
        scheduler.run("cleanup")


def test_only_one_process_can_enter_a_job(tmp_path):
    path = str(tmp_path / "shared.db")
    mp = multiprocessing.get_context("spawn")
    started, release = mp.Event(), mp.Event()
    worker = mp.Process(target=_worker, args=(path, started, release))
    worker.start()
    try:
        assert started.wait(10)
        with closing(Database(path)) as database:
            scheduler = Scheduler(Context(Settings(db_path=path), database))
            assert scheduler.run("cleanup") is None
            active = next(j for j in scheduler.list_jobs() if j["name"] == "cleanup")
            assert active["result"] == "running" and active["ended_at"] is None
    finally:
        release.set()
        worker.join(10)
    assert worker.exitcode == 0
    with closing(Database(path)) as database:
        scheduler = Scheduler(Context(Settings(db_path=path), database))
        assert scheduler.run("cleanup")["result"] == "ok"


def test_restart_coalesces_missed_slots_and_records_failures(tmp_path, clock, advance, capsys):
    path = str(tmp_path / "restart.db")
    settings = Settings(db_path=path)
    with closing(Database(path)) as database:
        Scheduler(Context(settings, database, clock))
    advance(86400 * 15)
    ran = threading.Event()

    def fail(ctx):
        ran.set()
        raise RuntimeError("private details")

    with closing(Database(path)) as database:
        scheduler = Scheduler(Context(settings, database, clock))
        scheduler.jobs["reflect"] = (scheduler.jobs["reflect"][0], fail, True)
        scheduler.start()
        try:
            job = scheduler.engine.get_job("reflect")
            assert job.coalesce and job.max_instances == 1 and job.misfire_grace_time is None
            assert ran.wait(5)
        finally:
            scheduler.close()
        assert scheduler.run("reflect", scheduled=True) is None
        with database.tx() as c:
            runs = c.execute("SELECT * FROM scheduler_runs WHERE name='reflect'").fetchall()
            assert len(runs) == 1 and runs[0]["result"] == "failed" and runs[0]["next_run"] > clock()
        assert "private details" not in capsys.readouterr().out


def test_sample_successful_polls_only(capsys):
    logs.configure("info", sample_every=3)
    poll = dict(route="/v1/jobs/claim", method="POST", status=200)
    try:
        for i in range(7):
            logs.log("http_request", index=i, **poll)
        logs.log("http_request", "warning", **poll)
        logs.log("http_request", job_id="job_a", **poll)
        logs.log("http_request", route=poll["route"], status=403)
        logs.log("access_refused", extra="re_" + secrets.token_hex(9))
    finally:
        logs.configure("info")
    events = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert [e.get("index") for e in events] == [0, 3, 6, None, None, None, None]
    assert events[4]["job_id"] == "job_a" and events[6]["extra"] == "[redacted]"
