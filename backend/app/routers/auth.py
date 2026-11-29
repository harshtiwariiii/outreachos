import time

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, Field

from ..core import auth
from ..core.config import settings

router = APIRouter()


class LoginRequest(BaseModel):
    password: str = Field(min_length=1, max_length=200)


class LoginResponse(BaseModel):
    token: str
    expires_at: int


@router.get("/status")
def auth_status():
    """Public: tells the UI whether it needs to show the sign-in screen."""
    return {"required": settings.auth_enabled}


@router.post("/login", response_model=LoginResponse)
def login(payload: LoginRequest, request: Request):
    if not settings.auth_enabled:
        token, expires_at = auth.issue_token()
        return LoginResponse(token=token, expires_at=expires_at)
    client = auth.client_id(request)
    auth.check_rate_limit(client)
    if not auth.password_matches(payload.password):
        auth.record_failure(client)
        time.sleep(0.5)  # slow down guessing
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Wrong password")
    token, expires_at = auth.issue_token()
    return LoginResponse(token=token, expires_at=expires_at)
