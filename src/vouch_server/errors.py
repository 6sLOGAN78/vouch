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


def problem(request: Request, status: int, code: str, title: str, detail: str = "") -> JSONResponse:
    body = {
        "type": "/errors/" + code.lower().replace("_", "-"),
        "code": code,
        "title": title,
        "status": status,
        "detail": detail,
        "request_id": getattr(request.state, "request_id", ""),
    }
    return JSONResponse(body, status_code=status, media_type="application/problem+json")


def install(app: FastAPI) -> None:
    @app.exception_handler(VouchError)
    async def expected(request: Request, e: VouchError) -> JSONResponse:
        logs.log("request_refused", level="warning", code=e.code, status=e.status)
        return problem(request, e.status, e.code, e.title, e.detail)

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, e: RequestValidationError) -> JSONResponse:
        fields = ", ".join(sorted({".".join(str(p) for p in err["loc"][1:]) or "body" for err in e.errors()}))
        return problem(request, 422, "INVALID_INPUT", "Some details are missing or not valid", f"Check: {fields}")

    @app.exception_handler(HTTPException)
    async def http(request: Request, e: HTTPException) -> JSONResponse:
        titles = {404: "We could not find that page", 405: "That action is not available here"}
        return problem(request, e.status_code, f"HTTP_{e.status_code}", titles.get(e.status_code, "Request refused"))

    @app.exception_handler(Exception)
    async def unexpected(request: Request, e: Exception) -> JSONResponse:
        logs.log("unexpected_error", level="error", error_type=type(e).__name__, where=logs.where(e))
        return problem(request, 500, "INTERNAL", "Something went wrong on our side", "Nothing was lost. Try again.")
