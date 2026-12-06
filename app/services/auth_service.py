"""Authentication service implementing signup, login, JWT rotation, revocation, and lockout."""

from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.core.rate_limit import (
    AuthRateLimiter,
    RateLimitExceededError,
    get_auth_rate_limiter,
)
from app.core.security import (
    TokenValidationError,
    create_access_token,
    create_refresh_token,
    decode_token,
    generate_csrf_token,
    hash_password,
    hash_refresh_token,
    normalize_email,
    validate_password_strength,
    validate_username,
    verify_dummy_password,
    verify_password,
)
from app.db.models import User
from app.repositories.user_repository import UserRepository

logger = get_logger(__name__)


class AuthServiceError(Exception):
    """Base exception for authentication failures."""


class AccountConflictError(AuthServiceError):
    """Raised when signup collides with an existing account without leaking which field."""


class WeakPasswordError(AuthServiceError):
    """Raised when a password fails policy checks."""


class InvalidCredentialsError(AuthServiceError):
    """Raised for invalid login credentials or inactive accounts."""


class SessionTokenError(AuthServiceError):
    """Raised when an access or refresh token is invalid, expired, or revoked."""


@dataclass(frozen=True)
class IssuedSession:
    user: User
    access_token: str
    access_token_expires_in: int
    refresh_token: str
    refresh_expires_at: datetime
    csrf_token: str


