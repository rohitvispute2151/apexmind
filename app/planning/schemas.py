from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

TaskType = Literal[
    "strategy_analysis",
    "tyre_analysis",
    "pace_analysis",
    "weather_impact",
    "race_control_analysis",
    "driver_comparison",
]

DataRequirement = Literal[
    "session",
    "session_results",
    "drivers",
    "laps",
    "stints",
    "pit_stops",
    "race_control",
    "weather",
]

ALLOWED_TASK_TYPES: tuple[str, ...] = (
    "strategy_analysis",
    "tyre_analysis",
    "pace_analysis",
    "weather_impact",
    "race_control_analysis",
    "driver_comparison",
)

ALLOWED_DATA_REQUIREMENTS: tuple[str, ...] = (
    "session",
    "session_results",
    "drivers",
    "laps",
    "stints",
    "pit_stops",
    "race_control",
    "weather",
)

DATA_TO_MCP_TOOL: dict[str, str] = {
    "session": "find_race_session",
    "session_results": "get_session_results",
    "drivers": "get_session_drivers",
    "laps": "get_driver_laps",
    "stints": "get_stints",
    "pit_stops": "get_pit_stops",
    "race_control": "get_race_control_messages",
    "weather": "get_weather",
}

MIN_SUPPORTED_SEASON = 2023
MAX_SUPPORTED_SEASON = 2026
MAX_PLAN_TASKS = 5


class RawPlannedTask(BaseModel):
    """Unvalidated task structure returned directly by the LLM."""

    model_config = ConfigDict(extra="ignore")

    task_type: str
    description: str
    required_data: list[str] = Field(default_factory=list)


class RawResearchPlan(BaseModel):
    """Unvalidated research plan returned directly by the LLM."""

    model_config = ConfigDict(extra="ignore")

    tasks: list[RawPlannedTask] = Field(default_factory=list)
    requires_historical_data: bool = True


class ValidatedTask(BaseModel):
    """Validated research task with deterministic MCP tool mapping."""

    model_config = ConfigDict(extra="forbid")

    task_type: TaskType
    description: str = Field(..., min_length=3, max_length=500)
    required_data: list[DataRequirement] = Field(..., min_length=1)
    mapped_tools: list[str] = Field(..., min_length=1)


class ValidatedResearchPlan(BaseModel):
    """Validated research plan safe for downstream execution."""

    model_config = ConfigDict(extra="forbid")

    tasks: list[ValidatedTask] = Field(..., min_length=1, max_length=MAX_PLAN_TASKS)
    requires_historical_data: bool = True
    is_fallback: bool = False
    fallback_reason: str | None = None
