"""Celery tasks for executing and resuming LangGraph research jobs."""

import asyncio
import sys
from collections.abc import Coroutine
from typing import Any, TypeVar
from uuid import UUID

from app.core.logging import get_logger
from app.db.session import SessionLocal
from app.services.research_runner import ResearchRunner
from app.worker.celery_app import celery_app

logger = get_logger(__name__)

T = TypeVar("T")


def _run_async(coro: Coroutine[Any, Any, T]) -> T:
    """Run an async coroutine inside a Celery worker (SelectorEventLoop on Windows for psycopg)."""
    if sys.platform == "win32":
        return asyncio.run(coro, loop_factory=asyncio.SelectorEventLoop)
    return asyncio.run(coro)


async def _execute_job_async(job_id: str, require_approval: bool) -> dict[str, Any]:
    runner = ResearchRunner()
    async with SessionLocal() as session:
        return await runner.execute_job(
            session,
            UUID(job_id),
            require_approval=require_approval,
        )


async def _resume_job_async(
    job_id: str, approved: bool, comment: str | None
) -> dict[str, Any]:
    runner = ResearchRunner()
    async with SessionLocal() as session:
        return await runner.resume_job(
            session,
            UUID(job_id),
            approved=approved,
            comment=comment,
        )


@celery_app.task(name="apexmind.execute_research_job")
def execute_research_job_task(
    job_id: str, require_approval: bool = False
) -> dict[str, Any]:
    """Celery worker task to run the planner + LangGraph workflow for a job."""
    logger.info("Worker executing research job", extra={"job_id": job_id})
    return _run_async(_execute_job_async(job_id, require_approval))


@celery_app.task(name="apexmind.resume_research_job")
def resume_research_job_task(
    job_id: str, approved: bool = True, comment: str | None = None
) -> dict[str, Any]:
    """Celery worker task to resume an interrupted research job on its thread_id."""
    logger.info("Worker resuming research job", extra={"job_id": job_id})
    return _run_async(_resume_job_async(job_id, approved, comment))


def enqueue_execute_research_job(
    job_id: UUID, *, require_approval: bool = False
) -> str:
    """Push a new research job onto the Redis/Celery queue and return task ID."""
    async_result = execute_research_job_task.delay(str(job_id), require_approval)
    return str(async_result.id)


def enqueue_resume_research_job(
    job_id: UUID, *, approved: bool = True, comment: str | None = None
) -> str:
    """Push a resume command for an interrupted research job onto the Redis/Celery queue."""
    async_result = resume_research_job_task.delay(str(job_id), approved, comment)
    return str(async_result.id)
