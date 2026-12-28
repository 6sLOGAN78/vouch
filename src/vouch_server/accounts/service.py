"""Password accounts and revocable, server-side sessions."""

import hashlib
import hmac
import re
import secrets
import threading
from dataclasses import dataclass
from ipaddress import ip_address
from sqlite3 import Connection
from weakref import WeakKeyDictionary

from argon2 import PasswordHasher, Type
from argon2.exceptions import VerificationError
from fastapi import Request, Response

from vouch_server.billing import service as billing
from vouch_server.core import events
from vouch_server.core.context import Context, get_context, new_id
from vouch_server.core.db import Database, insert, one
from vouch_server.core.errors import VouchError
from vouch_server.core.settings import SESSION_IDLE_SECONDS, SYSTEM_USER, is_loopback
from vouch_server.jobs.states import stop_flag
from vouch_server.mail import outbox
from vouch_server.platform import logs, metrics
from vouch_server.platform.notifications import notify

_COOKIE = "vouch_session"
_DEMO = "demo@example.com"
_DELETED_USER = "u_deleted"
_GUEST = "@guest.invalid"  # .invalid can never be a real address, so sign-up refuses it: those are ours
_ABSOLUTE = 86400
_HASHER = PasswordHasher(type=Type.ID, memory_cost=19456, time_cost=2, parallelism=1)
_DUMMY = _HASHER.hash(secrets.token_bytes())
_lock = threading.Lock()
_attempts: WeakKeyDictionary[Database, dict[str, list[float]]] = WeakKeyDictionary()
_fallback_key = secrets.token_bytes(32)


