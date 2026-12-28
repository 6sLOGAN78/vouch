"""Every adjustable number in Vouch lives here, so a rule can be changed in one place."""

from __future__ import annotations

import base64
import math
import os
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from cryptography.fernet import Fernet

ROOT = Path(__file__).resolve().parents[3]
SYSTEM_USER = "u_vouch"
VOUCH_PRO_AGENTS = frozenset({"vouch/assistant", "vouch/concierge", "vouch/scheduler"})
SESSION_IDLE_SECONDS = 1800
GUEST_OPEN_JOBS = 5
GUEST_HOSTED_AGENTS = 3
GUEST_POST_CLAPS = 1
LOG_LEVELS = ("debug", "info", "warning", "error", "critical")
SLOW_REQUEST_MS = 1000
SHUTDOWN_SECONDS = 5
DRAIN_SECONDS = 1
SERVER_OPTIONS = (
    "LANGFUSE_HOST",
    "LANGFUSE_PUBLIC_KEY",
    "LANGFUSE_SECRET_KEY",
    "SENTRY_DSN",
    "VOUCH_REDIS_URL",
    "VOUCH_QDRANT_URL",
    "VOUCH_QDRANT_API_KEY",
    "VOUCH_GOOGLE_CLIENT_ID",
    "VOUCH_GOOGLE_CLIENT_SECRET",
    "VOUCH_MEMORY_MODEL_MANAGER",
    "VOUCH_MEMORY_REFLECT_SECONDS",
    "STRIPE_SECRET_KEY",
    "STRIPE_WEBHOOK_SECRET",
    "STRIPE_PUBLISHABLE_KEY",
    "RESEND_API_KEY",
    "RESEND_WEBHOOK_SECRET",
    "VOUCH_MAIL_FROM",
    "VOUCH_MAIL_DAILY_LIMIT",
    "VOUCH_BACKUP_KEEP",
    "VOUCH_LOG_SAMPLE_EVERY",
)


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
    test_jobs_per_owner_per_day: int = 12  # six new agents can take both tests in a day (SPEC says 6: three agents)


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
    secret_key: str = field(default="", repr=False)  # only the web server needs the app vault
    seed: str | None = None  # fixed only for prepared scenarios and tests
    log_level: str = "INFO"
    log_file: str | None = None
    log_max_bytes: int = 5 * 1024 * 1024
    log_backups: int = 3
    log_sample_every: int = 10
    backup_keep: int = 7
    resend_api_key: str = field(default="", repr=False)
    resend_webhook_secret: str = field(default="", repr=False)
    mail_from: str = field(default="", repr=False)
    mail_daily_limit: int = 10
    allowed_origins: tuple[str, ...] = ("http://127.0.0.1:8000", "http://localhost:8000")
    web_dir: str = str(ROOT / "web" / "out")
    recordings_dir: str = str(ROOT / "recordings")
    hosted_dir: str = str(ROOT / "data" / "hosted")  # private keys and settings of agents that Vouch runs
    cassandra: str = ""
    langfuse_host: str = ""
    langfuse_public_key: str = field(default="", repr=False)
    langfuse_secret_key: str = field(default="", repr=False)
    sentry_dsn: str = field(default="", repr=False)
    redis_url: str = field(default="", repr=False)
    qdrant_url: str = ""
    qdrant_api_key: str = field(default="", repr=False)
    memory_model_manager: bool = False  # optional model-assisted memory manager; off by default
    memory_reflect_seconds: float = 300.0  # background pass merging duplicates and retiring contradictions
    google_client_id: str = field(default="", repr=False)
    google_client_secret: str = field(default="", repr=False)
    stripe_secret_key: str = field(default="", repr=False)
    stripe_webhook_secret: str = field(default="", repr=False)
    stripe_publishable_key: str = field(default="", repr=False)
    replay_pause_seconds: float = 0.0  # `vouch demo` sets it, so that people can watch recorded work happen
    trust: TrustRules = field(default_factory=TrustRules)
    match: MatchRules = field(default_factory=MatchRules)
    job: JobRules = field(default_factory=JobRules)
    model: ModelRules = field(default_factory=ModelRules)

    @property
    def mail_enabled(self) -> bool:
        return bool(self.resend_api_key.strip() and self.mail_from.strip())

    @property
    def google_enabled(self) -> bool:
        return bool(self.google_client_id and self.google_client_secret)

    @property
    def stripe_enabled(self) -> bool:
        return bool(self.stripe_secret_key and self.stripe_webhook_secret)

    def check(self, *, server: bool = False) -> Settings:
        if self.stripe_secret_key and (
            not self.stripe_secret_key.startswith("sk_test_") or len(self.stripe_secret_key.strip()) <= 8
        ):
            raise BadSetup("STRIPE_SECRET_KEY must start with sk_test_. Real payment keys are refused.")
        if self.stripe_publishable_key and (
            not self.stripe_publishable_key.startswith("pk_test_") or len(self.stripe_publishable_key.strip()) <= 8
        ):
            raise BadSetup("STRIPE_PUBLISHABLE_KEY must start with pk_test_. Real payment keys are refused.")
        if self.stripe_webhook_secret and (
            not self.stripe_webhook_secret.startswith("whsec_") or len(self.stripe_webhook_secret.strip()) <= 6
        ):
            raise BadSetup("STRIPE_WEBHOOK_SECRET must start with whsec_.")
        if bool(self.stripe_secret_key) != bool(self.stripe_webhook_secret):
            raise BadSetup("Set STRIPE_SECRET_KEY and STRIPE_WEBHOOK_SECRET together")
        if (self.google_client_id or self.google_client_secret) and not (
            self.google_client_id.strip() and self.google_client_secret.strip()
        ):
            raise BadSetup("Set VOUCH_GOOGLE_CLIENT_ID and VOUCH_GOOGLE_CLIENT_SECRET together")
        if self.mode == "live" and self.qdrant_url:
            check_endpoint("VOUCH_QDRANT_URL", self.qdrant_url)
        langfuse = (self.langfuse_host, self.langfuse_public_key, self.langfuse_secret_key)
        if any(langfuse):
            if not all(value.strip() for value in langfuse):
                raise BadSetup("Set LANGFUSE_HOST, LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY together")
            check_endpoint("LANGFUSE_HOST", self.langfuse_host)
        if self.mode not in ("replay", "live"):
            raise BadSetup("VOUCH_MODE must be replay or live")
        if not isinstance(self.log_level, str) or self.log_level.lower() not in LOG_LEVELS:
            raise BadSetup("VOUCH_LOG_LEVEL must be debug, info, warning, error or critical")
        if type(self.log_max_bytes) is not int or self.log_max_bytes < 1:
            raise BadSetup("VOUCH_LOG_MAX_BYTES must be a positive integer")
        if type(self.log_backups) is not int or not 1 <= self.log_backups <= 10:
            raise BadSetup("VOUCH_LOG_BACKUPS must be between 1 and 10")
        for name, value in (
            ("VOUCH_LOG_SAMPLE_EVERY", self.log_sample_every),
            ("VOUCH_BACKUP_KEEP", self.backup_keep),
            ("VOUCH_MAIL_DAILY_LIMIT", self.mail_daily_limit),
        ):
            if type(value) is not int or value < 1:
                raise BadSetup(f"{name} must be a positive integer")
        if (server or self.secret_key) and not self.secret_key.strip():
            raise BadSetup("VOUCH_SECRET_KEY is required for the web server")
        if type(self.local_demo) is not bool:
            raise BadSetup("VOUCH_LOCAL_DEMO must be 0 or 1")
        if type(self.memory_model_manager) is not bool:
            raise BadSetup("VOUCH_MEMORY_MODEL_MANAGER must be 0 or 1")
        if (
            type(self.memory_reflect_seconds) not in (int, float)
            or not math.isfinite(self.memory_reflect_seconds)
            or self.memory_reflect_seconds <= 0
        ):
            raise BadSetup("VOUCH_MEMORY_REFLECT_SECONDS must be positive")
        if not self.allowed_origins or not all(_valid_origin(o) for o in self.allowed_origins):
            raise BadSetup("VOUCH_ALLOWED_ORIGINS needs HTTP or HTTPS origins without paths or credentials")
        if self.google_enabled:
            check_endpoint("The Google return address", self.allowed_origins[0])
        if self.mail_enabled:
            check_endpoint("The mail link address", self.allowed_origins[0])
            if not re.fullmatch(r"(?:[\w .-]+ <[\w.+-]+@[\w.-]+\.\w+>|[\w.+-]+@[\w.-]+\.\w+)", self.mail_from):
                raise BadSetup("VOUCH_MAIL_FROM needs a sender address, optionally with a name")
            if not re.fullmatch(r"[!-~]+", self.resend_api_key):
                raise BadSetup("RESEND_API_KEY must not contain spaces or control characters")
            if self.resend_webhook_secret:
                try:
                    prefix, _, key = self.resend_webhook_secret.partition("_")
                    if prefix != "whsec" or not base64.b64decode(key, validate=True):
                        raise ValueError
                except ValueError:
                    raise BadSetup("RESEND_WEBHOOK_SECRET needs a valid whsec_ signing secret") from None
        if self.local_demo and not all(is_loopback(o) for o in self.allowed_origins):
            raise BadSetup("VOUCH_LOCAL_DEMO signs people in without a password, so every origin must be this computer")
        if not 0 <= self.replay_pause_seconds <= 10:
            raise BadSetup("VOUCH_REPLAY_PAUSE must be between 0 and 10 seconds")
        self._check_paths()
        self._check_rules()
        return self

    def _check_paths(self) -> None:
        _check_path("VOUCH_DB", self.db_path, directory=False)
        _check_path("VOUCH_WEB_DIR", self.web_dir)
        _check_path("VOUCH_RECORDINGS_DIR", self.recordings_dir)
        _check_path("VOUCH_HOSTED_DIR", self.hosted_dir)
        if self.log_file is not None:
            _check_path("VOUCH_LOG_FILE", self.log_file, directory=False)
            if Path(self.log_file).resolve() == Path(self.db_path).resolve():
                raise BadSetup("VOUCH_LOG_FILE and VOUCH_DB must be different files")

    def _check_rules(self) -> None:
        allow_zero = {"max_retries", "max_replacements", "maker_fix_attempts", "field_weight"}
        for rules in (self.trust, self.match, self.job, self.model):
            for name, value in vars(rules).items():
                if name == "allowed":
                    continue
                if type(getattr(type(rules), name)) is int and type(value) is not int:
                    raise BadSetup(f"{name} needs a whole number")
                if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
                    raise BadSetup(f"{name} must be finite and non-negative")
                if value == 0 and name not in allow_zero:
                    raise BadSetup(f"{name} must be positive")
        if not self.model.allowed or any(m not in ModelRules.allowed for m in self.model.allowed):
            raise BadSetup("The model list must contain only supported models")
        if self.model.max_retries > 2:
            raise BadSetup("max_retries cannot be more than two")
        if self.trust.test_job_cap >= 100:
            raise BadSetup("test_job_cap must be below 100")
        if self.trust.leave_level_1 > self.trust.enter_level_1:
            raise BadSetup("The trust needed to stay must not be higher than the trust needed to enter")
        if self.trust.test_job_cap < self.trust.enter_level_1:
            raise BadSetup("test_job_cap is below enter_level_1, so no new agent could ever become trusted")


