from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Body, Depends, Header, HTTPException, Path, Query, status
from fastapi.responses import PlainTextResponse

from app.api.dependencies import get_current_user, get_research_service
from app.api.schemas.research import (
    ResearchCreateResponse,
    ResearchReportResponse,
    ResearchRequest,
    ResearchResumeRequest,
    ResearchResumeResponse,
    ResearchStatusResponse,
    SeasonRacesResponse,
    StaleJobRecoveryResponse,
    ThreadHistoryResponse,
)
from app.db.models import User
from app.services.research_service import (
    ExternalDataError,
    IdempotencyConflictError,
    JobNotFoundError,
    JobNotResumableError,
    ReportNotFoundError,
    ReportNotReadyError,
    ResearchService,
    ThreadNotFoundError,
)

# Public allowlist for rendering the landing page GP selector before sign-in.
public_research = APIRouter(prefix="/research", tags=["research"])

# Protected-by-default research routes: every route requires an authenticated User.
research = APIRouter(
    prefix="/research",
    tags=["research"],
    dependencies=[Depends(get_current_user)],
)


@research.post(
    "",
    response_model=ResearchCreateResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def create_research_job(
    request: ResearchRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: User = Depends(get_current_user),
    service: ResearchService = Depends(get_research_service),
) -> ResearchCreateResponse:
    try:
        return await service.create_research_job(
            request,
            user_id=current_user.id,
            idempotency_key_header=idempotency_key,
        )
    except IdempotencyConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc


@research.post(
    "/recover",
    response_model=StaleJobRecoveryResponse,
    status_code=status.HTTP_200_OK,
)
async def recover_stale_research_jobs(
    stale_after_seconds: int | None = Query(default=None, ge=10, le=86400),
    current_user: User = Depends(get_current_user),
    service: ResearchService = Depends(get_research_service),
) -> StaleJobRecoveryResponse:
    result = await service.recover_stale_jobs(
        user_id=current_user.id,
        stale_after_seconds=stale_after_seconds,
    )
    return StaleJobRecoveryResponse(**result)


@public_research.get(
    "/seasons/{year}/races",
    response_model=SeasonRacesResponse,
    status_code=status.HTTP_200_OK,
)
async def get_season_races(
    year: int = Path(..., ge=2023, le=2026),
    service: ResearchService = Depends(get_research_service),
) -> SeasonRacesResponse:
    try:
        return await service.get_season_races(year)
    except ExternalDataError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)
        ) from exc


@research.get(
    "/threads/{thread_id}/history",
    response_model=ThreadHistoryResponse,
    status_code=status.HTTP_200_OK,
)
async def get_thread_history(
    thread_id: str,
    job_status: (
        Literal[
            "queued",
            "running",
            "waiting_for_approval",
            "completed",
            "failed",
            "cancelled",
        ]
        | None
    ) = Query(default=None, alias="status"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    service: ResearchService = Depends(get_research_service),
) -> ThreadHistoryResponse:
    try:
        return await service.get_thread_history(
            thread_id,
            user_id=current_user.id,
            status=job_status,
            limit=limit,
            offset=offset,
        )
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
    current_user: User = Depends(get_current_user),
    service: ResearchService = Depends(get_research_service),
) -> ResearchStatusResponse:
    try:
        return await service.get_job_status(job_id, user_id=current_user.id)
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
    current_user: User = Depends(get_current_user),
    service: ResearchService = Depends(get_research_service),
) -> ResearchReportResponse:
    try:
        return await service.get_job_report(job_id, user_id=current_user.id)
    except (JobNotFoundError, ReportNotFoundError) as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except ReportNotReadyError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc


@research.get(
    "/{job_id}/report/markdown",
    response_class=PlainTextResponse,
    status_code=status.HTTP_200_OK,
)
async def get_research_report_markdown(
    job_id: UUID,
    current_user: User = Depends(get_current_user),
    service: ResearchService = Depends(get_research_service),
) -> PlainTextResponse:
    try:
        report = await service.get_job_report(job_id, user_id=current_user.id)
    except (JobNotFoundError, ReportNotFoundError) as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except ReportNotReadyError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc
    return PlainTextResponse(
        content=report.markdown_content or "",
        media_type="text/markdown",
    )


@research.post(
    "/{job_id}/resume",
    response_model=ResearchResumeResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def resume_research_job(
    job_id: UUID,
    body: ResearchResumeRequest = Body(default_factory=ResearchResumeRequest),
    current_user: User = Depends(get_current_user),
    service: ResearchService = Depends(get_research_service),
) -> ResearchResumeResponse:
    try:
        return await service.resume_job(job_id, body, user_id=current_user.id)
    except JobNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except JobNotResumableError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc
