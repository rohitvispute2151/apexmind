import json
import unittest

import httpx
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from app.graph.checkpointer import get_thread_config, normalize_postgres_conn_string
from app.graph.schemas import FinalResearchReport
from app.graph.workflow import build_research_graph
from app.services.llm import LLMService
from app.services.research_runner import (
    MAX_CONVERSATION_SUMMARY_CHARS,
    build_compact_conversation_summary,
)
from tests.test_research_graph import _make_mcp_factory


def _make_broad_plan_llm() -> LLMService:
    payload = {
        "tasks": [
            {
                "task_type": "strategy_analysis",
                "description": "Compare pit stops",
                "required_data": ["laps", "pit_stops"],
            },
            {
                "task_type": "tyre_analysis",
                "description": "Compare tyre stints",
                "required_data": ["stints", "laps"],
            },
            {
                "task_type": "weather_impact",
                "description": "Analyze track weather and race control",
                "required_data": ["weather", "race_control"],
            },
        ],
        "requires_historical_data": True,
    }

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": json.dumps(payload)}}]},
        )

    return LLMService(
        provider="openai",
        model="gpt-4o-mini",
        api_key="test-key",
        base_url="https://mock-llm.local/v1",
        client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
    )


class TestCheckpointingAndInterrupt(unittest.IsolatedAsyncioTestCase):
    def test_conn_string_normalization_and_thread_config(self) -> None:
        self.assertEqual(
            normalize_postgres_conn_string("postgresql+asyncpg://u:p@localhost:5432/db"),
            "postgresql://u:p@localhost:5432/db",
        )
        self.assertEqual(
            normalize_postgres_conn_string("postgresql://u:p@localhost:5432/db"),
            "postgresql://u:p@localhost:5432/db",
        )
        self.assertEqual(
            get_thread_config("conversation-123"),
            {"configurable": {"thread_id": "conversation-123"}},
        )

    def test_compact_conversation_summary_stays_bounded(self) -> None:
        summary = None
        for i in range(25):
            summary = build_compact_conversation_summary(
                previous_summary=summary,
                query=f"Compare McLaren and Ferrari strategy in race #{i} " + ("x" * 60),
                report_title=f"2024 Race {i} Report",
                executive_summary=f"Summary for race {i}",
            )
        self.assertIsNotNone(summary)
        self.assertLessEqual(len(summary), MAX_CONVERSATION_SUMMARY_CHARS)
        self.assertIn("race #24", summary)

    async def test_interrupt_and_resume_approved_on_same_thread(self) -> None:
        llm = _make_broad_plan_llm()
        saver = InMemorySaver()
        try:
            graph = build_research_graph(
                llm_service=llm,
                mcp_client_factory=_make_mcp_factory(),
                checkpointer=saver,
            )
            config = get_thread_config("conversation-approve-1")

            paused = await graph.ainvoke(
                {
                    "query": "Broad multi-angle 2024 Abu Dhabi GP analysis",
                    "season": 2024,
                    "grand_prix": "Abu Dhabi",
                    "thread_id": "conversation-approve-1",
                    "require_approval": True,
                },
                config=config,
            )
            self.assertIn("__interrupt__", paused)
            self.assertNotIn("retrieved_data", paused)

            resumed = await graph.ainvoke(
                Command(resume={"approved": True, "comment": "Proceed"}),
                config=config,
            )
            self.assertNotIn("__interrupt__", resumed)
            self.assertTrue(resumed["approval_decision"]["approved"])
            report = FinalResearchReport.model_validate(resumed["final_report"])
            self.assertIn("Executive Summary", report.markdown_content)
        finally:
            await llm.close()

    async def test_interrupt_and_resume_rejected_skips_retrieval(self) -> None:
        llm = _make_broad_plan_llm()
        saver = InMemorySaver()
        try:
            graph = build_research_graph(
                llm_service=llm,
                mcp_client_factory=_make_mcp_factory(),
                checkpointer=saver,
            )
            config = get_thread_config("conversation-reject-1")

            paused = await graph.ainvoke(
                {
                    "query": "Broad analysis",
                    "season": 2024,
                    "grand_prix": "Abu Dhabi",
                    "thread_id": "conversation-reject-1",
                    "require_approval": True,
                },
                config=config,
            )
            self.assertIn("__interrupt__", paused)

            resumed = await graph.ainvoke(
                Command(resume={"approved": False, "comment": "Skip external pass"}),
                config=config,
            )
            self.assertFalse(resumed["approval_decision"]["approved"])
            self.assertNotIn("retrieved_data", resumed)
            self.assertNotIn("final_report", resumed)
        finally:
            await llm.close()

    async def test_auto_mode_skips_hitl_even_on_broad_plan(self) -> None:
        llm = _make_broad_plan_llm()
        saver = InMemorySaver()
        try:
            graph = build_research_graph(
                llm_service=llm,
                mcp_client_factory=_make_mcp_factory(),
                checkpointer=saver,
            )
            config = get_thread_config("conversation-auto-1")
            result = await graph.ainvoke(
                {
                    "query": "Broad analysis in auto mode",
                    "season": 2024,
                    "grand_prix": "Abu Dhabi",
                    "thread_id": "conversation-auto-1",
                    "require_approval": False,
                },
                config=config,
            )
            self.assertNotIn("__interrupt__", result)
            self.assertTrue(result["approval_decision"]["auto_approved"])
            self.assertIn("final_report", result)
        finally:
            await llm.close()


if __name__ == "__main__":
    unittest.main()
