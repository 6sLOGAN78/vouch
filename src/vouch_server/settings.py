"""Every adjustable number in Vouch lives here, so a rule can be changed in one place."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2]
SESSION_IDLE_SECONDS = 1800


class BadSetup(RuntimeError):
    """The program must not start with these settings."""


@dataclass(frozen=True)
class TrustRules:
    start_good: float = 1.0
    start_bad: float = 3.0
    memory: float = 20.0  # older evidence is scaled down to this total
    failure_weight: float = 3.0  # one failure counts as much as three successes
    test_job_cap: float = 74.0  # test jobs alone can never lift trust above this
    enter_level_1: float = 70.0
    leave_level_1: float = 60.0
    clean_tests_needed: int = 2
    test_jobs_per_owner_per_day: int = 5


@dataclass(frozen=True)
class MatchRules:
    trust_weight: float = 0.8
    capacity_weight: float = 0.2
    field_weight: float = 0.2  # added when an agent says it is good at this kind of work
    online_seconds: float = 10.0


@dataclass(frozen=True)
class JobRules:
    plants: int = 3
    controls: int = 2
    max_replacements: int = 2
    maker_fix_attempts: int = 1
    assignment_seconds: float = 90.0
    max_body_bytes: int = 64 * 1024
    message_age_seconds: float = 60.0
    approval_seconds: float = 600.0


@dataclass(frozen=True)
class ModelRules:
    allowed: tuple[str, ...] = (
        "anthropic/claude-haiku-5.5",
        "openai/gpt-6-luna",
        "deepseek/deepseek-v4.1-flash",
        "z-ai/glm-5.3:free",
    )
    calls_per_job: int = 12
    daily_cost_limit_usd: float = 0.20
    timeout_seconds: float = 45.0
    max_retries: int = 2


@dataclass(frozen=True)
class Settings:
    db_path: str = str(ROOT / "vouch.db")
    mode: str = "replay"  # "replay" uses recorded AI replies, "live" calls OpenRouter
    local_demo: bool = False  # "Continue as demo user". Only `vouch demo` turns it on, never a real server
    secret_key: str = ""  # encrypts app tokens; created by setup
    seed: str | None = None  # fixed only for prepared scenarios and tests
    log_level: str = "INFO"
    allowed_origins: tuple[str, ...] = ("http://127.0.0.1:8000", "http://localhost:8000")
    web_dir: str = str(ROOT / "web" / "out")
    recordings_dir: str = str(ROOT / "recordings")
    hosted_dir: str = str(ROOT / "data" / "hosted")  # private keys and settings of agents that Vouch runs
    trust: TrustRules = field(default_factory=TrustRules)
    match: MatchRules = field(default_factory=MatchRules)
    job: JobRules = field(default_factory=JobRules)
    model: ModelRules = field(default_factory=ModelRules)

    def check(self) -> Settings:
        if self.mode not in ("replay", "live"):
            raise BadSetup(f"VOUCH_MODE must be 'replay' or 'live', not {self.mode!r}")
        if self.local_demo and not all(is_loopback(o) for o in self.allowed_origins):
            raise BadSetup("VOUCH_LOCAL_DEMO signs people in without a password, so every origin must be this computer")
        if self.trust.leave_level_1 > self.trust.enter_level_1:
            raise BadSetup("The trust needed to stay must not be higher than the trust needed to enter")
        if self.trust.test_job_cap < self.trust.enter_level_1:
            raise BadSetup("test_job_cap is below enter_level_1, so no new agent could ever become trusted")
        return self


def is_loopback(origin: str) -> bool:
    return urlsplit(origin).hostname in ("127.0.0.1", "localhost", "::1")


def read_env_file(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    pairs = (line.split("=", 1) for line in path.read_text().splitlines() if "=" in line and line[:1] != "#")
    return {k.strip(): v.strip().strip('"') for k, v in pairs}


def load_settings(**overrides: object) -> Settings:
    env = {**read_env_file(ROOT / ".env"), **os.environ}
    values: dict[str, object] = {
        "db_path": env.get("VOUCH_DB", Settings.db_path),
        "mode": env.get("VOUCH_MODE", "replay"),
        "local_demo": env.get("VOUCH_LOCAL_DEMO", "0") == "1",
        "secret_key": env.get("VOUCH_SECRET_KEY", ""),
        "log_level": env.get("VOUCH_LOG_LEVEL", "INFO"),
        "seed": env.get("VOUCH_SEED"),  # only `vouch demo --record` sets it: it makes the hidden checks predictable
    }
    return Settings(**{**values, **overrides}).check()  # type: ignore[arg-type]
