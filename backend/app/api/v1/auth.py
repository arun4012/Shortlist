import hmac
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel, Field

from app.core.auth import create_access_token, verify_access_token, verify_password
from app.core.config import Settings, get_settings

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=256)


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    username: str


class AuthStatusResponse(BaseModel):
    auth_enabled: bool
    authenticated: bool
    username: Optional[str] = None


def _ensure_auth_configured(settings: Settings) -> None:
    if not settings.auth_password_hash or not settings.auth_secret_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication is enabled but AUTH_PASSWORD_HASH or AUTH_SECRET_KEY is missing.",
        )


def _extract_bearer_token(authorization: Optional[str]) -> Optional[str]:
    if not authorization:
        return None
    parts = authorization.strip().split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    return parts[1].strip() or None


def require_auth(
    authorization: Optional[str] = Header(default=None),
    settings: Settings = Depends(get_settings),
) -> str:
    """Protect routes when AUTH_ENABLED=true; no-op when disabled for local dev."""
    if not settings.auth_enabled:
        return settings.auth_username

    _ensure_auth_configured(settings)
    token = _extract_bearer_token(authorization)
    if token is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    username = verify_access_token(token=token, secret_key=settings.auth_secret_key)
    if username is None or not hmac.compare_digest(username, settings.auth_username):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return username


@router.post("/login", response_model=LoginResponse)
def login(
    payload: LoginRequest,
    settings: Settings = Depends(get_settings),
) -> LoginResponse:
    if not settings.auth_enabled:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Authentication is disabled.",
        )
    _ensure_auth_configured(settings)

    username_ok = hmac.compare_digest(payload.username.strip(), settings.auth_username)
    password_ok = verify_password(payload.password, settings.auth_password_hash)
    if not (username_ok and password_ok):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token, expires_in = create_access_token(
        username=settings.auth_username,
        secret_key=settings.auth_secret_key,
        ttl_hours=settings.auth_token_ttl_hours,
    )
    return LoginResponse(
        access_token=token,
        expires_in=expires_in,
        username=settings.auth_username,
    )


@router.get("/me", response_model=AuthStatusResponse)
def auth_status(
    authorization: Optional[str] = Header(default=None),
    settings: Settings = Depends(get_settings),
) -> AuthStatusResponse:
    if not settings.auth_enabled:
        return AuthStatusResponse(
            auth_enabled=False,
            authenticated=True,
            username="local",
        )
    if not settings.auth_password_hash or not settings.auth_secret_key:
        return AuthStatusResponse(
            auth_enabled=True,
            authenticated=False,
            username=None,
        )
    token = _extract_bearer_token(authorization)
    if token is None:
        return AuthStatusResponse(auth_enabled=True, authenticated=False, username=None)
    username = verify_access_token(token=token, secret_key=settings.auth_secret_key)
    if username is None or not hmac.compare_digest(username, settings.auth_username):
        return AuthStatusResponse(auth_enabled=True, authenticated=False, username=None)
    return AuthStatusResponse(auth_enabled=True, authenticated=True, username=username)
