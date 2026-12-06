# app/db/models/research_job.py

import uuid

from datetime import datetime
from sqlalchemy import (
    String, Text, Integer, SmallInteger,
    DateTime, ForeignKey, JSON, CheckConstraint,
    UniqueConstraint, func
)
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.models.base import Base


class ResearchJob(Base):
    __tablename__ = "research_jobs"

    __table_args__ = (
        CheckConstraint(
            "status IN ('queued', 'running', "
            "'waiting_for_approval', 'completed', "
            "'failed', 'cancelled')",
            name="ck_research_jobs_status"
        ),
        CheckConstraint(
            "progress >= 0 AND progress <= 100",
            name="ck_research_jobs_progress"
        ),
        CheckConstraint(
            "retry_count >= 0",
            name="ck_research_jobs_retry_count"
        ),
        UniqueConstraint(
            "user_id",
            "idempotency_key",
            name="uq_research_jobs_user_idempotency_key"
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
        index=True
    )

    conversation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    thread_id: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        index=True
    )

    query: Mapped[str] = mapped_column(
        Text,
        nullable=False
    )

    season: Mapped[int | None] = mapped_column(
        SmallInteger,
        nullable=True
    )

    grand_prix: Mapped[str | None] = mapped_column(
        String(150),
        nullable=True
    )

    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="queued",
        server_default="queued",
        index=True
    )

    progress: Mapped[int] = mapped_column(
        Integer,
        default=0,
        server_default="0",
        nullable=False
    )

    research_plan: Mapped[dict | None] = mapped_column(
        JSONB,
        nullable=True
    )

    error_message: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    retry_count: Mapped[int] = mapped_column(
        Integer,
        default=0,
        server_default="0",
        nullable=False
    )

    idempotency_key: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True
    )

    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )

    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False
    )

    user: Mapped["User"] = relationship(
        back_populates="jobs"
    )

    conversation: Mapped["Conversation"] = relationship(
        back_populates="jobs"
    )

    report: Mapped["ResearchReport | None"] = relationship(
        back_populates="job",
        uselist=False,
        cascade="all, delete-orphan"
    )

    events: Mapped[list["AgentEvent"]] = relationship(
        back_populates="job",
        cascade="all, delete-orphan"
    )