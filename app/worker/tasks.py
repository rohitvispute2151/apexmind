"""Celery tasks for executing and resuming LangGraph research jobs."""

import asyncio
import sys
from collections.abc import AsyncIterator, Coroutine
from contextlib import asynccontextmanager
from typing import Any, TypeVar
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.core.logging import get_logger
from app.services.research_runner import ResearchRunner
from app.services.research_service import ResearchService
from app.worker.celery_app import celery_app

logger = get_logger(__name__)

T = TypeVar("T")


def _run_async(coro: Coroutine[Any, Any, T]) -> T:
    """Run an async coroutine inside a Celery worker (SelectorEventLoop on Windows for psycopg)."""
    if sys.platform == "win32":
        return asyncio.run(coro, loop_factory=asyncio.SelectorEventLoop)
    return asyncio.run(coro)


@asynccontextmanager
async def _worker_session() -> AsyncIterator[AsyncSession]:
    """Create a loop-local AsyncSession so connections are never shared across asyncio.run() calls."""
    settings = get_settings()
    worker_engine = create_async_engine(
        str(settings.database_url),
        poolclass=NullPool,
        echo=settings.db_echo,
    )
    session_maker = async_sessionmaker(worker_engine, expire_on_commit=False)
    try:
        async with session_maker() as session:
            yield session
    finally:
        await worker_engine.dispose()


async def _execute_job_async(
    job_id: str, require_approval: bool, user_id: str | None = None
) -> dict[str, Any]:
    runner = ResearchRunner()
    parsed_user = UUID(user_id) if user_id else None
    async with _worker_session() as session:
        return await runner.execute_job(
            session,
            UUID(job_id),
            user_id=parsed_user,
            require_approval=require_approval,
        )


async def _resume_job_async(
    job_id: str, approved: bool, comment: str | None, user_id: str | None = None
) -> dict[str, Any]:
    runner = ResearchRunner()
    parsed_user = UUID(user_id) if user_id else None
    async with _worker_session() as session:
        return await runner.resume_job(
            session,
            UUID(job_id),
            user_id=parsed_user,
            approved=approved,
            comment=comment,
        )


@celery_app.task(name="apexmind.execute_research_job")
def execute_research_job_task(
    job_id: str, require_approval: bool = False, user_id: str | None = None
) -> dict[str, Any]:
    """Celery worker task to run the planner + LangGraph workflow for a job."""
    logger.info(
        "Worker executing research job",
        extra={"job_id": job_id, "user_id": user_id},
    )
    return _run_async(_execute_job_async(job_id, require_approval, user_id))


@celery_app.task(name="apexmind.resume_research_job")
def resume_research_job_task(
    job_id: str,
    approved: bool = True,
    comment: str | None = None,
    user_id: str | None = None,
) -> dict[str, Any]:
    """Celery worker task to resume an interrupted research job on its thread_id."""
    logger.info(
        "Worker resuming research job",
        extra={"job_id": job_id, "user_id": user_id},
    )
    return _run_async(_resume_job_async(job_id, approved, comment, user_id))


async def _recover_stale_jobs_async(
    stale_after_seconds: int | None = None,
) -> dict[str, Any]:
    async with _worker_session() as session:
        service = ResearchService(session)
        return await service.recover_stale_jobs(
            stale_after_seconds=stale_after_seconds
        )


@celery_app.task(name="apexmind.recover_stale_research_jobs")
def recover_stale_research_jobs_task(
    stale_after_seconds: int | None = None,
) -> dict[str, Any]:
    """Celery task to recover running research jobs orphaned by worker crashes."""
    logger.info("Running stale research job recovery")
    return _run_async(_recover_stale_jobs_async(stale_after_seconds))


def enqueue_execute_research_job(
    job_id: UUID,
    *,
    user_id: UUID | None = None,
    require_approval: bool = False,
) -> str:
    """Push a new research job onto the Redis/Celery queue and return task ID."""
    async_result = execute_research_job_task.delay(
        str(job_id),
        require_approval,
        str(user_id) if user_id else None,
    )
    return str(async_result.id)


def enqueue_resume_research_job(
    job_id: UUID,
    *,
    user_id: UUID | None = None,
    approved: bool = True,
    comment: str | None = None,
) -> str:
    """Push a resume command for an interrupted research job onto the Redis/Celery queue."""
    async_result = resume_research_job_task.delay(
        str(job_id),
        approved,
        comment,
        str(user_id) if user_id else None,
    )
    return str(async_result.id)
