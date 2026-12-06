# app/db/models/research_report.py

import uuid

from datetime import datetime
from sqlalchemy import (
    String, Text, DateTime, ForeignKey, UniqueConstraint, func
)
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.models.base import Base


class ResearchReport(Base):
    __tablename__ = "research_reports"

    __table_args__ = (
        UniqueConstraint(
            "job_id",
            name="uq_research_reports_job_id"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    job_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("research_jobs.id", ondelete="CASCADE"),
        nullable=False
    )

    title: Mapped[str] = mapped_column(
        String(255),
        nullable=False
    )

    executive_summary: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    report_data: Mapped[dict] = mapped_column(
        JSONB,
        nullable=False
    )

    markdown_content: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    model_name: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True
    )

    token_usage: Mapped[dict | None] = mapped_column(
        JSONB,
        nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )

    user: Mapped["User"] = relationship(
        back_populates="reports"
    )

    job: Mapped["ResearchJob"] = relationship(
        back_populates="report"
    )

    evidence: Mapped[list["ResearchEvidence"]] = relationship(
        back_populates="report",
        cascade="all, delete-orphan"
    )