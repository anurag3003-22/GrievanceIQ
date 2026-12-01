"""Optional JWT login and identity endpoints.

The public demo does not use these routes: authentication is disabled unless
``AUTH_ENABLED=true`` and a secret plus at least one account are configured.
Tokens are short-lived and carry a role used by the write-auth middleware.
"""

import logging
from typing import Dict

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from app.config import settings
from app.security import (
    TokenExpired,
    TokenInvalid,
    authenticate_user,
    create_access_token,
    decode_access_token,
)

logger = logging.getLogger("grievanceiq.auth")

router = APIRouter(prefix="/api/auth", tags=["authentication"])


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=64)
    password: str = Field(..., min_length=1, max_length=256)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"  # noqa: S105 - OAuth2 token type, not a credential
    expires_in: int
    role: str
    subject: str


def _client(request: Request) -> str:
    return request.client.host if request.client else "unknown"


@router.post("/token", response_model=TokenResponse)
def issue_token(payload: LoginRequest, request: Request) -> TokenResponse:
    """Exchange a username and password for a short-lived bearer token."""
    if not settings.auth_ready:
        raise HTTPException(
            status_code=503,
            detail="Authentication is not enabled on this deployment.",
        )

    user = authenticate_user(settings.auth_users_map, payload.username, payload.password)
    if user is None:
        logger.warning("login failed client=%s", _client(request))
        raise HTTPException(
            status_code=401,
            detail="Invalid username or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token, expires_in = create_access_token(
        user.username,
        user.role,
        settings.jwt_secret,
        minutes=settings.access_token_minutes,
    )
    logger.info("login succeeded subject=%s role=%s client=%s", user.username, user.role, _client(request))
    return TokenResponse(
        access_token=token,
        expires_in=expires_in,
        role=user.role,
        subject=user.username,
    )


def get_current_user(request: Request) -> Dict[str, object]:
    """FastAPI dependency that returns the verified token claims."""
    if not settings.auth_ready:
        raise HTTPException(
            status_code=401,
            detail="Authentication is not enabled on this deployment.",
        )

    authorization = request.headers.get("authorization", "")
    if not authorization.lower().startswith("bearer "):
        raise HTTPException(
            status_code=401,
            detail="Missing bearer token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        claims = decode_access_token(authorization[7:].strip(), settings.jwt_secret)
    except TokenExpired:
        raise HTTPException(
            status_code=401,
            detail="Access token has expired.",
            headers={"WWW-Authenticate": 'Bearer error="invalid_token"'},
        ) from None
    except TokenInvalid:
        raise HTTPException(
            status_code=401,
            detail="Access token is invalid.",
            headers={"WWW-Authenticate": 'Bearer error="invalid_token"'},
        ) from None

    return {
        "username": claims.get("sub"),
        "role": claims.get("role"),
        "expires_at": claims.get("exp"),
    }


@router.get("/me")
def read_current_user(current_user: Dict[str, object] = Depends(get_current_user)) -> Dict[str, object]:
    """Return the identity and role encoded in the caller's bearer token."""
    return current_user
