from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas.research import (
    ResearchCreateResponse,
    ResearchReportResponse,
    ResearchRequest,
    ResearchResumeResponse,
    ResearchStatusResponse,
)
from app.core.logging import get_logger
from app.db.models import Conversation, ResearchJob, ResearchReport
from app.db.session import get_db

logger = get_logger(__name__)

research = APIRouter(prefix="/research", tags=["research"])

RESUMABLE_STATUSES = {"failed", "cancelled", "waiting_for_approval"}


async def _get_job_or_404(job_id: UUID, session: AsyncSession) -> ResearchJob:
    job = await session.get(ResearchJob, job_id)
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Research job '{job_id}' not found",
        )
    return job


@research.post(
    "",
    response_model=ResearchCreateResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def create_research_job(
    request: ResearchRequest,
    session: AsyncSession = Depends(get_db),
) -> ResearchCreateResponse:
    if request.idempotency_key:
        existing = await session.scalar(
            select(ResearchJob).where(
                ResearchJob.idempotency_key == request.idempotency_key
            )
        )
        if existing is not None:
            logger.info(
                "Returning existing research job for idempotency key",
                extra={"job_id": str(existing.id)},
            )
            return ResearchCreateResponse(job_id=existing.id, status=existing.status)

    conversation_id = await session.scalar(
        select(ResearchJob.conversation_id)
        .where(ResearchJob.thread_id == request.thread_id)
        .limit(1)
    )
    if conversation_id is None:
        conversation = Conversation(title=request.query[:255])
        session.add(conversation)
        await session.flush()
        conversation_id = conversation.id

    job = ResearchJob(
        conversation_id=conversation_id,
        thread_id=request.thread_id,
        query=request.query,
        season=request.season,
        grand_prix=request.grand_prix,
        idempotency_key=request.idempotency_key,
        status="queued",
    )
    session.add(job)
    await session.commit()
    await session.refresh(job)

    logger.info("Created research job", extra={"job_id": str(job.id)})
    return ResearchCreateResponse(job_id=job.id, status=job.status)


@research.get(
    "/{job_id}",
    response_model=ResearchStatusResponse,
    status_code=status.HTTP_200_OK,
)
async def get_research_job_status(
    job_id: UUID,
    session: AsyncSession = Depends(get_db),
) -> ResearchStatusResponse:
    job = await _get_job_or_404(job_id, session)
    return ResearchStatusResponse(
        job_id=job.id,
        conversation_id=job.conversation_id,
        thread_id=job.thread_id,
        query=job.query,
        season=job.season,
        grand_prix=job.grand_prix,
        status=job.status,
        progress=job.progress,
        error_message=job.error_message,
        retry_count=job.retry_count,
        started_at=job.started_at,
        completed_at=job.completed_at,
        created_at=job.created_at,
        updated_at=job.updated_at,
    )


@research.get(
    "/{job_id}/report",
    response_model=ResearchReportResponse,
    status_code=status.HTTP_200_OK,
)
async def get_research_report(
    job_id: UUID,
    session: AsyncSession = Depends(get_db),
) -> ResearchReportResponse:
    job = await _get_job_or_404(job_id, session)
    if job.status != "completed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Report not ready; job status is '{job.status}'",
        )

    report = await session.scalar(
        select(ResearchReport).where(ResearchReport.job_id == job.id)
    )
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Report for job '{job_id}' not found",
        )
    return ResearchReportResponse.model_validate(report)


@research.post(
    "/{job_id}/resume",
    response_model=ResearchResumeResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def resume_research_job(
    job_id: UUID,
    session: AsyncSession = Depends(get_db),
) -> ResearchResumeResponse:
    job = await _get_job_or_404(job_id, session)
    if job.status not in RESUMABLE_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Job with status '{job.status}' cannot be resumed",
        )

    job.status = "queued"
    job.error_message = None
    job.retry_count += 1
    await session.commit()
    await session.refresh(job)

    logger.info("Resumed research job", extra={"job_id": str(job.id)})
    return ResearchResumeResponse(
        job_id=job.id,
        status=job.status,
        retry_count=job.retry_count,
    )
