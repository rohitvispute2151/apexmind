"""Database repository for User accounts and RefreshToken rotation/revocation."""

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import RefreshToken, User


class UserRepository:
    """Repository encapsulating user and refresh-token persistence queries."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id(self, user_id: UUID) -> User | None:
        return await self._session.get(User, user_id)

    async def get_by_email_or_username(
        self, *, email_lower: str, username: str
    ) -> User | None:
        return await self._session.scalar(
            select(User).where(
                or_(
                    func.lower(User.email) == email_lower.lower(),
                    func.lower(User.username) == username.lower(),
                )
            )
        )

    async def get_by_login_identifier(self, identifier: str) -> User | None:
        normalized = identifier.strip().lower()
        return await self._session.scalar(
            select(User).where(
                or_(
                    func.lower(User.email) == normalized,
                    func.lower(User.username) == normalized,
                )
            )
        )

    async def create_user(
        self,
        *,
        email: str,
        username: str,
        name: str,
        password_hash: str,
        is_active: bool = True,
    ) -> User:
        user = User(
            email=email.strip().lower(),
            username=username.strip(),
            name=name.strip(),
            password_hash=password_hash,
            is_active=is_active,
        )
        self._session.add(user)
        await self._session.flush()
        return user

    async def create_refresh_token(
        self,
        *,
        token_id: UUID,
        user_id: UUID,
        family_id: UUID,
        token_hash: str,
        expires_at: datetime,
    ) -> RefreshToken:
        row = RefreshToken(
            id=token_id,
            user_id=user_id,
            family_id=family_id,
            token_hash=token_hash,
            expires_at=expires_at,
        )
        self._session.add(row)
        await self._session.flush()
        return row

    async def get_refresh_token_by_hash(self, token_hash: str) -> RefreshToken | None:
        return await self._session.scalar(
            select(RefreshToken).where(RefreshToken.token_hash == token_hash)
        )

    async def revoke_refresh_token(
        self,
        token: RefreshToken,
        *,
        replaced_by_id: UUID | None = None,
    ) -> None:
        if token.revoked_at is None:
            token.revoked_at = datetime.now(timezone.utc)
        if replaced_by_id is not None:
            token.replaced_by_id = replaced_by_id
        await self._session.flush()

    async def revoke_token_family(self, family_id: UUID) -> None:
        now = datetime.now(timezone.utc)
        await self._session.execute(
            update(RefreshToken)
            .where(
                RefreshToken.family_id == family_id,
                RefreshToken.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )

    async def commit(self) -> None:
        await self._session.commit()

    async def rollback(self) -> None:
        await self._session.rollback()

    async def refresh(self, instance: object) -> None:
        await self._session.refresh(instance)