def address_of(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def source_hash(request: Request) -> str:
    """Keyed digest of the visitor's address, so limits share across guest sessions without storing raw IPs."""
    secret = get_context(request).settings.secret_key
    key = secret.encode() if secret else _fallback_key
    return hmac.digest(key, ("guest-source:" + address_of(request)).encode(), "sha256").hex()


@dataclass(frozen=True)
class User:
    id: str
    email: str
    role: str
    verified: bool
    owner: dict[str, object] | None = None
    guest: bool = False


def check_origin(request: Request) -> None:
    origins = request.headers.getlist("origin")
    if len(origins) != 1 or origins[0] not in get_context(request).settings.allowed_origins:
        raise VouchError(403, "BAD_ORIGIN", "Request refused", "Use the Vouch website and try again.")


def local_peer(request: Request) -> bool:
    if not request.client:
        return False
    try:
        return ip_address(request.client.host).is_loopback
    except ValueError:
        return False


def _local(request: Request) -> bool:
    return get_context(request).settings.local_demo and local_peer(request)


def secure_cookie(request: Request) -> bool:
    # Only the single-machine HTTP demo lacks TLS. Require both a local peer and local host.
    return not (_local(request) and request.url.scheme == "http" and is_loopback(str(request.url)))


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _user(c: Connection, user_id: str) -> User:
    user = one(c, "SELECT email,role,verified FROM users WHERE id=?", user_id)
    if not user:
        raise _unauthenticated()
    owner = one(c, "SELECT id,name,verified FROM owners WHERE user_id=?", user_id)
    if owner:
        owner["verified"] = bool(owner["verified"])
    return User(user_id, user["email"], user["role"], bool(user["verified"]), owner, user["email"].endswith(_GUEST))


def _unauthenticated() -> VouchError:
    return VouchError(401, "NOT_SIGNED_IN", "Please sign in", "Sign in to continue.")


def current_user(request: Request) -> User:
    ctx = get_context(request)
    token = request.cookies.get(_COOKIE)
    if not token:
        raise _unauthenticated()
    hashed = _digest(token)
    with ctx.db.tx() as c:
        now = ctx.now()
        session = one(c, "SELECT * FROM sessions WHERE token_hash=?", hashed)
        if session and session["expires_at"] > now and session["last_seen"] > now - SESSION_IDLE_SECONDS:
            user = _user(c, session["user_id"])
            if user.email == _DEMO and not _local(request):
                raise _unauthenticated()
            c.execute("UPDATE sessions SET last_seen=? WHERE token_hash=?", (now, hashed))
            return user
        c.execute("DELETE FROM sessions WHERE token_hash=?", (hashed,))
    raise _unauthenticated()


def require_admin(request: Request) -> User:
    user = current_user(request)
    if user.role != "admin":
        raise VouchError(403, "ADMIN_ONLY", "Only administrators can do that")
    return user


def _issue(c: Connection, request: Request, response: Response, user_id: str) -> User:
    now = float(get_context(request).now())
    user = _user(c, user_id)
    token = secrets.token_urlsafe(32)
    c.execute("DELETE FROM sessions WHERE token_hash=?", (_digest(request.cookies.get(_COOKIE, "")),))
    insert(
        c,
        "sessions",
        token_hash=_digest(token),
        user_id=user.id,
        created_at=now,
        expires_at=now + _ABSOLUTE,
        last_seen=now,
    )
    response.set_cookie(_COOKIE, token, httponly=True, secure=secure_cookie(request), samesite="lax", max_age=_ABSOLUTE)
    if user.email != _DEMO:  # a shared account has no owner to warn
        notify(c, now, user.id, "sign_in", "You signed in to Vouch.", "/", new_id("signin"))
    events.record(c, now, "SIGNED_IN", user.id)
    logs.log("signed_in", user_id=user.id)
    return user


def valid_email(email: str) -> bool:
    return bool(len(email) <= 254 and email.isprintable() and re.fullmatch(r"[^\s@]+@[^\s@.]+(?:\.[^\s@.]+)+", email))


def hash_password(password: str) -> str:
    if not 8 <= len(password) <= 256 or not password.strip():
        raise VouchError(422, "INVALID_ACCOUNT", "Check your email and use a password of 8 to 256 characters")
    return _HASHER.hash(password)


def signup(request: Request, response: Response, email: str, password: str) -> User:
    check_origin(request)
    email = email.strip().lower()
    _throttle(request, email)
    if not valid_email(email):
        raise VouchError(422, "INVALID_ACCOUNT", "Check your email and use a password of 8 to 256 characters")
    hashed = hash_password(password)
    ctx = get_context(request)
    with ctx.db.tx() as c:
        if email == _DEMO or email.endswith(".invalid") or one(c, "SELECT id FROM users WHERE email=?", email):
            raise VouchError(409, "ACCOUNT_EXISTS", "Try signing in or use another email")
        user_id = new_id("usr")
        insert(c, "users", id=user_id, email=email, password_hash=hashed, created_at=ctx.now())
        outbox.queue(c, ctx, user_id, "confirm")
        return _issue(c, request, response, user_id)


def google_signin(request: Request, response: Response, subject: str, email: str, verified: bool) -> User:
    """Bind one Google subject to one verified account, in the session transaction."""
    email = email.strip().lower()
    if verified is not True or not valid_email(email) or email == _DEMO or email.endswith(".invalid"):
        raise VouchError(403, "GOOGLE_EMAIL_UNVERIFIED", "Use a verified Google email address")
    ctx = get_context(request)
    subject_hash = _digest(subject)
    with ctx.db.tx() as c:
        local = one(c, "SELECT id, verified FROM users WHERE email=?", email)
        if local and not local["verified"]:
            raise VouchError(
                409,
                "ACCOUNT_UNVERIFIED",
                "The existing Vouch email is unverified",
                "Sign in with your password. Google sign-in cannot link this account.",
            )
        linked = one(c, "SELECT user_id FROM google_accounts WHERE subject_hash=?", subject_hash)
        if linked:
            if not local or linked["user_id"] != local["id"]:
                raise VouchError(409, "GOOGLE_MISMATCH", "This Google identity belongs to a different account")
            return _issue(c, request, response, local["id"])
        if local:
            user_id = local["id"]
            if one(c, "SELECT 1 FROM google_accounts WHERE user_id=?", user_id):
                raise VouchError(409, "GOOGLE_MISMATCH", "This account already has a different Google sign-in")
        else:
            user_id = new_id("usr")
            insert(c, "users", id=user_id, email=email, verified=1, created_at=ctx.now())
        insert(c, "google_accounts", subject_hash=subject_hash, user_id=user_id)
        events.record(c, ctx.now(), "GOOGLE_LINKED", user_id)
        return _issue(c, request, response, user_id)


def demo(request: Request, response: Response) -> User:
    check_origin(request)
    if not _local(request):
        raise VouchError(403, "DEMO_DISABLED", "Demo sign-in is only available locally")
    ctx = get_context(request)
    with ctx.db.tx() as c:
        row = one(c, "SELECT id,role,password_hash FROM users WHERE email=?", _DEMO)
        if row and (row["role"] != "admin" or row["password_hash"]):
            raise VouchError(409, "DEMO_UNAVAILABLE", "Demo account unavailable")
        user_id = row["id"] if row else new_id("usr")
        if not row:
            insert(c, "users", id=user_id, email=_DEMO, role="admin", verified=1, created_at=ctx.now())
        return _issue(c, request, response, user_id)


def guest(request: Request, response: Response) -> User:
    """A private account for one visitor, without an email or password.

    It is never verified: only verified people raise an agent's trust, or anyone could make a hundred
    guests and buy a reputation. It is never an admin either, so one visitor cannot stop the site for the rest.
    """
    check_origin(request)
    address = address_of(request)
    rate_limit(request, ("guest:" + address,), 30)
    ctx = get_context(request)
    with ctx.db.tx() as c:
        number = 100_000 + secrets.randbelow(900_000)
        while one(c, "SELECT 1 AS x FROM users WHERE email=?", f"guest-{number}{_GUEST}"):
            number = 100_000 + secrets.randbelow(900_000)
        user_id = new_id("usr")
        insert(
            c,
            "users",
            id=user_id,
            email=f"guest-{number}{_GUEST}",
            name=f"Guest {number}",
            created_at=ctx.now(),
        )
        insert(c, "guest_sources", user_id=user_id, source_hash=source_hash(request))
        billing.ensure_guest_trial(c, float(ctx.now()), user_id)
        return _issue(c, request, response, user_id)


def _throttle(request: Request, email: str) -> None:
    address = request.client.host if request.client else "unknown"
    rate_limit(request, (_digest(email), "ip:" + address), 5)


def rate_limit(request: Request, keys: tuple[str, ...], per_minute: int) -> None:
    ctx = get_context(request)
    now = ctx.now()
    if ctx.shared and ctx.shared.refused(keys, per_minute, now):
        raise VouchError(429, "TOO_MANY_ATTEMPTS", "Too many attempts", "Try again in a minute.")
    # Mirror allowed requests here so an outage does not reset this process's budget.
    with _lock:
        attempts = _attempts.setdefault(ctx.db, {})
        for key, times in list(attempts.items()):
            if times[-1] <= now - 60:
                del attempts[key]
        for key in keys:
            attempts[key] = [t for t in attempts.get(key, []) if t > now - 60]
        if any(len(attempts[k]) >= per_minute for k in keys):
            for key in keys:
                if not attempts[key]:
                    del attempts[key]
            raise VouchError(429, "TOO_MANY_ATTEMPTS", "Too many attempts", "Try again in a minute.")
        for key in keys:
            attempts[key].append(now)


def signin(request: Request, response: Response, email: str, password: str) -> User:
    check_origin(request)
    email = email.strip().lower()
    _throttle(request, email)
    ctx = get_context(request)
    with ctx.db.tx() as c:
        row = one(c, "SELECT id,password_hash FROM users WHERE email=?", email)
    hashed = row["password_hash"] if row else ""
    try:
        valid: bool = _HASHER.verify(hashed or _DUMMY, password)
    except VerificationError:
        valid = False
    if not row or not hashed or not valid:
        metrics.count("sign_in_failures")
        logs.log("sign_in_failed", "warning")
        raise VouchError(401, "INVALID_CREDENTIALS", "Invalid email or password")
    with ctx.db.tx() as c:
        # A reset may have revoked this password while Argon2 was running.
        if not one(c, "SELECT 1 FROM users WHERE id=? AND password_hash=?", row["id"], hashed):
            raise VouchError(401, "INVALID_CREDENTIALS", "Invalid email or password")
        return _issue(c, request, response, row["id"])


def signout(request: Request, response: Response) -> None:
    check_origin(request)
    ctx = get_context(request)
    with ctx.db.tx() as c:
        hashed = _digest(request.cookies.get(_COOKIE, ""))
        c.execute("DELETE FROM sessions WHERE token_hash=?", (hashed,))
    response.delete_cookie(_COOKIE, httponly=True, samesite="lax", secure=secure_cookie(request))
    logs.log("signed_out")


def delete_user_in_tx(c: Connection, ctx: Context, user_id: str) -> None:
    """Delete an account and clear its person memory, credits, billing records, prepared orders, and schedules."""
    from vouch_server.jobs import seats

    row = one(c, "SELECT id, email FROM users WHERE id=?", user_id)
    if row is None:
        return
    if user_id in (SYSTEM_USER, _DELETED_USER) or row["email"] == _DEMO:
        raise VouchError(403, "NOT_ALLOWED", "This account cannot be deleted")
    now = float(ctx.now())
    # Stop open jobs (releasing credit holds), revoke approvals, cancel prepared orders & schedules, stop own agents.
    seats.stop_everything(c, ctx, user_id, user_id)
    if ctx.memory is not None:
        ctx.memory.forget_user_in_tx(c, user_id)
    else:
        c.execute("DELETE FROM memory_items WHERE scope='person' AND user_id=?", (user_id,))
        c.execute("DELETE FROM memory_recalls WHERE user_id=?", (user_id,))
    if one(c, "SELECT 1 AS x FROM jobs WHERE requester_id=?", user_id):
        if one(c, "SELECT 1 AS x FROM users WHERE id=?", _DELETED_USER) is None:
            insert(c, "users", id=_DELETED_USER, email="deleted@vouch.invalid", verified=0, created_at=now)
        c.execute("UPDATE jobs SET requester_id=? WHERE requester_id=?", (_DELETED_USER, user_id))
    c.execute("UPDATE owners SET user_id=NULL, status='suspended' WHERE user_id=?", (user_id,))
    c.execute("UPDATE skill_packs SET added_by=NULL WHERE added_by=?", (user_id,))
    c.execute("DELETE FROM flags WHERE name=?", (stop_flag(user_id),))
    c.execute("DELETE FROM users WHERE id=?", (user_id,))
    events.record(c, now, "ACCOUNT_DELETED", "Vouch")
    logs.log("account_deleted")


def delete_account(request: Request, response: Response, user: User) -> None:
    check_origin(request)
    ctx = get_context(request)
    if user.id in (SYSTEM_USER, _DELETED_USER) or user.email == _DEMO:
        raise VouchError(403, "NOT_ALLOWED", "This account cannot be deleted")
    with ctx.db.tx() as c:
        acct = one(c, "SELECT stripe_subscription_id FROM billing_accounts WHERE user_id=?", user.id)
        sub_id = str(acct["stripe_subscription_id"]) if acct and acct["stripe_subscription_id"] else ""
    if sub_id:
        billing._cancel_stripe_subscription(ctx.settings, sub_id)
    with ctx.db.tx() as c:
        delete_user_in_tx(c, ctx, user.id)
    response.delete_cookie(_COOKIE, httponly=True, samesite="lax", secure=secure_cookie(request))
