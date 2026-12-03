"""Complete LangGraph multi-agent research workflow with parallel analysts and bounded verification."""

from functools import partial
from langgraph.graph import END, START, StateGraph
from app.graph.analysts import (
    race_researcher_node,
    strategy_analyst_node,
    tyre_analyst_node,
)
from app.graph.nodes import (
    MCPClientFactory,
    run_planner_node,
    run_retrieve_data_node,
)
from app.graph.state import ResearchGraphState
from app.graph.synthesizer import synthesize_report_node
from app.graph.verifier import evidence_verifier_node, verification_router
from app.mcp.client import OpenF1MCPClient
from app.services.llm import LLMService


def build_research_graph(
    *,
    llm_service: LLMService | None = None,
    mcp_client_factory: MCPClientFactory = OpenF1MCPClient,
):
    """Compile and return the ApexMind LangGraph research workflow."""
    graph = StateGraph(ResearchGraphState)

    graph.add_node("planner", partial(run_planner_node, llm_service=llm_service))
    graph.add_node(
        "retrieve_data",
        partial(run_retrieve_data_node, mcp_client_factory=mcp_client_factory),
    )
    graph.add_node("race_researcher", race_researcher_node)
    graph.add_node("strategy_analyst", strategy_analyst_node)
    graph.add_node("tyre_analyst", tyre_analyst_node)
    graph.add_node("evidence_verifier", evidence_verifier_node)
    graph.add_node("synthesize_report", synthesize_report_node)

    # Step 1 -> Step 2
    graph.add_edge(START, "planner")
    graph.add_edge("planner", "retrieve_data")

    # Step 4: Fan-out to three parallel analysts using separate state keys
    graph.add_edge("retrieve_data", "race_researcher")
    graph.add_edge("retrieve_data", "strategy_analyst")
    graph.add_edge("retrieve_data", "tyre_analyst")

    # Fan-in to deterministic evidence verifier
    graph.add_edge("race_researcher", "evidence_verifier")
    graph.add_edge("strategy_analyst", "evidence_verifier")
    graph.add_edge("tyre_analyst", "evidence_verifier")

    # Step 7: Bounded conditional routing (at most 1 additional research pass)
    graph.add_conditional_edges(
        "evidence_verifier",
        verification_router,
        {
            "retrieve_data": "retrieve_data",
            "synthesize_report": "synthesize_report",
        },
    )
    graph.add_edge("synthesize_report", END)

    return graph.compile()
