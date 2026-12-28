"""Google OIDC for browser sign-in. No provider tokens survive the callback."""

import base64
import hashlib
import re
import secrets
from importlib import import_module
from typing import Any
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse

from vouch_server.accounts import service as accounts
from vouch_server.core.context import get_context
from vouch_server.core.db import insert, one
from vouch_server.core.errors import VouchError
from vouch_server.core.settings import BadSetup, Settings
from vouch_server.platform import logs, metrics

router = APIRouter(prefix="/v1/auth/google")
_AUTH = "https://accounts.google.com/o/oauth2/v2/auth"
_EXCHANGE_URL = "https://oauth2.googleapis.com/token"
_JWKS = "https://www.googleapis.com/oauth2/v3/certs"
_CALLBACK = "/v1/auth/google/callback"
_TTL = 300


def require_extra() -> Any:
    try:
        return import_module("jwt")
    except ImportError:
        raise BadSetup("Google sign-in needs the google extra") from None


def _redirect(request: Request) -> str:
    origin = get_context(request).settings.allowed_origins[0]
    if f"{request.url.scheme}://{request.headers.get('host')}" != origin:
        raise VouchError(403, "BAD_ORIGIN", "Use the configured Vouch address for Google sign-in")
    return origin + _CALLBACK


def _cookie(request: Request) -> str:
    return "__Host-vouch_google" if accounts.secure_cookie(request) else "vouch_google"


@router.get("/start")
def start(request: Request) -> RedirectResponse:
    ctx = get_context(request)
    redirect = _redirect(request)
    if "origin" in request.headers or request.headers.get("sec-fetch-site") == "cross-site":
        accounts.check_origin(request)
    address = request.client.host if request.client else "unknown"
    accounts.rate_limit(request, ("google:" + address,), 5)
    state, nonce, verifier = (secrets.token_urlsafe(32) for _ in range(3))
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    with ctx.db.tx() as c:
        insert(
            c,
            "google_flows",
            state_hash=accounts._digest(state),
            verifier_hash=accounts._digest(verifier),
            nonce_hash=accounts._digest(nonce),
            expires_at=ctx.now() + _TTL,
        )
    query = urlencode(
        dict(
            client_id=ctx.settings.google_client_id,
            redirect_uri=redirect,
            response_type="code",
            scope="openid email profile",
            state=state,
            nonce=nonce,
            code_challenge=challenge,
            code_challenge_method="S256",
        )
    )
    response = RedirectResponse(f"{_AUTH}?{query}", status_code=302)
    response.set_cookie(
        _cookie(request), verifier, httponly=True, secure=accounts.secure_cookie(request), samesite="lax", max_age=_TTL
    )
    return response


def _exchange(settings: Settings, code: str, verifier: str, redirect: str, nonce_hash: str) -> dict[str, Any]:
    jwt = require_extra()
    with httpx.Client(timeout=5, trust_env=False, follow_redirects=False) as http:
        response = http.post(
            _EXCHANGE_URL,
            data=dict(
                grant_type="authorization_code",
                code=code,
                code_verifier=verifier,
                redirect_uri=redirect,
                client_id=settings.google_client_id,
                client_secret=settings.google_client_secret,
            ),
        )
        if response.status_code >= 500:
            raise VouchError(503, "GOOGLE_UNAVAILABLE", "Google sign-in is unavailable", "Try again later.")
        response.raise_for_status()
        token = response.json()["id_token"]
        header = jwt.get_unverified_header(token)
        if header.get("alg") != "RS256" or not isinstance(header.get("kid"), str) or not header["kid"]:
            raise ValueError
        # Only the fixed Google key endpoint is trusted, never a URL supplied by a token.
        keys = http.get(_JWKS).raise_for_status().json()["keys"]
    key = next(
        k
        for k in keys
        if k["kid"] == header["kid"]
        and k["kty"] == "RSA"
        and k.get("use", "sig") == "sig"
        and k.get("alg", "RS256") == "RS256"
    )
    claims: dict[str, Any] = jwt.decode(
        token,
        jwt.PyJWK.from_dict(key, algorithm="RS256").key,
        algorithms=["RS256"],
        audience=settings.google_client_id,
        issuer=["https://accounts.google.com", "accounts.google.com"],
        options={"require": ["iss", "aud", "exp", "iat", "sub", "nonce", "email"], "strict_aud": True},
    )
    if (
        claims.get("azp", settings.google_client_id) != settings.google_client_id
        or not isinstance(claims["sub"], str)
        or not 1 <= len(claims["sub"].strip()) <= 255
        or not isinstance(claims["email"], str)
        or not isinstance(claims["nonce"], str)
        or not secrets.compare_digest(accounts._digest(claims["nonce"]), nonce_hash)
    ):
        raise ValueError
    return claims


def _owns_email(claims: dict[str, Any]) -> bool:
    """Google proves who owns an address only for Gmail and for Workspace domains it hosts."""
    hosted = isinstance(claims.get("hd"), str) and bool(claims["hd"].strip())
    return claims.get("email_verified") is True and (claims["email"].strip().lower().endswith("@gmail.com") or hosted)


def _complete(request: Request) -> RedirectResponse:
    ctx = get_context(request)
    redirect = _redirect(request)
    params = request.query_params
    verifier = request.cookies.get(_cookie(request), "")
    state = params.get("state", "")
    invalid = VouchError(400, "GOOGLE_STATE", "This sign-in has expired or is invalid", "Start Google sign-in again.")
    if (
        len(params.getlist("state")) != 1
        or not re.fullmatch(r"[A-Za-z0-9_-]{43}", state)
        or not re.fullmatch(r"[A-Za-z0-9_-]{43}", verifier)
    ):
        raise invalid
    # Consume once, even if Google refuses the code. No database lock across external calls.
    with ctx.db.tx() as c:
        flow = one(
            c,
            """DELETE FROM google_flows WHERE state_hash=? AND verifier_hash=?
                          RETURNING nonce_hash,expires_at""",
            accounts._digest(state),
            accounts._digest(verifier),
        )
    if not flow or flow["expires_at"] <= ctx.now():
        raise invalid
    code = params.get("code", "")
    if "error" in params or len(params.getlist("code")) != 1 or not 0 < len(code) <= 2048:
        raise VouchError(400, "GOOGLE_CANCELLED", "Google sign-in did not finish", "Start again.")
    try:
        claims = _exchange(ctx.settings, code, verifier, redirect, flow["nonce_hash"])
    except VouchError:
        raise
    except httpx.TransportError:
        raise VouchError(503, "GOOGLE_UNAVAILABLE", "Google sign-in is unavailable", "Try again later.") from None
    except Exception:
        # Provider errors can include the entire code, token or address.
        raise VouchError(401, "GOOGLE_INVALID", "Google could not confirm this sign-in", "Start again.") from None
    response = RedirectResponse("/", status_code=303)
    response.delete_cookie(_cookie(request), secure=accounts.secure_cookie(request), httponly=True, samesite="lax")
    accounts.google_signin(request, response, claims["sub"], claims["email"], _owns_email(claims))
    return response


@router.get("/callback")
def callback(request: Request) -> RedirectResponse:
    try:
        return _complete(request)
    except VouchError:
        metrics.count("sign_in_failures")
        logs.log("google_sign_in_failed", "warning")
        raise
