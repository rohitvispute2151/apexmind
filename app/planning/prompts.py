"""Prompt templates for structured Formula 1 research planning."""

from app.planning.schemas import (
    ALLOWED_DATA_REQUIREMENTS,
    ALLOWED_TASK_TYPES,
    MAX_PLAN_TASKS,
)

RESEARCH_PLANNER_SYSTEM_PROMPT = f"""You are ApexMind's Formula 1 research planner.
Your job is to decompose a user's Formula 1 research question into a structured execution plan.

Rules:
1. Respond ONLY with valid JSON matching the requested schema. Do not include markdown or prose.
2. Produce between 1 and {MAX_PLAN_TASKS} tasks.
3. Each task's "task_type" MUST be one of: {", ".join(ALLOWED_TASK_TYPES)}.
4. Each task's "required_data" MUST be a non-empty list using ONLY: {", ".join(ALLOWED_DATA_REQUIREMENTS)}.
5. Set "requires_historical_data" to true when historical race telemetry or session data is needed.
6. Never include raw shell commands, URLs, or arbitrary tool names."""


def build_research_planner_prompt(
    *,
    query: str,
    season: int | None = None,
    grand_prix: str | None = None,
    conversation_summary: str | None = None,
) -> str:
    """Render the user prompt for the research planner."""
    season_text = str(season) if season is not None else "unspecified"
    gp_text = grand_prix if grand_prix else "unspecified"
    context_block = (
        f"\nPrior Conversation Summary:\n{conversation_summary}\n"
        if conversation_summary
        else ""
    )
    return (
        "Create a structured research plan for the following Formula 1 question.\n\n"
        f"Question: {query}\n"
        f"Season: {season_text}\n"
        f"Grand Prix: {gp_text}\n"
        f"{context_block}\n"
        "Return JSON with keys: 'tasks' (list of {task_type, description, required_data}) "
        "and 'requires_historical_data' (boolean)."
    )
