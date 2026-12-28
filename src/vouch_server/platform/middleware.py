"""One bounded buffer before routing, even if the endpoint never reads its body."""

from time import perf_counter

from fastapi import FastAPI, Request
from starlette.datastructures import MutableHeaders
from starlette.middleware.gzip import DEFAULT_EXCLUDED_CONTENT_TYPES, GZipMiddleware
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from vouch_server.accounts import service as accounts
from vouch_server.core import errors
from vouch_server.core.context import get_context, new_id
from vouch_server.core.settings import SLOW_REQUEST_MS
from vouch_server.platform import logs, metrics

# Static Next exports embed hydration data and bootstrap scripts, and use inline styles.
# The files are immutable at request time, so there is no per-response nonce.
_CSP = (
    "default-src 'self'; script-src 'self' 'unsafe-inline' 'wasm-unsafe-eval'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob:; font-src 'self' data:; object-src 'none'; base-uri 'none'; "
    "form-action 'self'; frame-ancestors 'none'"
)


def _access(request: Request, status: int, elapsed: float) -> None:
    route = getattr(request.scope.get("route"), "path", None) or request.scope.get("vouch.route", "unmatched")
    method = request.method
    if method not in ("GET", "HEAD", "POST", "PUT", "DELETE", "PATCH", "OPTIONS", "TRACE", "CONNECT"):
        method = "OTHER"
    level = "info"
    if route in ("/healthz", "/readyz"):
        level = "debug"
    elif status >= 500:
        level = "error"
    elif elapsed > SLOW_REQUEST_MS:
        level = "warning"
    for key in ("job_id", "agent_id"):
        if key in request.path_params:
            logs.bind(**{key: request.path_params[key]})
    metrics.request(route, status, elapsed)
    logs.log("http_request", level, method=method, route=route, status=status, duration_ms=round(elapsed, 2))


def _headers(request: Request, message: Message) -> None:
    headers = MutableHeaders(scope=message)
    headers["X-Request-ID"] = request.state.request_id
    headers["Content-Security-Policy"] = _CSP
    headers["X-Content-Type-Options"] = "nosniff"
    headers["X-Frame-Options"] = "DENY"
    headers["Referrer-Policy"] = "no-referrer"
    headers["Permissions-Policy"] = "camera=(), microphone=(self), geolocation=()"
    if accounts.secure_cookie(request):
        headers["Strict-Transport-Security"] = "max-age=31536000"
    path = request.scope["path"]
    if path.startswith("/v1/") or path in ("/v1", "/metrics", "/readyz", "/healthz"):
        headers["Cache-Control"] = "no-store"
    elif headers.get("content-type", "").startswith("text/html"):
        headers["Cache-Control"] = "no-cache"
    elif path.startswith("/_next/static/") and message["status"] in (200, 206, 304) and ".." not in path.split("/"):
        headers["Cache-Control"] = "public, max-age=31536000, immutable"
    elif request.scope.get("vouch.route"):
        headers["Cache-Control"] = "no-cache"


class Middleware:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request = Request(scope)
        ctx = get_context(request)
        ids = request.headers.getlist("x-request-id")
        request_id = ids[0] if len(ids) == 1 and logs.safe_request_id(ids[0]) else new_id("req")
        request.state.request_id = request_id
        token = logs.start_request(request_id)
        clock = metrics.clock.set(ctx.now)
        start = perf_counter()
        status = 0

        async def respond(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                _headers(request, message)
                status = message["status"]
            await send(message)

        try:
            if ctx.shutting_down and request.method == "POST" and scope["path"] == "/v1/jobs/claim":
                scope["vouch.route"] = "/v1/jobs/claim"
                raise errors.shutting_down()
            await self.dispatch(request, receive, respond, ctx.settings.job.max_body_bytes)
        except Exception as exc:
            # Starlette's outer server error handler would bypass the response headers
            # and re-raise the original exception to the server's unfiltered logger.
            if not status:
                response = await errors.handle(request, exc)
                await response(scope, receive, respond)
            else:
                logs.log("response_interrupted", "error", where=logs.where(exc))
                raise
        finally:
            elapsed = (perf_counter() - start) * 1000
            _access(request, status or 499, elapsed)
            metrics.clock.reset(clock)
            logs.reset(token)

    async def dispatch(self, request: Request, receive: Receive, send: Send, limit: int) -> None:
        length = request.headers.get("content-length", "0")
        if not length.isdecimal() or len(length) > 20:
            await errors.problem(request, 400, "INVALID_LENGTH", "Invalid request length")(request.scope, receive, send)
            return
        body = bytearray()
        too_large = int(length) > limit
        if not too_large:
            while True:
                part = await receive()
                if part["type"] == "http.disconnect":
                    return
                chunk = part.get("body", b"")
                if len(body) + len(chunk) > limit:
                    too_large = True
                    break
                body.extend(chunk)
                if not part.get("more_body", False):
                    break
        if too_large:
            response = errors.problem(
                request,
                413,
                "BODY_TOO_LARGE",
                "The request is too large",
                "Reduce the request size and try again.",
            )
            await response(request.scope, receive, send)
            return

        delivered = False

        async def buffered() -> Message:
            nonlocal delivered
            if delivered:
                return await receive()
            delivered = True
            return {"type": "http.request", "body": bytes(body), "more_body": False}

        await self.app(request.scope, buffered, send)


def install(app: FastAPI) -> None:
    app.add_middleware(
        GZipMiddleware,
        minimum_size=1025,
        compresslevel=5,
        exclude_content_types=(*DEFAULT_EXCLUDED_CONTENT_TYPES, "application/octet-stream"),
    )
    app.add_middleware(Middleware)
