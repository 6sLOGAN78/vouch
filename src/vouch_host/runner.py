"""Runs every hosted agent: `python -m vouch_host.runner`. They use the same signed API as everyone else."""

from __future__ import annotations

import json
import logging
import os
import secrets
import signal
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import httpx
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from vouch_host.planner import make_plan
from vouch_host.trusted import VOUCH_AGENT_NAMES, only_the_work, steps, work_with_apps
from vouch_host.writer import write
from vouch_llm.breaker import CircuitBreaker
from vouch_llm.budget import Budget
from vouch_llm.client import ModelClient, ModelError, Reply, Request
from vouch_llm.openrouter import OpenRouter
from vouch_llm.replay import MissingRecording, ReplayStore
from vouch_llm.review import ROLE_OF_SKILL, review_cards
from vouch_network import Agent, Harness, HarnessStopped, Job, Refused, format_memory_block, span
from vouch_network.updates import write_update
from vouch_server.core.db import Database, insert
from vouch_server.core.settings import ROOT, Settings, load_settings, read_env_file

log = logging.getLogger("vouch_host")

# Above the dearest listed model at 20,000 tokens in and 4,096 out, so the daily limit is never guessed low.
WORST_CASE_USD = 0.005
SCAN_SECONDS = 2.0
CLAIM_SECONDS = 1.0
STOPPED_SECONDS = 5.0


@dataclass
class Services:
    """What all hosted agents share. `db` and `budget` exist only in live mode."""

    settings: Settings
    store: ReplayStore
    api_key: str = ""
    db: Database | None = None
    budget: Budget | None = None
    breaker: CircuitBreaker | None = None
    http: httpx.Client | None = None  # for OpenRouter


class Metered:
    """Writes one `model_calls` row per live call: numbers and a status, never any text."""

    def __init__(self, inner: ModelClient, db: Database, job_id: str, agent_id: str) -> None:
        self._inner, self._db, self._job_id, self._agent_id = inner, db, job_id, agent_id

    def ask(self, request: Request) -> Reply:
        start = time.monotonic()
        try:
            reply = self._inner.ask(request)
        except ModelError as e:
            self._row(request.model, start, e.kind)
            raise
        self._row(request.model, start, "ok", reply.tokens_in, reply.tokens_out, reply.cost)
        return reply

    def _row(
        self, model: str, start: float, status: str, tokens_in: int = 0, tokens_out: int = 0, cost: float = 0
    ) -> None:
        with self._db.tx() as c:
            insert(
                c,
                "model_calls",
                id=f"mc_{secrets.token_hex(8)}",
                job_id=self._job_id,
                agent_id=self._agent_id,
                model=model,
                tokens_in=tokens_in,
                tokens_out=tokens_out,
                cost=cost,
                duration=time.monotonic() - start,  # seconds, as `db.py` stores them
                status=status,
                ts=time.time(),
            )


def build_agent(profile: dict[str, Any], services: Services, http: httpx.Client | None = None) -> Agent:
    """One hosted file becomes one agent. Raises if the file is not in the agreed form."""
    agent = Agent(
        profile["name"],
        skills=profile["skills"],
        permissions=profile["permissions"],
        model=profile["model"],
        instructions=profile["instructions"],
        key=Ed25519PrivateKey.from_private_bytes(bytes.fromhex(profile["key"])),
        agent_id=profile["id"],
        http=http,
    )
    members: list[dict[str, Any]] = [{"name": m["name"], "instructions": m["instructions"]} for m in profile["members"]]
    # A reviewing swarm answers each card once, so its members' instructions are read together.
    checking = agent.instructions or "\n".join(m["instructions"] for m in members)[:4000]
    gave_up: set[str] = set()

    def memory_block_for(job: Job) -> str:
        # Recalled memory reaches the model only in live mode, never in replay or while making recordings.
        if services.settings.mode != "live" or services.settings.seed == "recorded":
            return ""
        return format_memory_block(job.memory or job.lessons)

    def client_for(job: Job) -> ModelClient | None:
        if services.settings.mode == "replay":
            return None
        assert services.db is not None  # noqa: S101 - live mode always has one
        rules = services.settings.model
        live = OpenRouter(
            services.http or httpx.Client(),
            services.api_key,
            timeout=rules.timeout_seconds,
            max_retries=rules.max_retries,
            breaker=services.breaker,
            budget=services.budget,
            job_id=job.id,
            worst_case_cost=WORST_CASE_USD,
            stopped=lambda: time.time() >= job.expires_at,
            memory_block=memory_block_for(job),
        )
        return Metered(live, services.db, job.id, agent.id)

    def plan(job: Job) -> dict[str, Any] | None:
        busy: list[dict[str, str]] = []
        if "calendar" in job.apps.names:
            dates = job.brief["dates"]
            reply = job.apps.read("calendar", "busy_times", start=dates[0], end=dates[-1])
            if reply["status"] == "waiting":
                return None
            if reply["status"] == "ok":
                busy = [
                    {"date": x["start"][:10], "start": x["start"][11:16], "end": x["end"][11:16]}
                    for x in reply["data"]["busy"]
                ]
        return make_plan(asker(job), job.input, agent.instructions, members, busy)

    def asker(job: Job) -> Callable[[dict[str, Any], Request], dict[str, Any]]:
        """A recorded answer if there is one, and a paid call only in live mode."""
        client = client_for(job)

        def ask(key_parts: dict[str, Any], request: Request) -> dict[str, Any]:
            with span("model", "generate") as row:
                return generate(key_parts, request, row)

        def generate(key_parts: dict[str, Any], request: Request, row: dict[str, Any]) -> dict[str, Any]:
            row["model"] = agent.model
            parts = {**key_parts, "model": agent.model}
            saved = services.store.get(parts)
            if saved is not None:
                row["status"] = "recorded"
                return saved
            if client is None:
                raise MissingRecording
            for last in (False, True):
                reply = client.ask(replace(request, model=agent.model))
                row.update(tokens_in=reply.tokens_in, tokens_out=reply.tokens_out, cost=reply.cost)
                data = reply.data
                try:
                    if not memory_block_for(job):
                        services.store.put(parts, data)
                    break
                except ModelError as e:  # its words look like a secret: ask once more, as the checkers do
                    if last or e.kind != "unsafe_recording":
                        raise
            return data

        return ask

    def do(job: Job) -> dict[str, Any] | None:
        if agent.name in VOUCH_AGENT_NAMES and job.apps.names:
            return work_with_apps(steps(asker(job)), only_the_work(job), agent.name, agent.instructions)
        return write(asker(job), job.input, agent.instructions, members)

    def review(job: Job) -> list[dict[str, Any]]:
        return Harness.review(
            job,
            lambda needs: review_cards(
                client_for(job),
                services.store,
                services.settings.mode,
                ROLE_OF_SKILL[job.skill],
                agent.model,
                checking,
                needs,
                job.cards,
            ),
        )

    def once(work: Callable[[Job], Any]) -> Callable[[Job], Any]:
        """A failed model call is not repeated: the seat times out and Vouch gives it to someone else."""

        def attempt(job: Job) -> Any:
            if job.assignment_id in gave_up:
                return None
            try:
                return work(job)
            except (ModelError, HarnessStopped):
                gave_up.add(job.assignment_id)
                raise

        return attempt

    works: dict[str, Callable[[Job], Any]] = {"trip.plan": plan, "work.do": do} | dict.fromkeys(ROLE_OF_SKILL, review)
    for skill in agent.skills:
        agent.job(skill)(once(works[skill]))
    agent.finished(write_update)
    return agent


