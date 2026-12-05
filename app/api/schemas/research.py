from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ResearchRequest(BaseModel):
    query: str = Field(..., min_length=3, max_length=4000)
    season: int | None = Field(default=None, ge=1950, le=2030)
    grand_prix: str | None = Field(default=None, min_length=1, max_length=150)
    thread_id: str | None = Field(default=None, min_length=1, max_length=255)
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=255)
    require_approval: bool = False
    run_sync: bool = False


class ResearchCreateResponse(BaseModel):
    job_id: UUID
    thread_id: str
    status: str
    task_id: str | None = None
    interrupt: dict[str, Any] | None = None


class ResearchStatusResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    job_id: UUID
    conversation_id: UUID
    thread_id: str
    query: str
    season: int | None = None
    grand_prix: str | None = None
    status: str
    progress: int
    error_message: str | None = None
    retry_count: int
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class ResearchReportResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    job_id: UUID
    title: str
    executive_summary: str | None = None
    report_data: dict[str, Any]
    visual_report: dict[str, Any] | None = None
    markdown_content: str | None = None
    model_name: str | None = None
    token_usage: dict[str, Any] | None = None
    created_at: datetime

    @model_validator(mode="after")
    def _populate_visual_report(self) -> "ResearchReportResponse":
        if self.visual_report is None and isinstance(self.report_data, dict):
            vr = self.report_data.get("visual_report")
            if isinstance(vr, dict):
                self.visual_report = vr
        return self


class ResearchResumeRequest(BaseModel):
    approved: bool = True
    comment: str | None = Field(default=None, max_length=1000)
    run_sync: bool = False


class ResearchResumeResponse(BaseModel):
    job_id: UUID
    thread_id: str
    status: str
    retry_count: int
    task_id: str | None = None


class ThreadHistoryResponse(BaseModel):
    thread_id: str
    conversation_id: UUID
    summary: str | None = None
    total: int
    limit: int
    offset: int
    jobs: list[ResearchStatusResponse]


class GrandPrixOption(BaseModel):
    session_key: int
    meeting_key: int | None = None
    country_name: str | None = None
    location: str | None = None
    circuit_short_name: str | None = None
    value: str
    label: str
    date_start: datetime | None = None


class SeasonRacesResponse(BaseModel):
    year: int
    races: list[GrandPrixOption]


class StaleJobRecoveryResponse(BaseModel):
    recovered_count: int
    failed_count: int
    requeued_job_ids: list[str]
    failed_job_ids: list[str]


class HealthResponse(BaseModel):
    status: str
    database: str
