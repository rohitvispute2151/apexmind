"""Planner and MCP data-retrieval nodes for the ApexMind LangGraph workflow."""

import asyncio
import re
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from typing import Any

from langgraph.types import interrupt

from app.core.config import get_settings
from app.core.logging import get_logger
from app.graph.state import ResearchGraphState
from app.mcp.client import MCPClientError, OpenF1MCPClient
from app.planning.planner import ResearchPlanner
from app.planning.schemas import DATA_TO_MCP_TOOL, ValidatedResearchPlan
from app.services.llm import LLMService

logger = get_logger(__name__)

MCPClientFactory = Callable[[], AbstractAsyncContextManager[OpenF1MCPClient]]


def _match_drivers_in_text(text: str, drivers: list[dict[str, Any]]) -> list[int]:
    lowered = text.lower()
    matched: list[int] = []
    for driver in drivers:
        team = str(driver.get("team_name") or "").lower()
        full_name = str(driver.get("full_name") or "").lower()
        acronym = str(driver.get("name_acronym") or "").lower()
        last_name = full_name.split()[-1] if full_name else ""
        if (
            (team and re.search(rf"\b{re.escape(team)}\b", lowered))
            or (
                last_name
                and len(last_name) >= 3
                and re.search(rf"\b{re.escape(last_name)}\b", lowered)
            )
            or (
                acronym
                and len(acronym) == 3
                and re.search(rf"\b{re.escape(acronym)}\b", lowered)
            )
        ):
            matched.append(int(driver["driver_number"]))
    return list(dict.fromkeys(matched))


def _select_target_drivers(
    query: str,
    drivers: list[dict[str, Any]],
    explicit_drivers: list[int] | None,
    *,
    previous_queries: list[dict[str, Any]] | None = None,
    previous_results: list[dict[str, Any]] | None = None,
) -> list[int]:
    if explicit_drivers:
        return explicit_drivers

    matched = _match_drivers_in_text(query, drivers)
    if matched:
        return matched

    prior_text_parts = [
        str(item.get("query") or "") for item in (previous_queries or [])
    ] + [str(item.get("executive_summary") or "") for item in (previous_results or [])]
    if prior_text_parts:
        prior_matched = _match_drivers_in_text(" ".join(prior_text_parts), drivers)
        if prior_matched:
            return prior_matched

    return [int(d["driver_number"]) for d in drivers[:4] if "driver_number" in d]


def _resolve_season_and_gp(state: ResearchGraphState) -> tuple[int, str]:
    season = state.get("season")
    grand_prix = state.get("grand_prix")
    history = list(state.get("previous_queries") or []) + list(
        state.get("previous_results") or []
    )
    for item in reversed(history):
        if season is None and item.get("season") is not None:
            season = int(item["season"])
        if not grand_prix and item.get("grand_prix"):
            grand_prix = str(item["grand_prix"])
        if season is not None and grand_prix:
            break
    return (season or 2024, grand_prix or state["query"])


async def run_planner_node(
    state: ResearchGraphState,
    *,
    llm_service: LLMService | None = None,
) -> dict[str, Any]:
    """Step 1: Convert the user's question into a validated research plan."""
    planner = ResearchPlanner(llm_service=llm_service)
    previous_queries = state.get("previous_queries") or []
    previous_results = state.get("previous_results") or []
    plan = await planner.create_plan(
        query=state["query"],
        season=state.get("season"),
        grand_prix=state.get("grand_prix"),
        conversation_summary=state.get("conversation_summary"),
        previous_queries=previous_queries,
        previous_results=previous_results,
    )
    cfg = get_settings()
    logger.info("Planner node completed", extra={"path": "planner"})
    updates: dict[str, Any] = {
        "plan": plan.model_dump(mode="json"),
        "retrieval_pass": 0,
        "research_passes": 0,
        "iteration_count": 1,
        "max_iterations": state.get("max_iterations") or cfg.max_graph_iterations,
        "max_research_passes": state.get("max_research_passes")
        or cfg.max_research_passes,
    }
    for reset_key, reset_val in (
        ("approval_decision", None),
        ("retrieved_data", {}),
        ("targeted_data_requests", []),
        ("race_research_output", None),
        ("strategy_analysis_output", None),
        ("tyre_analysis_output", None),
        ("verification_result", None),
        ("final_report", None),
        ("visual_report", None),
    ):
        if reset_key in state:
            updates[reset_key] = reset_val
    return updates


