"""Business logic service for research jobs, reports, history, and Celery dispatch."""

from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas.research import (
    GrandPrixOption,
    ResearchCreateResponse,
    ResearchReportResponse,
    ResearchRequest,
    ResearchResumeRequest,
    ResearchResumeResponse,
    ResearchStatusResponse,
    SeasonRacesResponse,
    ThreadHistoryResponse,
)
from app.core.config import get_settings
from app.core.logging import get_logger
from app.db.models import ResearchJob
from app.repositories.research_repository import ResearchRepository
from app.services.openf1 import OpenF1Error, OpenF1Service
from app.services.research_runner import ResearchRunner

logger = get_logger(__name__)

RESUMABLE_STATUSES = {"failed", "cancelled", "waiting_for_approval"}


class ResearchServiceError(Exception):
    """Base error for research service operations."""


class JobNotFoundError(ResearchServiceError):
    """Raised when a research job ID does not exist."""


class ThreadNotFoundError(ResearchServiceError):
    """Raised when a conversation thread has no research history."""


class ReportNotReadyError(ResearchServiceError):
    """Raised when a report is requested before the job has completed."""


class ReportNotFoundError(ResearchServiceError):
    """Raised when a completed job has no persisted report."""


class JobNotResumableError(ResearchServiceError):
    """Raised when resume is called on a job whose status cannot be resumed."""


class ExternalDataError(ResearchServiceError):
    """Raised when retrieving race metadata from OpenF1 fails."""


class IdempotencyConflictError(ResearchServiceError):
    """Raised when an idempotency key is reused with conflicting payload."""


