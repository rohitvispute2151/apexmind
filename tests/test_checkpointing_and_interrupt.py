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
            normalize_postgres_conn_string(
                "postgresql+asyncpg://u:p@localhost:5432/db"
            ),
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
                query=f"Compare McLaren and Ferrari strategy in race #{i} "
                + ("x" * 60),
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

    async def test_followup_on_same_thread_generates_new_report_and_visual_briefing(
        self,
    ) -> None:
        from unittest.mock import AsyncMock, MagicMock
        from uuid import uuid4

        from app.graph.checkpointer import get_job_checkpoint_thread_id
        from app.services.research_runner import ResearchRunner

        call_index = {"count": 0}

        def handler(request: httpx.Request) -> httpx.Response:
            call_index["count"] += 1
            body = json.loads(request.content.decode("utf-8"))
            user_msg = body["messages"][-1]["content"]
            if "Summarize the prior research turns below" in user_msg:
                return httpx.Response(
                    200,
                    json={
                        "choices": [
                            {
                                "message": {
                                    "content": json.dumps(
                                        {
                                            "summary": "Turn 1 analyzed 2024 Abu Dhabi stint 4 pace."
                                        }
                                    )
                                }
                            }
                        ]
                    },
                )
            if "Create a structured research plan" in user_msg:
                return httpx.Response(
                    200,
                    json={
                        "choices": [
                            {
                                "message": {
                                    "content": json.dumps(
                                        {
                                            "tasks": [
                                                {
                                                    "task_type": "race_control_analysis",
                                                    "description": "Check VSC deployment and driver laps",
                                                    "required_data": [
                                                        "race_control",
                                                        "laps",
                                                    ],
                                                }
                                            ],
                                            "requires_historical_data": True,
                                        }
                                    )
                                }
                            }
                        ]
                    },
                )
            return httpx.Response(
                200,
                json={
                    "choices": [{"message": {"content": json.dumps({"invalid": True})}}]
                },
            )

        llm = LLMService(
            provider="openai",
            model="gpt-4o-mini",
            api_key="test-key",
            base_url="https://mock-llm.local/v1",
            client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
        )
        saver = InMemorySaver()
        try:
            graph = build_research_graph(
                llm_service=llm,
                mcp_client_factory=_make_mcp_factory(),
                checkpointer=saver,
            )
            config = get_thread_config("shared-conversation-thread")

            first = await graph.ainvoke(
                {
                    "query": "Compare NOR stint 4 soft vs Mercedes hard tyres",
                    "season": 2024,
                    "grand_prix": "Abu Dhabi",
                    "thread_id": "shared-conversation-thread",
                    "require_approval": False,
                },
                config=config,
            )
            first_exec = first["final_report"]["executive_summary"]
            first_vr_at = first["visual_report"]["generated_at"]

            followup = await graph.ainvoke(
                {
                    "query": "How did the VSC deployment on lap 56 impact the final gap between NOR and VER?",
                    "season": 2024,
                    "grand_prix": "Abu Dhabi",
                    "thread_id": "shared-conversation-thread",
                    "previous_queries": [
                        {
                            "job_id": "job-1",
                            "query": "Compare NOR stint 4 soft vs Mercedes hard tyres",
                            "season": 2024,
                            "grand_prix": "Abu Dhabi",
                        }
                    ],
                    "previous_results": [
                        {
                            "job_id": "job-1",
                            "title": first["final_report"]["title"],
                            "executive_summary": first_exec,
                        }
                    ],
                    "require_approval": False,
                },
                config=config,
            )

            self.assertIn("final_report", followup)
            self.assertIn(
                "VSC deployment on lap 56",
                followup["final_report"]["executive_summary"],
            )
            self.assertNotEqual(
                followup["final_report"]["executive_summary"], first_exec
            )
            self.assertNotEqual(followup["visual_report"]["generated_at"], first_vr_at)
            self.assertGreaterEqual(followup["retrieval_pass"], 1)
            self.assertIn(
                "/race_control", followup["retrieved_data"]["fetched_endpoints"]
            )

            # ResearchRunner isolates checkpointer config per job while keeping conversation thread_id
            job2_id = uuid4()
            self.assertEqual(
                get_job_checkpoint_thread_id("thread-x", job2_id),
                f"thread-x:job:{job2_id}",
            )
            fake_graph = MagicMock()
            fake_graph.ainvoke = AsyncMock(
                return_value={
                    "approval_decision": {"approved": False},
                }
            )
            prev_job_id = uuid4()
            prev_job = MagicMock(
                id=prev_job_id,
                query="Original query",
                season=2026,
                grand_prix="Hungary",
                created_at=None,
            )
            prev_report = MagicMock(
                job_id=prev_job_id,
                title="2026 Hungary Report",
                executive_summary="Original summary",
                report_data={"supporting_evidence": [{"session_key": 9999}]},
            )
            followup_user_id = uuid4()
            followup_job = MagicMock(
                id=job2_id,
                user_id=followup_user_id,
                conversation_id=uuid4(),
                thread_id="thread-x",
                query="Follow up query",
                season=2026,
                grand_prix="Hungary",
                status="queued",
                progress=0,
                error_message=None,
                retry_count=0,
                started_at=None,
                completed_at=None,
            )
            convo = MagicMock(summary="Turn 1 summary")

            session = MagicMock()
            session.get = AsyncMock(side_effect=[followup_job, convo])
            session.scalar = AsyncMock(side_effect=[None, convo])
            jobs_scalars = MagicMock()
            jobs_scalars.all.return_value = [prev_job]
            reports_scalars = MagicMock()
            reports_scalars.all.return_value = [prev_report]
            session.scalars = AsyncMock(side_effect=[jobs_scalars, reports_scalars])
            session.add = MagicMock()
            session.commit = AsyncMock()

            runner = ResearchRunner(compiled_graph=fake_graph)
            await runner.execute_job(session, job2_id, require_approval=False)
            invoked_state, invoked_kwargs = (
                fake_graph.ainvoke.call_args.args[0],
                fake_graph.ainvoke.call_args.kwargs,
            )
            self.assertEqual(invoked_state["thread_id"], "thread-x")
            self.assertIsNone(invoked_state["visual_report"])
            self.assertEqual(invoked_state["retrieval_pass"], 0)
            self.assertEqual(len(invoked_state["previous_queries"]), 1)
            self.assertEqual(invoked_state["previous_results"][0]["session_key"], 9999)
            self.assertEqual(
                invoked_kwargs["config"]["configurable"]["thread_id"],
                f"u:{followup_user_id}:thread-x:job:{job2_id}",
            )
        finally:
            await llm.close()


if __name__ == "__main__":
    unittest.main()