def is_broad_research_pass(plan: ValidatedResearchPlan) -> bool:
    """Identify whether a plan triggers a broad external OpenF1 research pass."""
    unique_data = {req for task in plan.tasks for req in task.required_data}
    return len(plan.tasks) >= 3 or len(unique_data) >= 4


async def approval_gate_node(state: ResearchGraphState) -> dict[str, Any]:
    """Pause with a LangGraph interrupt only when PIT-WALL GATE (require_approval) is ON."""
    plan = ValidatedResearchPlan.model_validate(state["plan"])
    needs_approval = bool(state.get("require_approval"))

    if not needs_approval:
        return {"approval_decision": {"approved": True, "auto_approved": True}}

    planned_tools = sorted({tool for task in plan.tasks for tool in task.mapped_tools})
    human_response = interrupt(
        {
            "type": "research_approval_required",
            "thread_id": state.get("thread_id"),
            "query": state.get("query"),
            "task_count": len(plan.tasks),
            "planned_tools": planned_tools,
            "message": "Approve broad external OpenF1 research pass before execution?",
        }
    )

    if isinstance(human_response, bool):
        approved = human_response
        comment = None
    elif isinstance(human_response, dict):
        approved = bool(human_response.get("approved", False))
        comment = human_response.get("comment")
    else:
        approved = False
        comment = str(human_response) if human_response is not None else None

    return {
        "approval_decision": {
            "approved": approved,
            "comment": comment,
            "auto_approved": False,
        }
    }


def approval_router(state: ResearchGraphState) -> str:
    """Route to retrieval if approved, or terminate cleanly if rejected."""
    decision = state.get("approval_decision") or {}
    if decision.get("approved") is False:
        return "rejected"
    return "retrieve_data"


