"""Shared-password access control for hosted deployments.

When APP_PASSWORD is set, POST /api/auth/login exchanges it for a signed,
expiring bearer token (HMAC-SHA256, standard library only) and every other
/api route requires that token. When it is empty the API stays open, which
keeps local development and the test-suite friction-free.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, status

from .config import settings

MAX_FAILURES = 10
FAILURE_WINDOW_SECONDS = 15 * 60
_failures: dict[str, deque[float]] = defaultdict(deque)


def _key() -> bytes:
    secret = settings.secret_key or f"outreachos:{settings.app_password}"
    return hashlib.sha256(secret.encode()).digest()


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _sign(payload: str) -> str:
    return _b64(hmac.new(_key(), payload.encode(), hashlib.sha256).digest())


def issue_token() -> tuple[str, int]:
    expires_at = int(time.time()) + settings.token_ttl_hours * 3600
    payload = _b64(json.dumps({"exp": expires_at}).encode())
    return f"{payload}.{_sign(payload)}", expires_at


def verify_token(token: str) -> bool:
    payload, _, signature = token.partition(".")
    if not payload or not signature or not hmac.compare_digest(signature, _sign(payload)):
        return False
    try:
        expires_at = json.loads(_unb64(payload))["exp"]
    except (ValueError, KeyError, TypeError):
        return False
    return isinstance(expires_at, int) and expires_at > time.time()


def password_matches(candidate: str) -> bool:
    return hmac.compare_digest(candidate.encode(), settings.app_password.encode())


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


def require_auth(request: Request) -> None:
    """FastAPI dependency guarding every /api router except /api/auth."""
    if not settings.auth_enabled:
        return
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not verify_token(token.strip()):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Please sign in",
            headers={"WWW-Authenticate": "Bearer"},
        )
