"""Password hashing (Argon2id), input policy validation, and PyJWT session helpers."""

from datetime import datetime, timedelta, timezone
import hashlib
import re
import secrets
from typing import Any
from uuid import UUID, uuid4

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
import jwt

from app.core.config import Settings, get_settings

_PASSWORD_HASHER = PasswordHasher()

# Pre-computed Argon2id dummy hash used when a user does not exist during login so
# response timing matches real password verification.
_DUMMY_PASSWORD_HASH = _PASSWORD_HASHER.hash("ApexMind_Dummy_Timing_Guard_#2026!")

USERNAME_REGEX = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]{2,31}$")
MIN_PASSWORD_LENGTH = 10
MAX_PASSWORD_LENGTH = 128

# Curated set of common/weak passwords to reject during signup.
_COMMON_PASSWORDS = frozenset(
    {
        "1234567890",
        "123456789",
        "12345678",
        "password",
        "password123",
        "password1234",
        "qwertyuiop",
        "qwerty123",
        "admin12345",
        "letmein123",
        "welcome123",
        "iloveyou123",
        "football123",
        "monkey1234",
        "dragon1234",
        "trustno123",
        "passw0rd123",
        "changeme123",
        "apexmind123",
        "formula1234",
    }
)


class TokenValidationError(Exception):
    """Raised when an access or refresh JWT fails validation."""


def normalize_email(email: str) -> str:
    return email.strip().lower()


def validate_username(username: str) -> str:
    cleaned = username.strip()
    if not USERNAME_REGEX.match(cleaned):
        raise ValueError(
            "Username must be 3-32 characters, start with a letter or digit, "
            "and contain only letters, numbers, '.', '_', or '-'."
        )
    return cleaned


def validate_password_strength(
    password: str,
    *,
    username: str | None = None,
    email: str | None = None,
) -> None:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(
            f"Password must be at least {MIN_PASSWORD_LENGTH} characters long."
        )
    if len(password) > MAX_PASSWORD_LENGTH:
        raise ValueError(
            f"Password must be at most {MAX_PASSWORD_LENGTH} characters long."
        )

    lowered = password.lower()
    if lowered in _COMMON_PASSWORDS or len(set(password)) < 4:
        raise ValueError("Password is too weak or commonly used.")

    if not (
        any(c.isalpha() for c in password) and any(c.isdigit() for c in password)
    ):
        raise ValueError("Password must include both letters and numbers.")

    if username and username.strip().lower() in lowered:
        raise ValueError("Password must not contain your username.")
    if email:
        local_part = email.strip().lower().split("@", 1)[0]
        if len(local_part) >= 4 and local_part in lowered:
            raise ValueError("Password must not contain your email address.")


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _PASSWORD_HASHER.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a password against an Argon2id hash in constant-work time."""
    try:
        return bool(_PASSWORD_HASHER.verify(password_hash, password))
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def verify_dummy_password(password: str) -> None:
    """Spend equivalent Argon2id verification work when a lookup misses."""
    verify_password(password, _DUMMY_PASSWORD_HASH)


def hash_refresh_token(raw_token: str) -> str:
    """Compute SHA-256 hex digest of a refresh token for server-side storage."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_csrf_token() -> str:
    return secrets.token_urlsafe(32)


def create_access_token(
    user_id: UUID,
    *,
    settings: Settings | None = None,
) -> tuple[str, str, int]:
    """Mint a short-lived signed access JWT with sub, exp, iat, and jti claims."""
    cfg = settings or get_settings()
    now = datetime.now(timezone.utc)
    ttl_seconds = max(60, int(cfg.access_token_expire_minutes) * 60)
    exp = now + timedelta(seconds=ttl_seconds)
    jti = str(uuid4())
    payload = {
        "sub": str(user_id),
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
        "jti": jti,
        "type": "access",
    }
    token = jwt.encode(
        payload,
        cfg.effective_jwt_secret,
        algorithm=cfg.jwt_algorithm,
    )
    return token, jti, ttl_seconds


def create_refresh_token(
    user_id: UUID,
    *,
    token_id: UUID | None = None,
    settings: Settings | None = None,
) -> tuple[str, UUID, datetime]:
    """Mint a longer-lived signed refresh JWT and return (token, jti, expires_at)."""
    cfg = settings or get_settings()
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(days=max(1, int(cfg.refresh_token_expire_days)))
    jti = token_id or uuid4()
    payload = {
        "sub": str(user_id),
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
        "jti": str(jti),
        "type": "refresh",
    }
    token = jwt.encode(
        payload,
        cfg.effective_jwt_secret,
        algorithm=cfg.jwt_algorithm,
    )
    return token, jti, expires_at


def decode_token(
    token: str,
    *,
    expected_type: str,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Decode and validate a JWT signature, expiry, required claims, and token type."""
    cfg = settings or get_settings()
    try:
        claims = jwt.decode(
            token,
            cfg.effective_jwt_secret,
            algorithms=[cfg.jwt_algorithm],
            options={"require": ["sub", "exp", "iat", "jti"]},
        )
    except jwt.PyJWTError as exc:
        raise TokenValidationError("Invalid or expired session token") from exc

    if claims.get("type") != expected_type:
        raise TokenValidationError("Invalid token type")

    try:
        UUID(str(claims["sub"]))
        UUID(str(claims["jti"]))
    except (ValueError, TypeError) as exc:
        raise TokenValidationError("Malformed token subject or identifier") from exc

    return claims
