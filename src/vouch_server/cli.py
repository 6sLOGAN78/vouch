"""The `vouch` command. `vouch demo` starts the web server and every demo agent on this computer."""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import runpy
import signal
import socket
import sqlite3
import subprocess  # noqa: S404 - it starts our own modules, with arguments made here
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import httpx

from vouch_network import evaluate
from vouch_server import demo
from vouch_server.core.context import Context
from vouch_server.core.db import Database, backup
from vouch_server.core.settings import (
    DRAIN_SECONDS,
    ROOT,
    SERVER_OPTIONS,
    SHUTDOWN_SECONDS,
    BadSetup,
    Settings,
    demo_origins,
    load_settings,
    public_url,
    read_env_file,
    secret_key,
)
from vouch_server.platform import logs

DATA = ROOT / "data"  # Settings.hosted_dir is DATA / "hosted", where the runner looks
MAX_RESTARTS = 3


def say(text: str) -> None:
    print(text, flush=True)


@dataclass
class Child:
    name: str
    command: list[str]
    env: dict[str, str]
    log: Path
    process: subprocess.Popen[bytes]
    restarts: int = 0
    given_up: bool = False


class Children:
    """The programs this command started, and only those."""

    def __init__(self, logs: Path) -> None:
        self.logs = logs
        self.all: list[Child] = []

    def start(self, name: str, command: list[str], env: dict[str, str]) -> Child:
        log = self.logs / f"{name.replace(' ', '-')}.log"
        child = Child(name, command, env, log, self._spawn(command, env, log))
        self.all.append(child)
        return child

    def _spawn(self, command: list[str], env: dict[str, str], log: Path) -> subprocess.Popen[bytes]:
        with log.open("ab") as out:
            # Its own session, so Ctrl-C reaches only this program, which then ends the children itself.
            return subprocess.Popen(  # noqa: S603
                command, cwd=ROOT, env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=out, start_new_session=True
            )

    def watch(self) -> None:
        for child in self.all:
            if child.given_up or child.process.poll() is None:
                continue
            if child.restarts == MAX_RESTARTS:
                child.given_up = True
                say(f"The {child.name} stopped again and will not be restarted. Its log is {child.log}")
                continue
            child.restarts += 1
            say(f"The {child.name} stopped unexpectedly. Restarting it. Its log is {child.log}")
            child.process = self._spawn(child.command, child.env, child.log)

    def stop(self) -> None:
        for child in self.all:
            child.process.terminate()  # does nothing if it already ended
        deadline = time.monotonic() + 2.0
        for child in self.all:
            until = deadline + DRAIN_SECONDS + SHUTDOWN_SECONDS if child.name == "web server" else deadline
            try:
                child.process.wait(max(0.0, until - time.monotonic()))
            except subprocess.TimeoutExpired:
                child.process.kill()
                child.process.wait()


def start_over(data: Path) -> None:
    """Delete the demo database and the hosted agent files listed in it. Nothing else."""
    database = data / "demo.db"
    if database.exists():
        # A database that was never finished lists no agents.
        with contextlib.suppress(sqlite3.DatabaseError), contextlib.closing(sqlite3.connect(database)) as c:
            for (agent_id,) in c.execute("SELECT id FROM agents WHERE hosting = 'vouch'").fetchall():
                (data / "hosted" / f"{agent_id}.json").unlink(missing_ok=True)
    for path in data.glob("demo.db*"):
        path.unlink()


def check_port(port: int) -> None:
    try:
        with socket.socket() as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)  # as the web server does
            s.bind(("127.0.0.1", port))
    except (OSError, OverflowError) as e:
        other = 8001 if port != 8001 else 8002
        raise demo.DemoFailed(
            f"Port {port} cannot be used (something else may be using it): try `uv run vouch demo --port {other}`."
        ) from e