async def run_retrieve_data_node(
    state: ResearchGraphState,
    *,
    mcp_client_factory: MCPClientFactory = OpenF1MCPClient,
) -> dict[str, Any]:
    """Step 2: Call validated MCP tools based on the research plan and targeted requests."""
    cfg = get_settings()
    max_passes = state.get("max_research_passes") or cfg.max_research_passes
    current_pass = state.get("retrieval_pass", 0)
    iteration_count = state.get("iteration_count", 0) + 1

    plan = ValidatedResearchPlan.model_validate(state["plan"])
    retrieved = dict(state.get("retrieved_data") or {})
    fetched_endpoints: set[str] = set(retrieved.get("fetched_endpoints") or [])
    errors: list[str] = list(retrieved.get("errors") or [])

    if current_pass >= max_passes:
        logger.warning(
            "Maximum research retrieval passes reached; skipping additional retrieval",
            extra={"path": f"pass={current_pass}/{max_passes}"},
        )
        retrieved["errors"] = errors
        retrieved["fetched_endpoints"] = sorted(fetched_endpoints)
        return {
            "retrieved_data": retrieved,
            "retrieval_pass": current_pass,
            "iteration_count": iteration_count,
            "targeted_data_requests": [],
        }

    requested_data: set[str] = set()
    for task in plan.tasks:
        requested_data.update(task.required_data)
    for req in state.get("targeted_data_requests") or []:
        if req in DATA_TO_MCP_TOOL:
            requested_data.add(req)

    # Ensure mapped tools from the plan are honored strictly via allowlist.
    allowed_tools = {DATA_TO_MCP_TOOL[req] for req in requested_data}

    season, grand_prix = _resolve_season_and_gp(state)

    try:
        async with mcp_client_factory() as client:
            if hasattr(client, "set_allowed_tools"):
                client.set_allowed_tools(
                    allowed_tools | {"find_race_session", "get_session_drivers"}
                )
            await client.discover_tools()

            session_dict = retrieved.get("session")
            if session_dict is None:
                try:
                    session = await client.find_race_session(season, grand_prix)
                    session_dict = session.model_dump(mode="json")
                    retrieved["session"] = session_dict
                    fetched_endpoints.add("/sessions")
                except MCPClientError as exc:
                    errors.append(f"find_race_session failed: {exc}")
                    retrieved["errors"] = errors
                    retrieved["fetched_endpoints"] = sorted(fetched_endpoints)
                    return {
                        "retrieved_data": retrieved,
                        "retrieval_pass": current_pass + 1,
                        "iteration_count": iteration_count,
                        "targeted_data_requests": [],
                    }

            session_key = int(session_dict["session_key"])

            drivers_list = retrieved.get("drivers")
            if drivers_list is None:
                try:
                    drivers = await client.get_session_drivers(session_key)
                    drivers_list = [d.model_dump(mode="json") for d in drivers]
                    retrieved["drivers"] = drivers_list
                    fetched_endpoints.add("/drivers")
                except MCPClientError as exc:
                    errors.append(f"get_session_drivers failed: {exc}")
                    drivers_list = []
                    retrieved["drivers"] = drivers_list

            target_drivers = _select_target_drivers(
                state["query"],
                drivers_list,
                state.get("driver_numbers"),
                previous_queries=state.get("previous_queries"),
                previous_results=state.get("previous_results"),
            )
            retrieved["target_driver_numbers"] = target_drivers

            if (
                "get_session_results" in allowed_tools
                and "session_results" not in retrieved
                and hasattr(client, "get_session_results")
            ):
                try:
                    results = await client.get_session_results(session_key)
                    retrieved["session_results"] = [
                        r.model_dump(mode="json") for r in results
                    ]
                    fetched_endpoints.add("/session_result")
                except MCPClientError as exc:
                    errors.append(f"get_session_results failed: {exc}")

            if "get_driver_laps" in allowed_tools:
                laps_by_driver: dict[str, list[dict[str, Any]]] = dict(
                    retrieved.get("laps") or {}
                )
                missing_lap_drivers = [
                    drv for drv in target_drivers if str(drv) not in laps_by_driver
                ]
                for drv in missing_lap_drivers:
                    try:
                        laps = await client.get_driver_laps(session_key, drv)
                        laps_by_driver[str(drv)] = [
                            lap.model_dump(mode="json") for lap in laps
                        ]
                    except MCPClientError as exc:
                        errors.append(f"get_driver_laps({drv}) failed: {exc}")
                if laps_by_driver:
                    retrieved["laps"] = laps_by_driver
                    fetched_endpoints.add("/laps")

            if "get_stints" in allowed_tools:
                stints_by_driver: dict[str, list[dict[str, Any]]] = dict(
                    retrieved.get("stints") or {}
                )
                missing_stint_drivers = [
                    drv for drv in target_drivers if str(drv) not in stints_by_driver
                ]
                for drv in missing_stint_drivers:
                    try:
                        stints = await client.get_stints(session_key, drv)
                        stints_by_driver[str(drv)] = [
                            s.model_dump(mode="json") for s in stints
                        ]
                    except MCPClientError as exc:
                        errors.append(f"get_stints({drv}) failed: {exc}")
                if stints_by_driver:
                    retrieved["stints"] = stints_by_driver
                    fetched_endpoints.add("/stints")

            if "get_pit_stops" in allowed_tools and "pit_stops" not in retrieved:
                try:
                    pits = await client.get_pit_stops(session_key)
                    retrieved["pit_stops"] = [p.model_dump(mode="json") for p in pits]
                    fetched_endpoints.add("/pit")
                except MCPClientError as exc:
                    errors.append(f"get_pit_stops failed: {exc}")

            if (
                "get_race_control_messages" in allowed_tools
                and "race_control" not in retrieved
            ):
                try:
                    rc = await client.get_race_control_messages(session_key)
                    retrieved["race_control"] = [m.model_dump(mode="json") for m in rc]
                    fetched_endpoints.add("/race_control")
                except MCPClientError as exc:
                    errors.append(f"get_race_control_messages failed: {exc}")

            if "get_weather" in allowed_tools and "weather" not in retrieved:
                try:
                    weather = await client.get_weather(session_key)
                    retrieved["weather"] = [w.model_dump(mode="json") for w in weather]
                    fetched_endpoints.add("/weather")
                except MCPClientError as exc:
                    errors.append(f"get_weather failed: {exc}")
    except (MCPClientError, TimeoutError, asyncio.TimeoutError, OSError) as exc:
        logger.warning(
            "MCP unavailable during data retrieval; falling back to controlled synthesis",
            extra={"path": str(exc)},
        )
        retrieved["mcp_unavailable"] = True
        errors.append(f"mcp_unavailable: {exc}")

    retrieved["errors"] = errors
    retrieved["fetched_endpoints"] = sorted(fetched_endpoints)

    return {
        "retrieved_data": retrieved,
        "retrieval_pass": current_pass + 1,
        "iteration_count": iteration_count,
        "targeted_data_requests": [],
    }