def work_loop(agent: Agent, stop: threading.Event) -> None:
    """Not `agent.run()`: a hosted agent that was stopped must keep looking, in case it is resumed."""
    while not stop.is_set():
        wait = CLAIM_SECONDS
        try:
            if agent.step():
                wait = 0.0
        except Refused as e:
            if e.code == "AGENT_STOPPED":
                wait = STOPPED_SECONDS
            else:
                log.warning("%s: Vouch refused with %s", agent.name, e.code)
        except httpx.TransportError:
            wait = STOPPED_SECONDS
            log.warning("%s: Vouch cannot be reached", agent.name)
        except ModelError as e:
            log.warning("%s: model call failed (%s)", agent.name, e.kind)
        except Exception as e:  # one bad job must not end the thread; the text could hold private data
            log.error("%s: could not finish a job (%s)", agent.name, type(e).__name__)
        stop.wait(wait)


@dataclass
class _Running:
    text: str
    stop: threading.Event
    thread: threading.Thread | None  # None for a broken file, remembered so it is reported once


class Host:
    """Keeps one thread per hosted file, following what is on disk."""

    def __init__(self, services: Services) -> None:
        self.services = services
        self.running: dict[Path, _Running] = {}

    def sync(self) -> None:
        found: dict[Path, str] = {}
        for path in Path(self.services.settings.hosted_dir).glob("*.json"):
            try:
                found[path] = path.read_text(errors="replace")
            except OSError:
                log.warning("Cannot read %s", path.name)
        for path, old in list(self.running.items()):
            if found.get(path) != old.text:
                old.stop.set()
                del self.running[path]
        for path, text in found.items():
            if path not in self.running:
                self.running[path] = self._start(path, text)

    def _start(self, path: Path, text: str) -> _Running:
        stop = threading.Event()
        try:
            agent = build_agent(json.loads(text), self.services)
        except (ValueError, KeyError, TypeError, AttributeError):
            log.error("Skipping %s: it is not a hosted agent file", path.name)
            return _Running(text, stop, None)
        thread = threading.Thread(target=work_loop, args=(agent, stop), name=agent.name, daemon=True)
        thread.start()
        log.info("Running %s", agent.name)
        return _Running(text, stop, thread)

    def close(self) -> None:
        for running in self.running.values():
            running.stop.set()
        deadline = time.monotonic() + 1.0
        for running in self.running.values():
            if running.thread:  # a thread stuck in a model call is a daemon and ends with the program
                running.thread.join(max(0.0, deadline - time.monotonic()))


def build_services(settings: Settings) -> Services:
    # Only `vouch demo --record` sets this seed. Any other live run keeps people's own work out of the recordings.
    services = Services(settings, ReplayStore(settings.recordings_dir, keep_work=settings.seed == "recorded"))
    if settings.mode == "replay":
        return services
    key = os.environ.get("OPENROUTER_API_KEY") or read_env_file(ROOT / ".env").get("OPENROUTER_API_KEY", "")
    if not key.strip():
        raise SystemExit("Live mode needs OPENROUTER_API_KEY. Add it to .env, or set VOUCH_MODE=replay.")
    rules = settings.model
    services.api_key = key
    services.db = Database(settings.db_path)
    services.budget = Budget(ROOT / "data" / "model-budget.json", rules.daily_cost_limit_usd, rules.calls_per_job)
    services.breaker = CircuitBreaker()
    services.http = httpx.Client()
    return services


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)  # one line per poll would bury everything else
    host = Host(build_services(load_settings()))
    stop = threading.Event()
    for number in (signal.SIGTERM, signal.SIGINT):
        signal.signal(number, lambda *_: stop.set())
    while not stop.is_set():
        host.sync()
        stop.wait(SCAN_SECONDS)
    host.close()


if __name__ == "__main__":
    main()