def _wait_for_server(url: str, web: Child) -> None:
    deadline = time.monotonic() + 15
    while web.process.poll() is None and time.monotonic() < deadline:
        with contextlib.suppress(httpx.HTTPError):
            if httpx.get(f"{url}/readyz", timeout=1, trust_env=False).is_success:
                return
        time.sleep(0.1)
    raise demo.DemoFailed(f"The web server did not start; its log is {web.log}")


def run_demo(data: Path, port: int, fresh: bool, live: bool) -> None:
    origins = demo_origins(str(port))
    public = public_url()
    check_port(port)  # first, so --fresh never deletes the database of a demo that is still running
    mode = "live" if live else "replay"
    options = {**read_env_file(ROOT / ".env"), **os.environ}
    model_key = {}
    if live:
        key = options.get("OPENROUTER_API_KEY", "")
        if not key.strip():
            raise demo.DemoFailed("Live mode needs OPENROUTER_API_KEY: add it to .env, or start without --live.")
        model_key = {"OPENROUTER_API_KEY": key}
    (data / "logs").mkdir(mode=0o700, parents=True, exist_ok=True)
    database = str(data / "demo.db")
    log_file = options.get("VOUCH_LOG_FILE") or str(data / "logs" / "web-server.log")
    settings = load_settings(
        env=options,
        db_path=database,
        mode=mode,
        hosted_dir=str(data / "hosted"),
        allowed_origins=origins,
        local_demo=public is None,
        log_file=log_file,
        secret_key=secret_key(data),
    ).check(server=True)
    if fresh:
        start_over(data)

    url = f"http://127.0.0.1:{port}"
    env = {
        **os.environ,
        "PYTHONUNBUFFERED": "1",
        "VOUCH_MODE": mode,
        "VOUCH_DB": database,
        "VOUCH_HOSTED_DIR": settings.hosted_dir,
        "VOUCH_SERVER": url,
        "VOUCH_LOCAL_DEMO": "0",  # only the web server signs people in, and it asks for this itself
    }
    for name in ("VOUCH_OWNER_TOKEN", "VOUCH_SECRET_KEY", "OPENROUTER_API_KEY", *SERVER_OPTIONS):
        env.pop(name, None)
    if settings.seed:
        env["VOUCH_SEED"] = settings.seed
    python = sys.executable
    children = Children(data / "logs")
    ctx = None
    try:
        say("Starting the web server.")
        server = [python, "-m", "uvicorn", "--factory", "vouch_server.demo:web_app", "--host", "127.0.0.1"]
        server += [
            "--port",
            str(port),
            "--no-access-log",
            # Only the web proxy on this computer may say who the visitor is.
            *(["--proxy-headers", "--forwarded-allow-ips", "127.0.0.1"] if public else ["--no-proxy-headers"]),
            "--timeout-lame-duck",
            str(DRAIN_SECONDS),
            "--timeout-graceful-shutdown",
            str(SHUTDOWN_SECONDS),
        ]
        web = children.start(
            "web server",
            server,
            {
                **env,
                **{name: options[name] for name in SERVER_OPTIONS if name in options},
                "VOUCH_DEMO_PORT": str(port),
                "VOUCH_SECRET_KEY": settings.secret_key,
                "VOUCH_LOG_FILE": log_file,
                "VOUCH_LOG_LEVEL": settings.log_level,
                "VOUCH_LOG_MAX_BYTES": str(settings.log_max_bytes),
                "VOUCH_LOG_BACKUPS": str(settings.log_backups),
                "VOUCH_WEB_DIR": settings.web_dir,
                "VOUCH_REPLAY_PAUSE": options.get("VOUCH_REPLAY_PAUSE", "2.5"),
            },
        )
        _wait_for_server(url, web)
        ctx = Context(settings, Database(database))
        logs.configure("error")  # this window shows plain words only; the server writes its own log file
        tokens = demo.owner_tokens(ctx)
        say("Starting the agents.")
        children.start("hosted runner", [python, "-m", "vouch_host.runner"], {**env, **model_key})
        for owner, module in demo.SELF_HOSTED.items():
            # HOME is the data folder so that the demo agents keep their private keys there.
            private = {**env, **model_key, "VOUCH_OWNER_TOKEN": tokens[owner], "HOME": str(data)}
            children.start(module, [python, "-m", module], private)

        def pause() -> None:
            children.watch()
            time.sleep(0.2)

        if not demo.is_ready(ctx):
            demo.fill(ctx, pause, 120 if live else 20, say)
        demo.add_newcomers(ctx, say)
        if not Path(ctx.settings.web_dir).is_dir():
            say("The web pages are not built (web/out is missing), so only the API will answer.")
        ai = "Live AI" if live else "Recorded AI replies"
        say(f"\nVouch is ready: {public or url}\nMode: {ai}\nPress Ctrl-C to stop.")
        while True:
            children.watch()
            time.sleep(0.5)
    finally:
        for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            signal.signal(number, signal.SIG_IGN)  # a second signal must not leave children behind
        children.stop()
        if ctx:
            ctx.db.close()


