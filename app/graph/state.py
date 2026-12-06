"""LangGraph state definition with isolated keys for parallel analyst outputs."""

from typing import Any, TypedDict


class ResearchGraphState(TypedDict, total=False):
    """Shared state passed across the ApexMind LangGraph workflow."""

    # Inputs
    query: str
    season: int | None
    grand_prix: str | None
    thread_id: str
    user_id: str
    driver_numbers: list[int]
    conversation_summary: str | None
    previous_queries: list[dict[str, Any]]
    previous_results: list[dict[str, Any]]
    require_approval: bool

    # Planner & approval gate output
    plan: dict[str, Any]
    approval_decision: dict[str, Any] | None

    # Retrieval state
    retrieved_data: dict[str, Any]
    retrieval_pass: int
    targeted_data_requests: list[str]

    # Parallel analyst outputs (separate keys prevent concurrent write conflicts)
    race_research_output: dict[str, Any]
    strategy_analysis_output: dict[str, Any]
    tyre_analysis_output: dict[str, Any]

    # Verification & bounded loop tracking
    verification_result: dict[str, Any]
    research_passes: int
    iteration_count: int
    max_iterations: int
    max_research_passes: int

    # Final synthesized report & optional visual briefing
    final_report: dict[str, Any]
    visual_report: dict[str, Any] | None
