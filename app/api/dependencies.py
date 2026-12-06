"""FastAPI dependency providers for authentication, authorization, and services."""

import secrets
from uuid import UUID

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import TokenValidationError, decode_token
from app.db.models import User
from app.db.session import get_db
from app.repositories.user_repository import UserRepository
from app.services.auth_service import AuthService
from app.services.research_service import ResearchService

_UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


def get_research_service(
    session: AsyncSession = Depends(get_db),
) -> ResearchService:
    """Provide a ResearchService bound to the current request database session."""
    return ResearchService(session)


def get_auth_service(
    session: AsyncSession = Depends(get_db),
) -> AuthService:
    """Provide an AuthService bound to the current request database session."""
    return AuthService(session)


async def get_current_user(
    request: Request,
    session: AsyncSession = Depends(get_db),
) -> User:
    """Validate the session JWT (cookie or Bearer) and load the active User."""
    cfg = get_settings()
    token: str | None = None
    via_cookie = False

    cookie_token = request.cookies.get(cfg.auth_access_cookie_name)
    auth_header = request.headers.get("Authorization")
    if cookie_token:
        token = cookie_token
        via_cookie = True
    elif auth_header and auth_header.lower().startswith("bearer "):
        token = auth_header[7:].strip()

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if via_cookie and request.method.upper() in _UNSAFE_METHODS:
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

    try:
        claims = decode_token(token, expected_type="access", settings=cfg)
        user_id = UUID(str(claims["sub"]))
    except (TokenValidationError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    user = await UserRepository(session).get_by_id(user_id)
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user
