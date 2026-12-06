"""Authentication HTTP routes: signup, login, refresh rotation, logout, and /me."""

import secrets

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

from app.api.dependencies import get_auth_service, get_current_user
from app.api.schemas.auth import (
    AuthSessionResponse,
    LoginRequest,
    LogoutResponse,
    RefreshSessionResponse,
    SignupRequest,
    UserPublic,
)
from app.core.config import Settings, get_settings
from app.db.models import User
from app.services.auth_service import (
    AccountConflictError,
    AuthService,
    InvalidCredentialsError,
    RateLimitExceededError,
    SessionTokenError,
    WeakPasswordError,
)

auth = APIRouter(prefix="/auth", tags=["auth"])


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip() or "unknown"
    return request.client.host if request.client else "unknown"


def _set_auth_cookies(
    response: Response,
    *,
    access_token: str,
    access_ttl: int,
    refresh_token: str,
    refresh_ttl: int,
    csrf_token: str,
    cfg: Settings,
) -> None:
    response.set_cookie(
        key=cfg.auth_access_cookie_name,
        value=access_token,
        max_age=access_ttl,
        httponly=True,
        secure=cfg.auth_cookie_secure,
        samesite=cfg.auth_cookie_samesite,
        path="/",
    )
    response.set_cookie(
        key=cfg.auth_refresh_cookie_name,
        value=refresh_token,
        max_age=refresh_ttl,
        httponly=True,
        secure=cfg.auth_cookie_secure,
        samesite=cfg.auth_cookie_samesite,
        path="/api/v1/auth",
    )
    response.set_cookie(
        key=cfg.auth_csrf_cookie_name,
        value=csrf_token,
        max_age=refresh_ttl,
        httponly=False,
        secure=cfg.auth_cookie_secure,
        samesite=cfg.auth_cookie_samesite,
        path="/",
    )


def _clear_auth_cookies(response: Response, *, cfg: Settings) -> None:
    response.delete_cookie(key=cfg.auth_access_cookie_name, path="/")
    response.delete_cookie(key=cfg.auth_refresh_cookie_name, path="/api/v1/auth")
    response.delete_cookie(key=cfg.auth_csrf_cookie_name, path="/")


def _require_csrf_for_cookie_request(request: Request, cfg: Settings) -> None:
    """Enforce double-submit CSRF validation when cookie credentials are presented."""
    csrf_cookie = request.cookies.get(cfg.auth_csrf_cookie_name)
    csrf_header = request.headers.get(cfg.auth_csrf_header_name)
    if (
        not csrf_cookie
        or not csrf_header
        or not secrets.compare_digest(csrf_cookie, csrf_header)
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF token missing or invalid",
        )


@auth.post(
    "/signup",
    response_model=AuthSessionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def signup(
    body: SignupRequest,
    request: Request,
    response: Response,
    service: AuthService = Depends(get_auth_service),
) -> AuthSessionResponse:
    cfg = get_settings()
    try:
        issued = await service.signup(
            email=str(body.email),
            username=body.username,
            name=body.name,
            password=body.password,
            client_ip=_client_ip(request),
        )
    except RateLimitExceededError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(exc),
            headers={"Retry-After": str(exc.retry_after_seconds)},
        ) from exc
    except WeakPasswordError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    except AccountConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc

    refresh_ttl = max(60, int(cfg.refresh_token_expire_days) * 86400)
    _set_auth_cookies(
        response,
        access_token=issued.access_token,
        access_ttl=issued.access_token_expires_in,
        refresh_token=issued.refresh_token,
        refresh_ttl=refresh_ttl,
        csrf_token=issued.csrf_token,
        cfg=cfg,
    )
    return AuthSessionResponse(
        user=UserPublic.model_validate(issued.user),
        access_token_expires_in=issued.access_token_expires_in,
        csrf_token=issued.csrf_token,
    )


@auth.post(
    "/login",
    response_model=AuthSessionResponse,
    status_code=status.HTTP_200_OK,
)
async def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    service: AuthService = Depends(get_auth_service),
) -> AuthSessionResponse:
    cfg = get_settings()
    try:
        issued = await service.login(
            identifier=body.identifier,
            password=body.password,
            client_ip=_client_ip(request),
        )
    except RateLimitExceededError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(exc),
            headers={"Retry-After": str(exc.retry_after_seconds)},
        ) from exc
    except InvalidCredentialsError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
        ) from exc

    refresh_ttl = max(60, int(cfg.refresh_token_expire_days) * 86400)
    _set_auth_cookies(
        response,
        access_token=issued.access_token,
        access_ttl=issued.access_token_expires_in,
        refresh_token=issued.refresh_token,
        refresh_ttl=refresh_ttl,
        csrf_token=issued.csrf_token,
        cfg=cfg,
    )
    return AuthSessionResponse(
        user=UserPublic.model_validate(issued.user),
        access_token_expires_in=issued.access_token_expires_in,
        csrf_token=issued.csrf_token,
    )


@auth.post(
    "/refresh",
    response_model=RefreshSessionResponse,
    status_code=status.HTTP_200_OK,
)
async def refresh_session(
    request: Request,
    response: Response,
    service: AuthService = Depends(get_auth_service),
) -> RefreshSessionResponse:
    cfg = get_settings()
    raw_refresh = request.cookies.get(cfg.auth_refresh_cookie_name)
    if raw_refresh:
        _require_csrf_for_cookie_request(request, cfg)
    try:
        issued = await service.refresh(raw_refresh_token=raw_refresh)
    except SessionTokenError as exc:
        _clear_auth_cookies(response, cfg=cfg)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
        ) from exc

    refresh_ttl = max(60, int(cfg.refresh_token_expire_days) * 86400)
    _set_auth_cookies(
        response,
        access_token=issued.access_token,
        access_ttl=issued.access_token_expires_in,
        refresh_token=issued.refresh_token,
        refresh_ttl=refresh_ttl,
        csrf_token=issued.csrf_token,
        cfg=cfg,
    )
    return RefreshSessionResponse(
        user=UserPublic.model_validate(issued.user),
        access_token_expires_in=issued.access_token_expires_in,
        csrf_token=issued.csrf_token,
    )


@auth.post(
    "/logout",
    response_model=LogoutResponse,
    status_code=status.HTTP_200_OK,
)
async def logout(
    request: Request,
    response: Response,
    service: AuthService = Depends(get_auth_service),
) -> LogoutResponse:
    cfg = get_settings()
    raw_refresh = request.cookies.get(cfg.auth_refresh_cookie_name)
    raw_access = request.cookies.get(cfg.auth_access_cookie_name)
    if raw_refresh or raw_access:
        _require_csrf_for_cookie_request(request, cfg)
    await service.logout(raw_refresh_token=raw_refresh)
    _clear_auth_cookies(response, cfg=cfg)
    return LogoutResponse(logged_out=True)


@auth.get(
    "/me",
    response_model=UserPublic,
    status_code=status.HTTP_200_OK,
)
async def get_me(
    current_user: User = Depends(get_current_user),
) -> UserPublic:
    return UserPublic.model_validate(current_user)