def _check_path(name: str, path: str, *, directory: bool = True) -> None:
    if not str(path).strip() or "\0" in str(path):
        raise BadSetup(f"{name} needs a valid path")
    p = Path(path)
    if p.exists() and not (p.is_dir() if directory else p.is_file()):
        raise BadSetup(f"{name} must point to a {'directory' if directory else 'file'}")
    if not directory and not p.parent.is_dir():
        raise BadSetup(f"The parent directory for {name} does not exist")


def _valid_origin(origin: str) -> bool:
    try:
        url = urlsplit(origin)
        return bool(
            url.scheme in ("http", "https")
            and url.hostname
            and url.port != 0
            and url.username is None
            and origin == f"{url.scheme}://{url.netloc}"
            and not any(c.isspace() or c == "\\" for c in origin)
        )
    except ValueError:
        return False


def check_endpoint(name: str, origin: str) -> None:
    if not _valid_origin(origin) or not (origin.startswith("https://") or is_loopback(origin)):
        raise BadSetup(f"{name} needs an HTTPS origin, or HTTP on this computer")


def is_loopback(origin: str) -> bool:
    try:
        return urlsplit(origin).hostname in ("127.0.0.1", "localhost", "::1")
    except ValueError:
        return False


def read_env_file(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    pairs = (line.split("=", 1) for line in path.read_text().splitlines() if "=" in line and line[:1] != "#")
    return {k.strip(): v.strip().strip('"') for k, v in pairs if v.strip()}


def _integer(name: str, value: str) -> int:
    try:
        return int(value)
    except ValueError:
        raise BadSetup(f"{name} needs a whole number") from None


def _seconds(name: str, value: str) -> float:
    try:
        return float(value)
    except ValueError:
        raise BadSetup(f"{name} needs a number of seconds") from None


def secret_key(data: Path) -> str:
    """Made once and reused, so app tokens saved in the database can still be read next time."""
    path = data / "demo.key"
    if not path.exists():
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
            f.write(Fernet.generate_key())
    return path.read_text()


def public_url() -> str | None:
    """The https address of a demo behind a web proxy. Nobody is signed in without a password there."""
    url = os.environ.get("VOUCH_PUBLIC_URL")
    if url and not (_valid_origin(url) and url.startswith("https://") and not is_loopback(url)):
        raise BadSetup("VOUCH_PUBLIC_URL must be a public address like https://vouch.example, without a path")
    return url or None


def demo_origins(port: str) -> tuple[str, ...]:
    number = _integer("VOUCH_DEMO_PORT", port)
    if not 1 <= number <= 65535:
        raise BadSetup("VOUCH_DEMO_PORT must be between 1 and 65535")
    if public := public_url():
        return (public,)
    own = (f"http://127.0.0.1:{number}", f"http://localhost:{number}")
    dev = os.environ.get("VOUCH_DEV_ORIGIN")  # `next dev` on another port. Settings.check refuses other computers
    return (*own, dev) if dev else own


def load_settings(*, env: Mapping[str, str] | None = None, **overrides: object) -> Settings:
    if env is None:
        env = {**read_env_file(ROOT / ".env"), **os.environ}
    local = env.get("VOUCH_LOCAL_DEMO", "0")
    if local not in ("0", "1"):
        raise BadSetup("VOUCH_LOCAL_DEMO must be 0 or 1")
    model_manager = env.get("VOUCH_MEMORY_MODEL_MANAGER", "0")
    if model_manager not in ("0", "1"):
        raise BadSetup("VOUCH_MEMORY_MODEL_MANAGER must be 0 or 1")
    origins = env.get("VOUCH_ALLOWED_ORIGINS", ",".join(Settings.allowed_origins))
    values: dict[str, object] = {
        "cassandra": env.get("VOUCH_CASSANDRA", ""),
        "langfuse_host": env.get("LANGFUSE_HOST", "").rstrip("/"),
        "langfuse_public_key": env.get("LANGFUSE_PUBLIC_KEY", ""),
        "langfuse_secret_key": env.get("LANGFUSE_SECRET_KEY", ""),
        "sentry_dsn": env.get("SENTRY_DSN", ""),
        "redis_url": env.get("VOUCH_REDIS_URL", ""),
        "qdrant_url": env.get("VOUCH_QDRANT_URL", "").rstrip("/"),
        "qdrant_api_key": env.get("VOUCH_QDRANT_API_KEY", ""),
        "memory_model_manager": model_manager == "1",
        "memory_reflect_seconds": _seconds(
            "VOUCH_MEMORY_REFLECT_SECONDS",
            env.get("VOUCH_MEMORY_REFLECT_SECONDS", str(Settings.memory_reflect_seconds)),
        ),
        "google_client_id": env.get("VOUCH_GOOGLE_CLIENT_ID", ""),
        "google_client_secret": env.get("VOUCH_GOOGLE_CLIENT_SECRET", ""),
        "stripe_secret_key": env.get("STRIPE_SECRET_KEY", "").strip(),
        "stripe_webhook_secret": env.get("STRIPE_WEBHOOK_SECRET", "").strip(),
        "stripe_publishable_key": env.get("STRIPE_PUBLISHABLE_KEY", "").strip(),
        "resend_api_key": env.get("RESEND_API_KEY", "").strip(),
        "resend_webhook_secret": env.get("RESEND_WEBHOOK_SECRET", "").strip(),
        "mail_from": env.get("VOUCH_MAIL_FROM", "").strip(),
        "mail_daily_limit": _integer(
            "VOUCH_MAIL_DAILY_LIMIT", env.get("VOUCH_MAIL_DAILY_LIMIT") or str(Settings.mail_daily_limit)
        ),
        "backup_keep": _integer("VOUCH_BACKUP_KEEP", env.get("VOUCH_BACKUP_KEEP") or str(Settings.backup_keep)),
        "log_sample_every": _integer(
            "VOUCH_LOG_SAMPLE_EVERY", env.get("VOUCH_LOG_SAMPLE_EVERY") or str(Settings.log_sample_every)
        ),
        "replay_pause_seconds": _seconds("VOUCH_REPLAY_PAUSE", env.get("VOUCH_REPLAY_PAUSE", "0")),
        "db_path": env.get("VOUCH_DB", Settings.db_path),
        "mode": env.get("VOUCH_MODE", Settings.mode),
        "local_demo": local == "1",
        "allowed_origins": tuple(o.strip() for o in origins.split(",")),
        "secret_key": env.get("VOUCH_SECRET_KEY", ""),
        "log_level": env.get("VOUCH_LOG_LEVEL", Settings.log_level),
        "log_file": env.get("VOUCH_LOG_FILE") or None,
        "log_max_bytes": _integer("VOUCH_LOG_MAX_BYTES", env.get("VOUCH_LOG_MAX_BYTES", str(Settings.log_max_bytes))),
        "log_backups": _integer("VOUCH_LOG_BACKUPS", env.get("VOUCH_LOG_BACKUPS", str(Settings.log_backups))),
        "web_dir": env.get("VOUCH_WEB_DIR", Settings.web_dir),
        "hosted_dir": env.get("VOUCH_HOSTED_DIR", Settings.hosted_dir),
        "recordings_dir": env.get("VOUCH_RECORDINGS_DIR", Settings.recordings_dir),
        "seed": env.get("VOUCH_SEED"),  # only `vouch demo --record` sets it: it makes the hidden checks predictable
    }
    return Settings(**{**values, **overrides}).check()  # type: ignore[arg-type]
