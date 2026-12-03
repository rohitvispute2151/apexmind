"""Validation layer between the LLM research planner and tool execution."""

from app.planning.schemas import (
    ALLOWED_DATA_REQUIREMENTS,
    ALLOWED_TASK_TYPES,
    DATA_TO_MCP_TOOL,
    MAX_PLAN_TASKS,
    MAX_SUPPORTED_SEASON,
    MIN_SUPPORTED_SEASON,
    RawResearchPlan,
    ValidatedResearchPlan,
    ValidatedTask,
)


class PlanValidationError(Exception):
    """Base exception raised when a research plan fails policy validation."""


class UnsupportedSeasonError(PlanValidationError):
    """Raised when the requested F1 season is outside the supported range."""


class InvalidTaskTypeError(PlanValidationError):
    """Raised when a task specifies an unknown or disallowed task_type."""


class TaskLimitExceededError(PlanValidationError):
    """Raised when a plan has 0 tasks or exceeds MAX_PLAN_TASKS."""


class InvalidDataRequirementError(PlanValidationError):
    """Raised when a task has missing or disallowed required_data entries."""


def validate_season(season: int | None) -> None:
    """Reject seasons outside the supported OpenF1 telemetry window."""
    if season is None:
        return
    if season < MIN_SUPPORTED_SEASON or season > MAX_SUPPORTED_SEASON:
        raise UnsupportedSeasonError(
            f"Season {season} is not supported; supported seasons are "
            f"{MIN_SUPPORTED_SEASON}-{MAX_SUPPORTED_SEASON}"
        )


def validate_research_plan(
    raw_plan: RawResearchPlan,
    *,
    season: int | None = None,
    max_tasks: int = MAX_PLAN_TASKS,
    is_fallback: bool = False,
    fallback_reason: str | None = None,
) -> ValidatedResearchPlan:
    """Validate an unvalidated LLM plan and map data requirements to allowlisted MCP tools."""
    validate_season(season)

    if not raw_plan.tasks:
        raise TaskLimitExceededError("Research plan must contain at least 1 task")
    if len(raw_plan.tasks) > max_tasks:
        raise TaskLimitExceededError(
            f"Research plan has {len(raw_plan.tasks)} tasks, exceeding limit of {max_tasks}"
        )

    validated_tasks: list[ValidatedTask] = []
    for index, raw_task in enumerate(raw_plan.tasks):
        if raw_task.task_type not in ALLOWED_TASK_TYPES:
            raise InvalidTaskTypeError(
                f"Task {index} has unknown task_type '{raw_task.task_type}'"
            )

        if not raw_task.required_data:
            raise InvalidDataRequirementError(
                f"Task {index} ('{raw_task.task_type}') must specify at least one data requirement"
            )

        invalid_data = [
            req for req in raw_task.required_data if req not in ALLOWED_DATA_REQUIREMENTS
        ]
        if invalid_data:
            raise InvalidDataRequirementError(
                f"Task {index} has invalid data requirements: {invalid_data}"
            )

        # Deduplicate while preserving order and map strictly to allowlisted MCP tools.
        deduped_data = list(dict.fromkeys(raw_task.required_data))
        mapped_tools = list(
            dict.fromkeys(DATA_TO_MCP_TOOL[req] for req in deduped_data)
        )

        description = raw_task.description.strip()
        if len(description) < 3:
            description = f"Execute {raw_task.task_type.replace('_', ' ')}"

        validated_tasks.append(
            ValidatedTask(
                task_type=raw_task.task_type,  # type: ignore[arg-type]
                description=description[:500],
                required_data=deduped_data,  # type: ignore[arg-type]
                mapped_tools=mapped_tools,
            )
        )

    return ValidatedResearchPlan(
        tasks=validated_tasks,
        requires_historical_data=raw_plan.requires_historical_data,
        is_fallback=is_fallback,
        fallback_reason=fallback_reason,
    )