def _backup(destination: Path) -> int:
    source = Path(os.environ.get("VOUCH_DB") or Settings.db_path)
    if "VOUCH_DB" not in os.environ and not source.exists():
        source = DATA / "demo.db"
    try:
        backup(source, destination)
    except FileExistsError:
        say("Backup refused. Choose a file that does not already exist.")
        return 1
    except (sqlite3.Error, OSError, BadSetup):
        say("Backup failed. Check the source database, destination directory and available space.")
        return 1
    say(f"Saved and verified a backup of {source} at {destination}.")
    return 0


def main(argv: list[str] | None = None, run: Callable[[Path, int, bool, bool], None] = run_demo) -> int:
    parser = argparse.ArgumentParser(prog="vouch")
    commands = parser.add_subparsers(dest="command", required=True)
    local = commands.add_parser("eval", help="run a trusted local agent and its offline cases")
    local.add_argument("file", type=Path)
    copy = commands.add_parser("backup", help="back up VOUCH_DB, vouch.db or the local demo database")
    copy.add_argument("file", type=Path)
    commands.add_parser("trusted", help="deploy the three Vouch trusted agents (assistant, concierge, scheduler)")
    options = commands.add_parser("demo", help="start a working network on this computer")
    options.add_argument("--fresh", action="store_true", help="delete the demo database and start over")
    options.add_argument("--live", action="store_true", help="use live AI instead of recorded replies")
    options.add_argument(
        "--record", action="store_true", help="start over with live AI and keep its replies for replay"
    )
    options.add_argument("--port", type=int, default=8000)
    args = parser.parse_args(argv)
    if args.command == "eval":
        try:
            module = runpy.run_path(str(args.file))
            say(json.dumps(evaluate(module["agent"], module["cases"])))
        except Exception:
            say("Evaluation failed. Check that the file defines agent and cases.")
            return 1
        return 0
    if args.command == "backup":
        return _backup(args.file)
    if args.command == "trusted":
        from vouch_host.trusted import deploy_vouch_agents

        settings = load_settings()
        ctx = Context(settings, Database(settings.db_path))
        try:
            deployed = deploy_vouch_agents(ctx)
        finally:
            ctx.db.close()
        say(json.dumps({"deployed": deployed}))
        return 0

    def interrupt(*_: object) -> None:
        raise KeyboardInterrupt

    for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(number, interrupt)
    try:
        if args.record:
            os.environ["VOUCH_SEED"] = "recorded"  # the same hidden checks that replay will ask for
        run(DATA, args.port, args.fresh or args.record, args.live or args.record)
    except KeyboardInterrupt:
        say("\nStopped.")
    except (demo.DemoFailed, BadSetup) as e:
        say(str(e))
        return 1
    return 0
