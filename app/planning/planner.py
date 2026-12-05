"""Structured research planner using LLMService with schema validation and fallback."""

from typing import Any

from app.core.logging import get_logger
from app.planning.prompts import (
    RESEARCH_PLANNER_SYSTEM_PROMPT,
    build_research_planner_prompt,
)
from app.planning.schemas import (
    MAX_PLAN_TASKS,
    RawPlannedTask,
    RawResearchPlan,
    ValidatedResearchPlan,
)
from app.planning.validator import (
    PlanValidationError,
    UnsupportedSeasonError,
    validate_research_plan,
    validate_season,
)
from app.services.llm import LLMError, LLMService

logger = get_logger(__name__)


def build_fallback_plan(
    *,
    query: str,
    season: int | None = None,
    reason: str,
) -> ValidatedResearchPlan:
    """Build a deterministic, validated fallback plan when LLM planning fails."""
    lowered = query.lower()
    tasks: list[RawPlannedTask] = []

    if any(
        word in lowered
        for word in (
            "result",
            "winner",
            "won",
            "gap",
            "finish",
            "position",
            "podium",
            "standing",
            "classification",
        )
    ):
        tasks.append(
            RawPlannedTask(
                task_type="driver_comparison",
                description="Retrieve official session classification, positions, and gaps",
                required_data=["session_results", "drivers"],
            )
        )
    if any(word in lowered for word in ("pit", "strategy", "undercut", "overcut")):
        tasks.append(
            RawPlannedTask(
                task_type="strategy_analysis",
                description="Analyze pit stop timing and race strategy",
                required_data=["laps", "pit_stops"],
            )
        )
    if any(
        word in lowered for word in ("tyre", "tire", "compound", "stint", "degradation")
    ):
        tasks.append(
            RawPlannedTask(
                task_type="tyre_analysis",
                description="Compare tyre compounds and stint lengths",
                required_data=["stints", "laps"],
            )
        )
    if any(word in lowered for word in ("weather", "rain", "track temp", "wind")):
        tasks.append(
            RawPlannedTask(
                task_type="weather_impact",
                description="Evaluate track and weather conditions",
                required_data=["weather", "laps"],
            )
        )
    if any(
        word in lowered for word in ("safety car", "vsc", "flag", "penalty", "steward")
    ):
        tasks.append(
            RawPlannedTask(
                task_type="race_control_analysis",
                description="Inspect race control flags and incidents",
                required_data=["race_control", "laps"],
            )
        )

    if not tasks:
        tasks.append(
            RawPlannedTask(
                task_type="pace_analysis",
                description="Analyze lap times and driver race pace",
                required_data=["session", "drivers", "laps"],
            )
        )

    raw_fallback = RawResearchPlan(
        tasks=tasks[:MAX_PLAN_TASKS],
        requires_historical_data=True,
    )
    return validate_research_plan(
        raw_fallback,
        season=season,
        is_fallback=True,
        fallback_reason=reason,
    )


def _inherit_thread_context(
    *,
    season: int | None,
    grand_prix: str | None,
    previous_queries: list[dict[str, Any]] | None,
    previous_results: list[dict[str, Any]] | None,
) -> tuple[int | None, str | None]:
    """Fill missing season or grand_prix on a follow-up from the latest thread turn."""
    eff_season = season
    eff_gp = grand_prix
    history = list(previous_queries or []) + list(previous_results or [])
    for item in reversed(history):
        if eff_season is None and item.get("season") is not None:
            eff_season = int(item["season"])
        if not eff_gp and item.get("grand_prix"):
            eff_gp = str(item["grand_prix"])
        if eff_season is not None and eff_gp:
            break
    return eff_season, eff_gp


class ResearchPlanner:
    """Converts a user's F1 research question into a validated execution plan."""

    def __init__(
        self,
        llm_service: LLMService | None = None,
        *,
        allow_fallback: bool = True,
    ) -> None:
        self._llm = llm_service or LLMService()
        self._allow_fallback = allow_fallback

    async def create_plan(
        self,
        *,
        query: str,
        season: int | None = None,
        grand_prix: str | None = None,
        conversation_summary: str | None = None,
        previous_queries: list[dict[str, Any]] | None = None,
        previous_results: list[dict[str, Any]] | None = None,
    ) -> ValidatedResearchPlan:
        """Generate and validate a structured research plan for a query."""
        effective_season, effective_gp = _inherit_thread_context(
            season=season,
            grand_prix=grand_prix,
            previous_queries=previous_queries,
            previous_results=previous_results,
        )
        # Always enforce season support upfront before invoking the LLM.
        validate_season(effective_season)

        effective_summary = conversation_summary
        if previous_queries or previous_results:
            effective_summary = await self._llm.summarize_conversation(
                previous_queries=previous_queries,
                previous_results=previous_results,
                current_query=query,
                existing_summary=conversation_summary,
                season=effective_season,
                grand_prix=effective_gp,
            )

        user_prompt = build_research_planner_prompt(
            query=query,
            season=effective_season,
            grand_prix=effective_gp,
            conversation_summary=effective_summary,
            previous_queries=previous_queries,
            previous_results=previous_results,
        )

        try:
            raw_plan = await self._llm.complete_json(
                system_prompt=RESEARCH_PLANNER_SYSTEM_PROMPT,
                user_prompt=user_prompt,
                response_schema=RawResearchPlan,
            )
            validated = validate_research_plan(raw_plan, season=effective_season)
            logger.info("Generated validated research plan")
            return validated
        except UnsupportedSeasonError:
            raise
        except (LLMError, PlanValidationError) as exc:
            if not self._allow_fallback:
                raise
            logger.warning(
                "Falling back to deterministic research plan",
                extra={"path": str(exc)},
            )
            return build_fallback_plan(
                query=query,
                season=effective_season,
                reason=str(exc),
            )
