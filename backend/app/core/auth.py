"""Access control for hosted deployments.

Two ways to sign in, both exchanged for a signed, expiring bearer token
(HMAC-SHA256, standard library only):

* the shared APP_PASSWORD, which signs you in as an admin, and
* a personal team account (email + password), created by an admin.

When APP_PASSWORD is empty the API stays open (local development and the test
suite); every request then acts as a local admin.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from collections import defaultdict, deque
from dataclasses import dataclass

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from ..db import get_db
from .config import settings

MAX_FAILURES = 10
FAILURE_WINDOW_SECONDS = 15 * 60
_failures: dict[str, deque[float]] = defaultdict(deque)

ROLES = ("admin", "rep")


@dataclass(frozen=True)
class CurrentUser:
    id: int | None  # None = shared-password admin or open local mode
    name: str
    role: str
    email: str | None = None

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"


LOCAL_ADMIN = CurrentUser(id=None, name="Admin", role="admin")


# ---------------------------------------------------------------- passwords
_SCRYPT = {"n": 2**14, "r": 8, "p": 1}


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, dklen=32, **_SCRYPT)
    return f"scrypt${_SCRYPT['n']}${_SCRYPT['r']}${_SCRYPT['p']}${_b64(salt)}${_b64(digest)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, n, r, p, salt, digest = stored.split("$")
        if scheme != "scrypt":
            return False
        candidate = hashlib.scrypt(
            password.encode(), salt=_unb64(salt), dklen=32, n=int(n), r=int(r), p=int(p)
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(candidate, _unb64(digest))


# ---------------------------------------------------------------- tokens
def _key() -> bytes:
    secret = settings.secret_key or f"outreachos:{settings.app_password}"
    return hashlib.sha256(secret.encode()).digest()


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _sign(payload: str) -> str:
    return _b64(hmac.new(_key(), payload.encode(), hashlib.sha256).digest())


def issue_token(user_id: int | None = None) -> tuple[str, int]:
    expires_at = int(time.time()) + settings.token_ttl_hours * 3600
    claims: dict = {"exp": expires_at}
    if user_id is not None:
        claims["uid"] = user_id
    payload = _b64(json.dumps(claims).encode())
    return f"{payload}.{_sign(payload)}", expires_at


def read_token(token: str) -> dict | None:
    """The token's claims if the signature is valid and it has not expired."""
    payload, _, signature = token.partition(".")
    if not payload or not signature or not hmac.compare_digest(signature, _sign(payload)):
        return None
    try:
        claims = json.loads(_unb64(payload))
        expires_at = claims["exp"]
    except (ValueError, KeyError, TypeError):
        return None
    if not isinstance(expires_at, int) or expires_at <= time.time():
        return None
    return claims


def verify_token(token: str) -> bool:
    return read_token(token) is not None


def password_matches(candidate: str) -> bool:
    return hmac.compare_digest(candidate.encode(), settings.app_password.encode())


# ---------------------------------------------------------------- rate limiting
def client_id(request: Request) -> str:
    # Behind a hosting proxy (Render) the real client IP is the entry the proxy
    # appended last; earlier entries are client-supplied and can be forged.
    forwarded = [p.strip() for p in request.headers.get("x-forwarded-for", "").split(",") if p.strip()]
    if forwarded:
        return forwarded[-1]
    return request.client.host if request.client else "unknown"


def check_rate_limit(client: str) -> None:
    attempts = _failures[client]
    cutoff = time.time() - FAILURE_WINDOW_SECONDS
    while attempts and attempts[0] < cutoff:
        attempts.popleft()
    if len(attempts) >= MAX_FAILURES:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed attempts. Try again in a few minutes.",
        )


def record_failure(client: str) -> None:
    _failures[client].append(time.time())


# ---------------------------------------------------------------- dependencies
def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Please sign in",
        headers={"WWW-Authenticate": "Bearer"},
    )


def user_from_claims(db: Session, claims: dict) -> CurrentUser | None:
    from .. import models  # local import: models imports db, which imports config

    uid = claims.get("uid")
    if uid is None:
        return LOCAL_ADMIN
    user = db.get(models.User, uid)
    if user is None or not user.active:
        return None
    return CurrentUser(id=user.id, name=user.name, role=user.role, email=user.email)


def require_auth(request: Request, db: Session = Depends(get_db)) -> CurrentUser:
    """FastAPI dependency guarding every /api router except /api/auth."""
    if not settings.auth_enabled:
        request.state.user = LOCAL_ADMIN
        return LOCAL_ADMIN
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    claims = read_token(token.strip()) if scheme.lower() == "bearer" else None
    user = user_from_claims(db, claims) if claims else None
    if user is None:
        raise _unauthorized()
    request.state.user = user
    return user


def current_user(user: CurrentUser = Depends(require_auth)) -> CurrentUser:
    """The signed-in user. FastAPI caches require_auth per request, so using this
    next to the router-level guard does not check the token twice."""
    return user


def require_admin(user: CurrentUser = Depends(require_auth)) -> CurrentUser:
    if not user.is_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admins only")
    return user
