# app/db/models/research_evidence.py

import uuid

from datetime import datetime
from decimal import Decimal
from sqlalchemy import (
    String, Text, DateTime, ForeignKey,
    Numeric, CheckConstraint, func
)
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.models.base import Base


class ResearchEvidence(Base):
    __tablename__ = "research_evidence"

    __table_args__ = (
        CheckConstraint(
            "confidence IS NULL OR "
            "(confidence >= 0 AND confidence <= 1)",
            name="ck_research_evidence_confidence"
        ),
        CheckConstraint(
            "verification_status IN "
            "('pending', 'verified', 'unsupported', 'conflicting')",
            name="ck_research_evidence_status"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4
    )

    report_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("research_reports.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    claim: Mapped[str] = mapped_column(
        Text,
        nullable=False
    )

    source_name: Mapped[str] = mapped_column(
        String(100),
        nullable=False
    )

    source_endpoint: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True
    )

    source_reference: Mapped[dict | None] = mapped_column(
        JSONB,
        nullable=True
    )

    supporting_data: Mapped[dict | None] = mapped_column(
        JSONB,
        nullable=True
    )

    confidence: Mapped[Decimal | None] = mapped_column(
        Numeric(4, 3),
        nullable=True
    )

    verification_status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="pending",
        server_default="pending"
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )

    report: Mapped["ResearchReport"] = relationship(
        back_populates="evidence"
    )