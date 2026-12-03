from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ResearchRequest(BaseModel):
    query: str = Field(..., min_length=3, max_length=4000)
    season: int | None = Field(default=None, ge=1950, le=2030)
    grand_prix: str | None = Field(default=None, min_length=1, max_length=150)
    thread_id: str = Field(..., min_length=1, max_length=255)
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=255)


class ResearchCreateResponse(BaseModel):
    job_id: UUID
    status: str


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
    markdown_content: str | None = None
    model_name: str | None = None
    token_usage: dict[str, Any] | None = None
    created_at: datetime


class ResearchResumeResponse(BaseModel):
    job_id: UUID
    status: str
    retry_count: int


class HealthResponse(BaseModel):
    status: str
    database: str
