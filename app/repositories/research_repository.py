"""Database repository encapsulating all SQLAlchemy queries and persistence."""

from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    AgentEvent,
    Conversation,
    ResearchEvidence,
    ResearchJob,
    ResearchReport,
)


class ResearchRepository:
    """Repository for Conversation, ResearchJob, ResearchReport, ResearchEvidence, and AgentEvent."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_job_by_id(self, job_id: UUID) -> ResearchJob | None:
        return await self._session.get(ResearchJob, job_id)

    async def get_job_by_idempotency_key(
        self, idempotency_key: str
    ) -> ResearchJob | None:
        return await self._session.scalar(
            select(ResearchJob).where(
                ResearchJob.idempotency_key == idempotency_key
            )
        )

    async def get_conversation_by_id(
        self, conversation_id: UUID
    ) -> Conversation | None:
        return await self._session.get(Conversation, conversation_id)

    async def get_or_create_conversation_for_thread(
        self, thread_id: str, title: str
    ) -> Conversation:
        conversation_id = await self._session.scalar(
            select(ResearchJob.conversation_id)
            .where(ResearchJob.thread_id == thread_id)
            .limit(1)
        )
        if conversation_id is not None:
            existing = await self._session.get(Conversation, conversation_id)
            if existing is not None:
                return existing

        conversation = Conversation(title=title[:255])
        self._session.add(conversation)
        await self._session.flush()
        return conversation

    async def create_job(
        self,
        *,
        conversation_id: UUID,
        thread_id: str,
        query: str,
        season: int | None,
        grand_prix: str | None,
        idempotency_key: str | None,
        status: str = "queued",
    ) -> ResearchJob:
        job = ResearchJob(
            conversation_id=conversation_id,
            thread_id=thread_id,
            query=query,
            season=season,
            grand_prix=grand_prix,
            idempotency_key=idempotency_key,
            status=status,
        )
        self._session.add(job)
        await self._session.flush()
        return job

    async def get_report_by_job_id(self, job_id: UUID) -> ResearchReport | None:
        return await self._session.scalar(
            select(ResearchReport).where(ResearchReport.job_id == job_id)
        )

    async def save_report_with_evidence(
        self,
        *,
        job_id: UUID,
        final_report: dict[str, Any],
    ) -> ResearchReport:
        existing = await self.get_report_by_job_id(job_id)
        if existing is not None:
            return existing

        report_row = ResearchReport(
            job_id=job_id,
            title=final_report["title"][:255],
            executive_summary=final_report.get("executive_summary"),
            report_data=final_report,
            markdown_content=final_report.get("markdown_content"),
        )
        self._session.add(report_row)
        await self._session.flush()

        for ev in final_report.get("supporting_evidence") or []:
            conf = ev.get("confidence")
            self._session.add(
                ResearchEvidence(
                    report_id=report_row.id,
                    claim=ev["claim"],
                    source_name=ev.get("source_name", "openf1"),
                    source_endpoint=ev.get("source_endpoint"),
                    source_reference=ev.get("source_reference"),
                    supporting_data=ev.get("supporting_data"),
                    confidence=(
                        Decimal(str(round(float(conf), 3)))
                        if conf is not None
                        else None
                    ),
                    verification_status=ev.get("verification_status", "verified"),
                )
            )
        return report_row

    def add_agent_event(
        self,
        *,
        job_id: UUID,
        node_name: str,
        event_type: str,
        status: str,
        input_metadata: dict[str, Any] | None = None,
        output_metadata: dict[str, Any] | None = None,
        error_message: str | None = None,
    ) -> None:
        self._session.add(
            AgentEvent(
                job_id=job_id,
                node_name=node_name,
                event_type=event_type,
                status=status,
                input_metadata=input_metadata,
                output_metadata=output_metadata,
                error_message=error_message,
            )
        )

    async def list_jobs_by_thread_id(
        self,
        thread_id: str,
        *,
        status: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[ResearchJob], int]:
        filters = [ResearchJob.thread_id == thread_id]
        if status is not None:
            filters.append(ResearchJob.status == status)

        total = int(
            await self._session.scalar(
                select(func.count()).select_from(ResearchJob).where(*filters)
            )
            or 0
        )
        result = await self._session.scalars(
            select(ResearchJob)
            .where(*filters)
            .order_by(ResearchJob.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(result.all()), total

    async def list_completed_thread_turns(
        self,
        thread_id: str,
        *,
        exclude_job_id: UUID | None = None,
        limit: int = 5,
    ) -> list[tuple[ResearchJob, ResearchReport | None]]:
        """Return prior completed jobs and their reports on a thread, oldest-to-newest."""
        filters = [
            ResearchJob.thread_id == thread_id,
            ResearchJob.status == "completed",
        ]
        if exclude_job_id is not None:
            filters.append(ResearchJob.id != exclude_job_id)

        jobs_result = await self._session.scalars(
            select(ResearchJob)
            .where(*filters)
            .order_by(ResearchJob.created_at.desc())
            .limit(limit)
        )
        jobs = list(reversed(list(jobs_result.all())))
        if not jobs:
            return []

        job_ids = [j.id for j in jobs]
        reports_result = await self._session.scalars(
            select(ResearchReport).where(ResearchReport.job_id.in_(job_ids))
        )
        reports_by_job = {r.job_id: r for r in reports_result.all()}
        return [(j, reports_by_job.get(j.id)) for j in jobs]

    async def get_conversation_for_thread(
        self, thread_id: str
    ) -> Conversation | None:
        conversation_id = await self._session.scalar(
            select(ResearchJob.conversation_id)
            .where(ResearchJob.thread_id == thread_id)
            .limit(1)
        )
        if conversation_id is None:
            return None
        return await self._session.get(Conversation, conversation_id)

    async def list_stale_running_jobs(
        self, stale_before: datetime, *, limit: int = 50
    ) -> list[ResearchJob]:
        result = await self._session.scalars(
            select(ResearchJob)
            .where(
                ResearchJob.status == "running",
                ResearchJob.updated_at < stale_before,
            )
            .order_by(ResearchJob.updated_at.asc())
            .limit(limit)
        )
        return list(result.all())

    async def commit(self) -> None:
        await self._session.commit()

    async def rollback(self) -> None:
        await self._session.rollback()

    async def refresh(self, instance: object) -> None:
        await self._session.refresh(instance)