class AuthService:
    """Service layer for user accounts, password auth, and refresh token rotation."""

    def __init__(
        self,
        session: AsyncSession,
        *,
        user_repo: UserRepository | None = None,
        rate_limiter: AuthRateLimiter | None = None,
        settings: Settings | None = None,
    ) -> None:
        self._session = session
        self._repo = user_repo or UserRepository(session)
        self._limiter = rate_limiter or get_auth_rate_limiter()
        self._settings = settings or get_settings()

    async def _issue_session_for_user(
        self,
        user: User,
        *,
        family_id: UUID | None = None,
    ) -> IssuedSession:
        access_token, _, expires_in = create_access_token(
            user.id, settings=self._settings
        )
        token_id = uuid4()
        refresh_token, _, refresh_exp = create_refresh_token(
            user.id, token_id=token_id, settings=self._settings
        )
        await self._repo.create_refresh_token(
            token_id=token_id,
            user_id=user.id,
            family_id=family_id or uuid4(),
            token_hash=hash_refresh_token(refresh_token),
            expires_at=refresh_exp,
        )
        return IssuedSession(
            user=user,
            access_token=access_token,
            access_token_expires_in=expires_in,
            refresh_token=refresh_token,
            refresh_expires_at=refresh_exp,
            csrf_token=generate_csrf_token(),
        )

    async def signup(
        self,
        *,
        email: str,
        username: str,
        name: str,
        password: str,
        client_ip: str = "unknown",
    ) -> IssuedSession:
        cfg = self._settings
        await self._limiter.check_rate_limit(
            bucket=f"signup:ip:{client_ip}",
            limit=cfg.auth_signup_rate_limit_per_ip,
            window_seconds=cfg.auth_rate_limit_window_seconds,
        )

        email_lower = normalize_email(email)
        try:
            clean_username = validate_username(username)
            validate_password_strength(
                password, username=clean_username, email=email_lower
            )
        except ValueError as exc:
            raise WeakPasswordError(str(exc)) from exc

        existing = await self._repo.get_by_email_or_username(
            email_lower=email_lower, username=clean_username
        )
        if existing is not None:
            raise AccountConflictError(
                "An account with those credentials cannot be created."
            )

        pw_hash = hash_password(password)
        try:
            user = await self._repo.create_user(
                email=email_lower,
                username=clean_username,
                name=name.strip(),
                password_hash=pw_hash,
                is_active=True,
            )
            user.last_login_at = datetime.now(timezone.utc)
            issued = await self._issue_session_for_user(user)
            await self._repo.commit()
            await self._repo.refresh(user)
        except IntegrityError as exc:
            await self._repo.rollback()
            raise AccountConflictError(
                "An account with those credentials cannot be created."
            ) from exc

        logger.info("User signed up", extra={"user_id": str(user.id)})
        return issued

    async def login(
        self,
        *,
        identifier: str,
        password: str,
        client_ip: str = "unknown",
    ) -> IssuedSession:
        cfg = self._settings
        account_key = identifier.strip().lower() or "empty"
        await self._limiter.check_rate_limit(
            bucket=f"login:ip:{client_ip}",
            limit=cfg.auth_login_rate_limit_per_ip,
            window_seconds=cfg.auth_rate_limit_window_seconds,
        )
        await self._limiter.check_rate_limit(
            bucket=f"login:acct:{account_key}",
            limit=cfg.auth_login_rate_limit_per_account,
            window_seconds=cfg.auth_rate_limit_window_seconds,
        )
        await self._limiter.check_account_lockout(account_key=account_key)

        user = await self._repo.get_by_login_identifier(account_key)
        if user is None or not user.is_active:
            verify_dummy_password(password)
            await self._limiter.record_login_failure(account_key=account_key)
            raise InvalidCredentialsError("Invalid username/email or password.")

        if not verify_password(password, user.password_hash):
            await self._limiter.record_login_failure(account_key=account_key)
            raise InvalidCredentialsError("Invalid username/email or password.")

        await self._limiter.clear_login_failures(account_key=account_key)
        user.last_login_at = datetime.now(timezone.utc)
        issued = await self._issue_session_for_user(user)
        await self._repo.commit()
        await self._repo.refresh(user)
        logger.info("User logged in", extra={"user_id": str(user.id)})
        return issued

    async def refresh(self, *, raw_refresh_token: str | None) -> IssuedSession:
        if not raw_refresh_token:
            raise SessionTokenError("Missing refresh session token.")

        try:
            claims = decode_token(
                raw_refresh_token,
                expected_type="refresh",
                settings=self._settings,
            )
        except TokenValidationError as exc:
            raise SessionTokenError(str(exc)) from exc

        token_hash = hash_refresh_token(raw_refresh_token)
        stored = await self._repo.get_refresh_token_by_hash(token_hash)
        if stored is None:
            raise SessionTokenError("Refresh token not recognized.")

        now = datetime.now(timezone.utc)
        if stored.revoked_at is not None:
            # Refresh token reuse detected -> revoke entire rotation family.
            await self._repo.revoke_token_family(stored.family_id)
            await self._repo.commit()
            logger.warning(
                "Refresh token reuse detected; revoked token family",
                extra={"user_id": str(stored.user_id)},
            )
            raise SessionTokenError("Session has been revoked.")

        exp = stored.expires_at
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        if exp <= now:
            await self._repo.revoke_refresh_token(stored)
            await self._repo.commit()
            raise SessionTokenError("Refresh token has expired.")

        user = await self._repo.get_by_id(UUID(str(claims["sub"])))
        if user is None or not user.is_active or user.id != stored.user_id:
            await self._repo.revoke_refresh_token(stored)
            await self._repo.commit()
            raise SessionTokenError("Account is unavailable.")

        new_session = await self._issue_session_for_user(
            user, family_id=stored.family_id
        )
        new_hash = hash_refresh_token(new_session.refresh_token)
        new_row = await self._repo.get_refresh_token_by_hash(new_hash)
        await self._repo.revoke_refresh_token(
            stored, replaced_by_id=new_row.id if new_row else None
        )
        await self._repo.commit()
        return new_session

    async def logout(self, *, raw_refresh_token: str | None) -> None:
        if not raw_refresh_token:
            return
        token_hash = hash_refresh_token(raw_refresh_token)
        stored = await self._repo.get_refresh_token_by_hash(token_hash)
        if stored is not None and stored.revoked_at is None:
            await self._repo.revoke_refresh_token(stored)
            await self._repo.commit()
            logger.info("User logged out", extra={"user_id": str(stored.user_id)})


__all__ = [
    "AccountConflictError",
    "AuthService",
    "AuthServiceError",
    "InvalidCredentialsError",
    "IssuedSession",
    "RateLimitExceededError",
    "SessionTokenError",
    "WeakPasswordError",
]
