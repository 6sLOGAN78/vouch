"""One error type and one safety net. Every failure leaves the server in the same safe format (RFC 9457)."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from vouch_server.platform import logs


class VouchError(Exception):
    """An expected failure. `code` is stable for programs; `title` and `detail` are written for people."""

    def __init__(self, status: int, code: str, title: str, detail: str = "") -> None:
        super().__init__(code)
        self.status, self.code, self.title, self.detail = status, code, title, detail


def not_found(what: str = "item") -> VouchError:
    return VouchError(404, "NOT_FOUND", f"We could not find that {what}", "It may not exist, or it is not yours.")


def shutting_down() -> VouchError:
    return VouchError(503, "SHUTTING_DOWN", "The server is stopping", "Try again shortly.")


def problem(
    request: Request,
    status: int,
    code: str,
    title: str,
    detail: str = "",
    *,
    checks: dict[str, bool] | None = None,
) -> JSONResponse:
    body: dict[str, object] = {
        "type": "/errors/" + code.lower().replace("_", "-"),
        "code": code,
        "title": title,
        "status": status,
        "detail": detail,
        "request_id": request.state.request_id,
    }
    if checks is not None:
        body.update(ok=False, checks=checks)
    headers = {}
    if status == 401:
        scheme = "Bearer"
        if code in ("NOT_SIGNED_IN", "INVALID_CREDENTIALS"):
            scheme = "Session"
        elif "x-vouch-signature" in request.headers:
            scheme = "Signature"
        headers["WWW-Authenticate"] = f'{scheme} realm="Vouch"'
    if status == 429:
        headers["Retry-After"] = "60" if code == "TOO_MANY_ATTEMPTS" else "1"
    if status == 503:
        headers["Retry-After"] = "1"
    return JSONResponse(body, status_code=status, media_type="application/problem+json", headers=headers)


async def handle(request: Request, exc: Exception) -> JSONResponse:
    if isinstance(exc, VouchError):
        logs.log("request_refused", "warning", code=exc.code, status=exc.status)
        return problem(request, exc.status, exc.code, exc.title, exc.detail)
    if isinstance(exc, RequestValidationError):
        # Extra field names, as well as their values, can be private.
        return problem(
            request, 422, "INVALID_INPUT", "Some details are missing or not valid", "Check the request fields."
        )
    if isinstance(exc, HTTPException):
        titles = {404: "We could not find that page", 405: "That action is not available here"}
        status = exc.status_code
        response = problem(request, status, f"HTTP_{status}", titles.get(status, "Request refused"))
        for name, value in (exc.headers or {}).items():
            if name.lower() in ("allow", "www-authenticate", "retry-after"):
                response.headers[name] = value
        return response
    logs.log("unexpected_error", "error", error_type=type(exc).__name__, where=logs.where(exc))
    if sentry := getattr(request.app.state, "sentry", None):
        from vouch_server.platform.sentry import report

        report(sentry, exc)
    return problem(request, 500, "INTERNAL", "Something went wrong on our side", "Try again.")


def install(app: FastAPI) -> None:
    for kind in (VouchError, RequestValidationError, HTTPException, Exception):
        app.add_exception_handler(kind, handle)
