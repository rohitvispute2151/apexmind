from uuid import UUID

from fastapi import APIRouter, Body, Depends, HTTPException, status

from app.api.dependencies import get_research_service
from app.api.schemas.research import (
    ResearchCreateResponse,
    ResearchReportResponse,
    ResearchRequest,
    ResearchResumeRequest,
    ResearchResumeResponse,
    ResearchStatusResponse,
    ThreadHistoryResponse,
)
from app.services.research_service import (
    JobNotFoundError,
    JobNotResumableError,
    ReportNotFoundError,
    ReportNotReadyError,
    ResearchService,
    ThreadNotFoundError,
)

research = APIRouter(prefix="/research", tags=["research"])


@research.post(
    "",
    response_model=ResearchCreateResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def create_research_job(
    request: ResearchRequest,
    service: ResearchService = Depends(get_research_service),
) -> ResearchCreateResponse:
    return await service.create_research_job(request)


@research.get(
    "/threads/{thread_id}/history",
    response_model=ThreadHistoryResponse,
    status_code=status.HTTP_200_OK,
)
async def get_thread_history(
    thread_id: str,
    service: ResearchService = Depends(get_research_service),
) -> ThreadHistoryResponse:
    try:
        return await service.get_thread_history(thread_id)
    except ThreadNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc


@research.get(
    "/{job_id}",
    response_model=ResearchStatusResponse,
    status_code=status.HTTP_200_OK,
)
async def get_research_job_status(
    job_id: UUID,
    service: ResearchService = Depends(get_research_service),
) -> ResearchStatusResponse:
    try:
        return await service.get_job_status(job_id)
    except JobNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc


@research.get(
    "/{job_id}/report",
    response_model=ResearchReportResponse,
    status_code=status.HTTP_200_OK,
)
async def get_research_report(
    job_id: UUID,
    service: ResearchService = Depends(get_research_service),
) -> ResearchReportResponse:
    try:
        return await service.get_job_report(job_id)
    except (JobNotFoundError, ReportNotFoundError) as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except ReportNotReadyError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc


@research.post(
    "/{job_id}/resume",
    response_model=ResearchResumeResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def resume_research_job(
    job_id: UUID,
    body: ResearchResumeRequest = Body(default_factory=ResearchResumeRequest),
    service: ResearchService = Depends(get_research_service),
) -> ResearchResumeResponse:
    try:
        return await service.resume_job(job_id, body)
    except JobNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except JobNotResumableError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc
