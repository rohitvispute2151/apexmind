import json
import unittest

import httpx

from app.planning.planner import ResearchPlanner
from app.planning.schemas import (
    MAX_PLAN_TASKS,
    RawPlannedTask,
    RawResearchPlan,
    ValidatedResearchPlan,
)
from app.planning.validator import (
    InvalidDataRequirementError,
    InvalidTaskTypeError,
    TaskLimitExceededError,
    UnsupportedSeasonError,
    validate_research_plan,
)
from app.services.llm import LLMService


def _make_llm_service(handler) -> LLMService:
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return LLMService(
        provider="openai",
        model="gpt-4o-mini",
        api_key="test-key",
        base_url="https://mock-llm.local/v1",
        client=client,
    )


class TestResearchPlannerAndValidation(unittest.IsolatedAsyncioTestCase):
    async def test_valid_llm_plan_is_parsed_and_mapped(self) -> None:
        llm_payload = {
            "tasks": [
                {
                    "task_type": "strategy_analysis",
                    "description": "Compare pit stop timing for both teams",
                    "required_data": ["laps", "pit_stops"],
                    "arbitrary_tool": "rm -rf /",  # ignored by RawPlannedTask
                },
                {
                    "task_type": "tyre_analysis",
                    "description": "Compare tyre compounds and stint lengths",
                    "required_data": ["stints", "laps"],
                },
            ],
            "requires_historical_data": True,
        }

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                json={"choices": [{"message": {"content": json.dumps(llm_payload)}}]},
            )

        llm = _make_llm_service(handler)
        try:
            planner = ResearchPlanner(llm_service=llm)
            plan = await planner.create_plan(
                query="Compare McLaren and Ferrari's pit strategies at the 2024 Abu Dhabi GP",
                season=2024,
                grand_prix="Abu Dhabi",
            )
            self.assertIsInstance(plan, ValidatedResearchPlan)
            self.assertFalse(plan.is_fallback)
            self.assertTrue(plan.requires_historical_data)
            self.assertEqual(len(plan.tasks), 2)
            self.assertEqual(
                plan.tasks[0].mapped_tools,
                ["get_driver_laps", "get_pit_stops"],
            )
            self.assertEqual(
                plan.tasks[1].mapped_tools,
                ["get_stints", "get_driver_laps"],
            )
        finally:
            await llm.close()

    def test_validation_rejects_unknown_task_type(self) -> None:
        raw = RawResearchPlan(
            tasks=[
                RawPlannedTask(
                    task_type="execute_bash",
                    description="Run arbitrary command",
                    required_data=["laps"],
                )
            ]
        )
        with self.assertRaises(InvalidTaskTypeError):
            validate_research_plan(raw, season=2024)

    def test_validation_enforces_task_limit(self) -> None:
        with self.assertRaises(TaskLimitExceededError):
            validate_research_plan(RawResearchPlan(tasks=[]), season=2024)

        too_many = RawResearchPlan(
            tasks=[
                RawPlannedTask(
                    task_type="pace_analysis",
                    description=f"Task {i}",
                    required_data=["laps"],
                )
                for i in range(MAX_PLAN_TASKS + 1)
            ]
        )
        with self.assertRaises(TaskLimitExceededError):
            validate_research_plan(too_many, season=2024)

    def test_validation_rejects_invalid_data_requirement(self) -> None:
        empty_data = RawResearchPlan(
            tasks=[
                RawPlannedTask(
                    task_type="pace_analysis",
                    description="Check pace",
                    required_data=[],
                )
            ]
        )
        with self.assertRaises(InvalidDataRequirementError):
            validate_research_plan(empty_data, season=2024)

        bad_data = RawResearchPlan(
            tasks=[
                RawPlannedTask(
                    task_type="pace_analysis",
                    description="Check pace",
                    required_data=["shell_access"],
                )
            ]
        )
        with self.assertRaises(InvalidDataRequirementError):
            validate_research_plan(bad_data, season=2024)

    async def test_unsupported_season_is_rejected(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            raise AssertionError("LLM should not be called for unsupported seasons")

        llm = _make_llm_service(handler)
        try:
            planner = ResearchPlanner(llm_service=llm)
            with self.assertRaises(UnsupportedSeasonError):
                await planner.create_plan(
                    query="Compare strategies in 1998",
                    season=1998,
                    grand_prix="Suzuka",
                )
        finally:
            await llm.close()

    async def test_fallback_plan_on_llm_error_and_invalid_output(self) -> None:
        def timeout_handler(request: httpx.Request) -> httpx.Response:
            raise httpx.ReadTimeout("LLM timed out", request=request)

        llm_timeout = _make_llm_service(timeout_handler)
        try:
            planner = ResearchPlanner(llm_service=llm_timeout)
            plan = await planner.create_plan(
                query="Compare McLaren pit strategy and tyre degradation",
                season=2024,
                grand_prix="Abu Dhabi",
            )
            self.assertTrue(plan.is_fallback)
            self.assertIsNotNone(plan.fallback_reason)
            self.assertEqual(
                [t.task_type for t in plan.tasks],
                ["strategy_analysis", "tyre_analysis"],
            )
        finally:
            await llm_timeout.close()

        def bad_json_handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                json={"choices": [{"message": {"content": "not valid json {{"}}]},
            )

        llm_bad = _make_llm_service(bad_json_handler)
        try:
            planner = ResearchPlanner(llm_service=llm_bad)
            plan = await planner.create_plan(
                query="Check race pace in Abu Dhabi",
                season=2024,
                grand_prix="Abu Dhabi",
            )
            self.assertTrue(plan.is_fallback)
            self.assertEqual(plan.tasks[0].task_type, "pace_analysis")
            self.assertEqual(
                plan.tasks[0].mapped_tools,
                ["find_race_session", "get_session_drivers", "get_driver_laps"],
            )
        finally:
            await llm_bad.close()

    async def test_followup_calls_llm_summarizer_and_inherits_race_context(self) -> None:
        captured_prompts: list[str] = []

        def handler(request: httpx.Request) -> httpx.Response:
            body = json.loads(request.content.decode("utf-8"))
            user_msg = body["messages"][-1]["content"]
            captured_prompts.append(user_msg)
            if "Summarize the prior research turns below" in user_msg:
                return httpx.Response(
                    200,
                    json={
                        "choices": [
                            {
                                "message": {
                                    "content": json.dumps(
                                        {
                                            "summary": (
                                                "Turn 1 analyzed 2026 Hungary GP (NOR stint 4 soft vs Mercedes hard); "
                                                "follow-up asks about Lap 56 VSC and NOR-VER final gap."
                                            )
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
                    "choices": [
                        {
                            "message": {
                                "content": json.dumps(
                                    {
                                        "tasks": [
                                            {
                                                "task_type": "race_control_analysis",
                                                "description": "Inspect Lap 56 VSC messages for 2026 Hungary GP",
                                                "required_data": ["race_control", "laps"],
                                            },
                                            {
                                                "task_type": "driver_comparison",
                                                "description": "Compare final gaps between NOR and VER",
                                                "required_data": ["session_results", "drivers"],
                                            },
                                        ],
                                        "requires_historical_data": True,
                                    }
                                )
                            }
                        }
                    ]
                },
            )

        llm = _make_llm_service(handler)
        try:
            planner = ResearchPlanner(llm_service=llm)
            plan = await planner.create_plan(
                query="How did the VSC deployment on lap 56 impact the final gap between NOR and VER?",
                season=None,
                grand_prix=None,
                previous_queries=[
                    {
                        "job_id": "job-1",
                        "query": "What specific pace advantage did the soft compound give NOR in stint 4 compared to Mercedes' hard tyres?",
                        "season": 2026,
                        "grand_prix": "Hungary",
                    }
                ],
                previous_results=[
                    {
                        "job_id": "job-1",
                        "season": 2026,
                        "grand_prix": "Hungary",
                        "title": "2026 Hungaroring Strategy & Performance Report",
                        "executive_summary": "NOR ran soft tyres in stint 4 vs Mercedes hard.",
                    }
                ],
            )
            self.assertEqual(len(captured_prompts), 2)
            self.assertIn("Turn 1 analyzed 2026 Hungary GP", captured_prompts[1])
            self.assertIn("<previous_research>", captured_prompts[1])
            self.assertIn("<season>2026</season>", captured_prompts[1])
            self.assertIn("<grand_prix>Hungary</grand_prix>", captured_prompts[1])
            self.assertEqual(
                [t.task_type for t in plan.tasks],
                ["race_control_analysis", "driver_comparison"],
            )
            self.assertIn("get_race_control_messages", plan.tasks[0].mapped_tools)
            self.assertIn("get_session_results", plan.tasks[1].mapped_tools)
        finally:
            await llm.close()


if __name__ == "__main__":
    unittest.main()
