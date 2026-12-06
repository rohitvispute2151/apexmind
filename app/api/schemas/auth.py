"""Pydantic request and response schemas for authentication endpoints."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.core.security import validate_username


class SignupRequest(BaseModel):
    email: EmailStr
    username: str = Field(..., min_length=3, max_length=32)
    name: str = Field(..., min_length=1, max_length=120)
    password: str = Field(..., min_length=10, max_length=128)

    @field_validator("username")
    @classmethod
    def _check_username(cls, v: str) -> str:
        return validate_username(v)

    @field_validator("name")
    @classmethod
    def _check_name(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Name cannot be blank.")
        return cleaned


class LoginRequest(BaseModel):
    identifier: str = Field(..., min_length=1, max_length=320)
    password: str = Field(..., min_length=1, max_length=128)


class UserPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: str
    username: str
    name: str
    is_active: bool
    created_at: datetime
    last_login_at: datetime | None = None


class AuthSessionResponse(BaseModel):
    user: UserPublic
    access_token_expires_in: int
    csrf_token: str


class RefreshSessionResponse(BaseModel):
    user: UserPublic
    access_token_expires_in: int
    csrf_token: str


class LogoutResponse(BaseModel):
    logged_out: bool = True
