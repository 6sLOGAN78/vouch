"""An isolated, explicit Sentry client. Never give the SDK an exception or a request."""

from importlib import import_module
from typing import Any
from urllib.parse import urlsplit

from vouch_server.core.settings import BadSetup, is_loopback
from vouch_server.platform import logs

_CATEGORIES = (ValueError, LookupError, TimeoutError, OSError, TypeError, RuntimeError)


def scrub(event: dict[str, Any], hint: object) -> dict[str, Any]:
    # Reconstruct the entire event after SDK enrichment, including any inherited scope.
    category = event.get("tags", {}).get("category")
    if category not in {cls.__name__ for cls in _CATEGORIES}:
        category = "Exception"
    return {
        "event_id": event["event_id"],
        "timestamp": event["timestamp"],
        "platform": "python",
        "level": "error",
        "message": f"Unexpected server error ({category})",
    }


def client(dsn: str) -> Any:
    try:
        sdk = import_module("sentry_sdk")
    except ImportError:
        raise BadSetup("SENTRY_DSN needs the sentry extra") from None
    try:
        url = urlsplit(dsn)
        if not url.username or not (url.scheme == "https" or (url.scheme == "http" and is_loopback(dsn))):
            raise ValueError
        return sdk.Client(
            dsn=dsn,
            default_integrations=False,
            auto_enabling_integrations=False,
            data_collection={"user_info": False, "http_bodies": []},
            auto_session_tracking=False,
            send_client_reports=False,
            before_send=scrub,
            include_local_variables=False,
        )
    except Exception:
        raise BadSetup("SENTRY_DSN needs a valid HTTPS DSN, or HTTP on this computer") from None


def report(sentry: Any, exc: Exception) -> None:
    category = next((cls.__name__ for cls in _CATEGORIES if isinstance(exc, cls)), "Exception")
    try:
        sentry.capture_event({"level": "error", "tags": {"category": category}})
    except Exception:
        logs.log("error_report_failed", "warning")
