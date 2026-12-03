"""FastAPI dependency providers for the API layer."""

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.services.research_service import ResearchService


def get_research_service(
    session: AsyncSession = Depends(get_db),
) -> ResearchService:
    """Provide a ResearchService bound to the current request database session."""
    return ResearchService(session)
