"""Pydantic schemas for the deterministic facts pack and LLM visual narrative."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class VisualKPIs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_key: int | None = None
    season: int | None = None
    grand_prix: str | None = None
    total_laps: int | None = None
    total_pit_stops: int = 0
    verified_claims_count: int = 0
    unsupported_claims_count: int = 0
    confidence_label: str = "insufficient_evidence"
    best_lap_driver: str | None = None
    best_lap_s: float | None = None


class VisualPitStop(BaseModel):
    model_config = ConfigDict(extra="forbid")

    driver_code: str
    driver_number: int | None = None
    team: str
    lap: int
    duration_s: float | None = None
    evidence_id: int | None = None


class VisualStint(BaseModel):
    model_config = ConfigDict(extra="forbid")

    driver_code: str
    driver_number: int | None = None
    team: str
    stint_no: int = Field(..., ge=1)
    compound: str
    lap_start: int = Field(..., ge=1)
    lap_end: int = Field(..., ge=1)
    lap_count: int = Field(..., ge=1)
    clean_avg_s: float | None = None
    clean_lap_count: int = 0
    late_minus_early_s: float | None = None
    degradation_flag: Literal[
        "possible_degradation", "no_clear_signal", "insufficient_laps"
    ] = "no_clear_signal"
    evidence_id: int | None = None


class VisualBestLap(BaseModel):
    model_config = ConfigDict(extra="forbid")

    driver: str
    team: str
    lap: int | None = None
    time_s: float
    laps_completed: int | None = None


class VisualTeamDerived(BaseModel):
    model_config = ConfigDict(extra="forbid")

    team: str
    drivers: list[str] = Field(default_factory=list)
    first_stop_lap: int | None = None
    mean_first_stint_laps: float | None = None
    pit_stop_count: int = 0
    mean_pit_duration_s: float | None = None
    compound_clean_avg_s: dict[str, float] = Field(default_factory=dict)


class VisualDerivedComparisons(BaseModel):
    model_config = ConfigDict(extra="forbid")

    teams: list[VisualTeamDerived] = Field(default_factory=list)
    first_stop_gap_laps: int | None = None
    first_stop_leader_team: str | None = None
    fastest_team_pit_avg_s: dict[str, float] = Field(default_factory=dict)


class VisualEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lap: int | None = None
    category: str
    summary: str
    evidence_id: int | None = None


class VisualAnswerablePart(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question_part: str
    covered: bool
    reason: str


class VisualResultEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    position: int | None = None
    driver_code: str
    driver_number: int
    team: str
    duration: float | list[float | None] | None = None
    gap_to_leader: float | int | str | list[float | int | str | None] | None = None
    number_of_laps: int | None = None
    status_flag: str = "FINISHED"
    evidence_id: int | None = None


class VisualFactsPack(BaseModel):
    """Deterministic facts pack computed strictly in Python with zero LLM arithmetic."""

    model_config = ConfigDict(extra="forbid")

    kpis: VisualKPIs
    pit_stops: list[VisualPitStop] = Field(default_factory=list)
    stints: list[VisualStint] = Field(default_factory=list)
    best_laps: list[VisualBestLap] = Field(default_factory=list)
    results: list[VisualResultEntry] = Field(default_factory=list)
    derived: VisualDerivedComparisons = Field(default_factory=VisualDerivedComparisons)
    events: list[VisualEvent] = Field(default_factory=list)
    data_quality_flags: list[str] = Field(default_factory=list)
    answerable_parts: list[VisualAnswerablePart] = Field(default_factory=list)


class Evidenced(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(..., min_length=3, max_length=220)
    evidence_ids: list[int] = Field(..., min_length=1)


class Takeaway(Evidenced):
    title: str = Field(..., min_length=3, max_length=60)
    severity: Literal["decisive", "significant", "minor", "info"]
    favours: str | None = None


class Moment(Evidenced):
    lap: int | None = None
    title: str = Field(..., min_length=3, max_length=60)
    rank: int = Field(..., ge=1)


class StintInsight(Evidenced):
    driver_code: str
    stint_no: int = Field(..., ge=1)


class VisualNarrative(BaseModel):
    """Structured narrative returned by the LLM and validated against VisualFactsPack."""

    model_config = ConfigDict(extra="forbid")

    verdict_headline: str = Field(..., min_length=3, max_length=90)
    verdict_summary: str = Field(..., min_length=10, max_length=400)
    takeaways: list[Takeaway] = Field(..., min_length=3, max_length=5)
    team_comparison: Evidenced
    tyre_insights: list[StintInsight] = Field(default_factory=list)
    decisive_moments: list[Moment] = Field(default_factory=list, max_length=5)
    unanswered: list[str] = Field(default_factory=list)
    data_quality_notes: list[str] = Field(default_factory=list)
    follow_up_questions: list[str] = Field(..., min_length=2, max_length=3)


class GroundingSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    passed: bool
    issues: list[str] = Field(default_factory=list)


class VisualReport(BaseModel):
    """Top-level visual report payload persisted alongside the deterministic report."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    status: Literal["ready", "fallback"]
    fallback_reason: str | None = None
    generated_at: str
    model: str | None = None
    facts: VisualFactsPack
    narrative: VisualNarrative | None = None
    grounding: GroundingSummary
