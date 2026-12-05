"""Pydantic schemas for LangGraph analysts, evidence verification, and final report."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


UncertaintyLabel = Literal[
    "high_confidence",
    "moderate_confidence",
    "low_confidence",
    "insufficient_evidence",
]


class ClaimEvidence(BaseModel):
    """Factual claim tied to a specific retrieved OpenF1 source and data payload."""

    model_config = ConfigDict(extra="forbid")

    claim: str = Field(..., min_length=3)
    analyst: Literal["race_researcher", "strategy_analyst", "tyre_analyst"]
    source_name: str = "openf1"
    source_endpoint: str
    session_key: int | None = None
    source_reference: dict[str, Any] = Field(default_factory=dict)
    supporting_data: dict[str, Any] = Field(default_factory=dict)
    confidence: float = Field(default=0.8, ge=0.0, le=1.0)
    verification_status: Literal[
        "pending", "verified", "unsupported", "conflicting"
    ] = "pending"
    uncertainty_label: Literal["low", "moderate", "high"] = "moderate"
    verification_note: str | None = None


class AnalystOutput(BaseModel):
    """Structured output produced by a specialized analyst node."""

    model_config = ConfigDict(extra="forbid")

    analyst: Literal["race_researcher", "strategy_analyst", "tyre_analyst"]
    summary: str
    findings: list[str] = Field(default_factory=list)
    timeline: list[str] = Field(default_factory=list)
    claims: list[ClaimEvidence] = Field(default_factory=list)
    data_gaps: list[str] = Field(default_factory=list)
    caveats: list[str] = Field(default_factory=list)


class VerificationResult(BaseModel):
    """Deterministic verification summary across all analyst claims."""

    model_config = ConfigDict(extra="forbid")

    verified_claims: list[ClaimEvidence] = Field(default_factory=list)
    unsupported_claims: list[ClaimEvidence] = Field(default_factory=list)
    missing_data: list[str] = Field(default_factory=list)
    needs_additional_research: bool = False
    targeted_data_requests: list[str] = Field(default_factory=list)
    uncertainty_label: UncertaintyLabel = "insufficient_evidence"
    uncertainty_reason: str | None = None
    notes: list[str] = Field(default_factory=list)


class FinalResearchReport(BaseModel):
    """Structured final research report synthesized from verified findings."""

    model_config = ConfigDict(extra="forbid")

    title: str
    executive_summary: str
    race_context: str
    team_strategy_comparison: str
    tyre_and_stint_analysis: str
    decisive_strategic_moments: list[str] = Field(default_factory=list)
    supporting_evidence: list[ClaimEvidence] = Field(default_factory=list)
    limitations_and_uncertainties: list[str] = Field(default_factory=list)
    uncertainty_label: UncertaintyLabel = "insufficient_evidence"
    uncertainty_reason: str | None = None
    markdown_content: str
    visual_report: dict[str, Any] | None = None
