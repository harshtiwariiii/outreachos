import time

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import models
from ..core import auth
from ..core.config import settings
from ..db import get_db
from ..schemas.user import Me

router = APIRouter()


class LoginRequest(BaseModel):
    password: str = Field(min_length=1, max_length=200)
    # Empty = sign in with the shared access password (as admin)
    email: str | None = Field(default=None, max_length=254)


class LoginResponse(BaseModel):
    token: str
    expires_at: int
    user: Me


@router.get("/status")
def auth_status(db: Session = Depends(get_db)):
    """Public: tells the UI whether it needs to show the sign-in screen, and
    whether to ask for an email (team accounts exist)."""
    users = db.scalar(select(func.count()).select_from(models.User).where(models.User.active)) or 0
    return {"required": settings.auth_enabled, "user_accounts": users > 0}


def _fail(client: str, detail: str) -> HTTPException:
    auth.record_failure(client)
    time.sleep(0.5)  # slow down guessing
    return HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=detail)


@router.post("/login", response_model=LoginResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    email = (payload.email or "").strip().lower()
    if not settings.auth_enabled and not email:
        token, expires_at = auth.issue_token()
        return LoginResponse(token=token, expires_at=expires_at, user=Me(**auth.LOCAL_ADMIN.__dict__))
    client = auth.client_id(request)
    auth.check_rate_limit(client)

    if email:
        user = db.scalar(select(models.User).where(models.User.email == email))
        if user is None or not user.active or not auth.verify_password(payload.password, user.password_hash):
            raise _fail(client, "Wrong email or password")
        token, expires_at = auth.issue_token(user.id)
        return LoginResponse(
            token=token, expires_at=expires_at,
            user=Me(id=user.id, name=user.name, email=user.email, role=user.role),
        )

    if not auth.password_matches(payload.password):
        raise _fail(client, "Wrong password")
    token, expires_at = auth.issue_token()
    return LoginResponse(token=token, expires_at=expires_at, user=Me(**auth.LOCAL_ADMIN.__dict__))


@router.get("/me", response_model=Me)
def me(user: auth.CurrentUser = Depends(auth.require_auth)):
    return Me(id=user.id, name=user.name, email=user.email, role=user.role)