class ResearchService:
    """Service layer containing research lifecycle business logic."""

    def __init__(
        self,
        session: AsyncSession,
        *,
        repository: ResearchRepository | None = None,
        runner: ResearchRunner | None = None,
        enqueue_execute: Callable[..., str] | None = None,
        enqueue_resume: Callable[..., str] | None = None,
    ) -> None:
        self._session = session
        self._repo = repository or ResearchRepository(session)
        self._runner = runner or ResearchRunner()
        self._enqueue_execute = enqueue_execute
        self._enqueue_resume = enqueue_resume

    def _get_enqueue_execute(self) -> Callable[..., str]:
        if self._enqueue_execute is not None:
            return self._enqueue_execute
        from app.worker.tasks import enqueue_execute_research_job

        return enqueue_execute_research_job

    def _get_enqueue_resume(self) -> Callable[..., str]:
        if self._enqueue_resume is not None:
            return self._enqueue_resume
        from app.worker.tasks import enqueue_resume_research_job

        return enqueue_resume_research_job

    @staticmethod
    def to_status_response(job: ResearchJob) -> ResearchStatusResponse:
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

    @staticmethod
    def _ensure_idempotent_match(
        existing: ResearchJob, request: ResearchRequest
    ) -> ResearchCreateResponse:
        if (
            existing.query != request.query
            or existing.season != request.season
            or existing.grand_prix != request.grand_prix
        ):
            raise IdempotencyConflictError(
                "Idempotency key was already used for a different research request"
            )
        logger.info(
            "Returning existing research job for idempotency key",
            extra={"job_id": str(existing.id)},
        )
        return ResearchCreateResponse(
            job_id=existing.id,
            thread_id=existing.thread_id,
            status=existing.status,
        )

    async def create_research_job(
        self,
        request: ResearchRequest,
        *,
        user_id: UUID,
        idempotency_key_header: str | None = None,
    ) -> ResearchCreateResponse:
        header_key = idempotency_key_header.strip() if idempotency_key_header else None
        body_key = request.idempotency_key.strip() if request.idempotency_key else None
        if header_key and body_key and header_key != body_key:
            raise IdempotencyConflictError(
                "Idempotency-Key header conflicts with request body idempotency_key"
            )
        effective_key = body_key or header_key

        if effective_key:
            existing = await self._repo.get_job_by_idempotency_key(
                effective_key, user_id=user_id
            )
            if existing is not None:
                return self._ensure_idempotent_match(existing, request)

        thread_id = request.thread_id or f"thread-{uuid4()}"
        conversation = await self._repo.get_or_create_conversation_for_thread(
            thread_id, request.query, user_id=user_id
        )
        try:
            job = await self._repo.create_job(
                user_id=user_id,
                conversation_id=conversation.id,
                thread_id=thread_id,
                query=request.query,
                season=request.season,
                grand_prix=request.grand_prix,
                idempotency_key=effective_key,
                status="queued",
            )
            await self._repo.commit()
            await self._repo.refresh(job)
        except IntegrityError:
            await self._repo.rollback()
            if effective_key:
                existing = await self._repo.get_job_by_idempotency_key(
                    effective_key, user_id=user_id
                )
                if existing is not None:
                    return self._ensure_idempotent_match(existing, request)
            raise

        logger.info(
            "Created research job",
            extra={"job_id": str(job.id), "user_id": str(user_id)},
        )

        if request.run_sync:
            outcome = await self._runner.execute_job(
                self._session,
                job.id,
                user_id=user_id,
                require_approval=request.require_approval,
            )
            await self._repo.refresh(job)
            return ResearchCreateResponse(
                job_id=job.id,
                thread_id=job.thread_id,
                status=job.status,
                interrupt=outcome.get("interrupt"),
            )

        task_id = self._get_enqueue_execute()(
            job.id, user_id=user_id, require_approval=request.require_approval
        )
        return ResearchCreateResponse(
            job_id=job.id,
            thread_id=job.thread_id,
            status=job.status,
            task_id=task_id,
        )

    async def get_job_status(
        self, job_id: UUID, *, user_id: UUID | None = None
    ) -> ResearchStatusResponse:
        job = await self._repo.get_job_by_id(job_id, user_id=user_id)
        if job is None:
            raise JobNotFoundError(f"Research job '{job_id}' not found")
        return self.to_status_response(job)

    async def get_job_report(
        self, job_id: UUID, *, user_id: UUID | None = None
    ) -> ResearchReportResponse:
        job = await self._repo.get_job_by_id(job_id, user_id=user_id)
        if job is None:
            raise JobNotFoundError(f"Research job '{job_id}' not found")
        if job.status != "completed":
            raise ReportNotReadyError(f"Report not ready; job status is '{job.status}'")

        report = await self._repo.get_report_by_job_id(job.id, user_id=user_id)
        if report is None:
            raise ReportNotFoundError(f"Report for job '{job_id}' not found")
        return ResearchReportResponse.model_validate(report)

    async def resume_job(
        self,
        job_id: UUID,
        body: ResearchResumeRequest,
        *,
        user_id: UUID | None = None,
    ) -> ResearchResumeResponse:
        job = await self._repo.get_job_by_id(job_id, user_id=user_id)
        if job is None:
            raise JobNotFoundError(f"Research job '{job_id}' not found")
        if job.status not in RESUMABLE_STATUSES:
            raise JobNotResumableError(
                f"Job with status '{job.status}' cannot be resumed"
            )

        effective_user_id = user_id or getattr(job, "user_id", None)
        task_id: str | None = None
        if job.status == "waiting_for_approval":
            if body.run_sync:
                await self._runner.resume_job(
                    self._session,
                    job.id,
                    user_id=effective_user_id,
                    approved=body.approved,
                    comment=body.comment,
                )
                await self._repo.refresh(job)
            else:
                job.status = "queued"
                job.error_message = None
                job.retry_count += 1
                await self._repo.commit()
                await self._repo.refresh(job)
                task_id = self._get_enqueue_resume()(
                    job.id,
                    user_id=effective_user_id,
                    approved=body.approved,
                    comment=body.comment,
                )
        else:
            job.status = "queued"
            job.error_message = None
            job.retry_count += 1
            await self._repo.commit()
            await self._repo.refresh(job)
            task_id = self._get_enqueue_execute()(
                job.id, user_id=effective_user_id, require_approval=False
            )

        logger.info("Resumed research job", extra={"job_id": str(job.id)})
        return ResearchResumeResponse(
            job_id=job.id,
            thread_id=job.thread_id,
            status=job.status,
            retry_count=job.retry_count,
            task_id=task_id,
        )

    async def recover_stale_jobs(
        self,
        *,
        user_id: UUID | None = None,
        stale_after_seconds: int | None = None,
    ) -> dict[str, Any]:
        """Recover running jobs orphaned by worker crashes from persistent state."""
        cfg = get_settings()
        timeout_s = (
            stale_after_seconds
            if stale_after_seconds is not None
            else cfg.worker_stale_job_timeout_seconds
        )
        cutoff = datetime.now(timezone.utc) - timedelta(seconds=timeout_s)
        stale_jobs = await self._repo.list_stale_running_jobs(cutoff, user_id=user_id)

        requeued_ids: list[str] = []
        failed_ids: list[str] = []
        for job in stale_jobs:
            if job.retry_count >= cfg.worker_max_recovery_attempts:
                job.status = "failed"
                job.error_message = (
                    f"Worker crash recovery limit exceeded ({cfg.worker_max_recovery_attempts})"
                )
                job.completed_at = datetime.now(timezone.utc)
                self._repo.add_agent_event(
                    job_id=job.id,
                    node_name="worker",
                    event_type="worker_recovery_exhausted",
                    status="failed",
                    error_message=job.error_message,
                )
                failed_ids.append(str(job.id))
            else:
                job.status = "queued"
                job.retry_count += 1
                job.error_message = None
                self._repo.add_agent_event(
                    job_id=job.id,
                    node_name="worker",
                    event_type="worker_crash_recovered",
                    status="queued",
                    input_metadata={"retry_count": job.retry_count},
                )
                requeued_ids.append(str(job.id))

        if stale_jobs:
            await self._repo.commit()
            enqueue_execute = self._get_enqueue_execute()
            for job in stale_jobs:
                if str(job.id) in requeued_ids:
                    enqueue_execute(
                        job.id,
                        user_id=getattr(job, "user_id", None),
                        require_approval=False,
                    )

        return {
            "recovered_count": len(requeued_ids),
            "failed_count": len(failed_ids),
            "requeued_job_ids": requeued_ids,
            "failed_job_ids": failed_ids,
        }

    async def get_thread_history(
        self,
        thread_id: str,
        *,
        user_id: UUID | None = None,
        status: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> ThreadHistoryResponse:
        conversation = await self._repo.get_conversation_for_thread(
            thread_id, user_id=user_id
        )
        if conversation is None:
            raise ThreadNotFoundError(
                f"No research history found for thread '{thread_id}'"
            )

        jobs, total = await self._repo.list_jobs_by_thread_id(
            thread_id, user_id=user_id, status=status, limit=limit, offset=offset
        )
        return ThreadHistoryResponse(
            thread_id=thread_id,
            conversation_id=conversation.id,
            summary=conversation.summary,
            total=total,
            limit=limit,
            offset=offset,
            jobs=[self.to_status_response(job) for job in jobs],
        )

    async def get_season_races(
        self,
        year: int,
        *,
        openf1_service: OpenF1Service | None = None,
    ) -> SeasonRacesResponse:
        """Fetch available Grand Prix Race sessions for a season from OpenF1."""
        try:
            if openf1_service is not None:
                sessions = await openf1_service.get_season_races(year)
            else:
                async with OpenF1Service() as service:
                    sessions = await service.get_season_races(year)
        except OpenF1Error as exc:
            raise ExternalDataError(
                f"Failed to retrieve Grand Prix list for {year}: {exc}"
            ) from exc

        seen_keys: set[str] = set()
        options: list[GrandPrixOption] = []
        for s in sessions:
            value = s.country_name or s.location or s.circuit_short_name
            if not value:
                continue
            dedupe_key = (
                str(s.meeting_key) if s.meeting_key is not None else value.lower()
            )
            if dedupe_key in seen_keys:
                continue
            seen_keys.add(dedupe_key)

            circuit = s.circuit_short_name or s.location
            label = (
                f"{s.country_name} — {circuit}"
                if s.country_name
                and circuit
                and circuit.lower() != s.country_name.lower()
                else value
            )
            options.append(
                GrandPrixOption(
                    session_key=s.session_key,
                    meeting_key=s.meeting_key,
                    country_name=s.country_name,
                    location=s.location,
                    circuit_short_name=s.circuit_short_name,
                    value=value,
                    label=label,
                    date_start=s.date_start,
                )
            )
        return SeasonRacesResponse(year=year, races=options)
