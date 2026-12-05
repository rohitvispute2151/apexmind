import json
import unittest
from contextlib import asynccontextmanager

import httpx

from app.graph.schemas import ClaimEvidence, FinalResearchReport
from app.graph.verifier import _verify_claim_against_data
from app.graph.workflow import build_research_graph
from app.services.llm import LLMService
from app.services.openf1_schemas import (
    DriverInfo,
    LapData,
    PitStop,
    RaceControlMessage,
    RaceSession,
    TyreStint,
    WeatherSample,
)


class _StubMCPClient:
    """In-memory stub implementing the OpenF1MCPClient async interface."""

    def __init__(self, *, empty_pit_stops: bool = False) -> None:
        self._empty_pit_stops = empty_pit_stops

    async def discover_tools(self):
        return []

    async def find_race_session(self, year: int, grand_prix: str) -> RaceSession:
        return RaceSession(
            session_key=9662,
            meeting_key=1252,
            session_name="Race",
            year=year,
            location="Yas Island",
            country_name="United Arab Emirates",
        )

    async def get_session_drivers(self, session_key: int) -> list[DriverInfo]:
        return [
            DriverInfo(
                driver_number=4,
                full_name="Lando NORRIS",
                name_acronym="NOR",
                team_name="McLaren",
            ),
            DriverInfo(
                driver_number=16,
                full_name="Charles LECLERC",
                name_acronym="LEC",
                team_name="Ferrari",
            ),
        ]

    async def get_driver_laps(self, session_key: int, driver_number: int) -> list[LapData]:
        base = 88.5 if driver_number == 4 else 88.8
        return [
            LapData(
                driver_number=driver_number,
                lap_number=lap,
                lap_duration=base + (lap * 0.12),
                is_pit_out_lap=(lap == 27),
            )
            for lap in range(20, 32)
        ]

    async def get_stints(self, session_key: int, driver_number: int) -> list[TyreStint]:
        return [
            TyreStint(
                driver_number=driver_number,
                stint_number=1,
                compound="MEDIUM",
                lap_start=1,
                lap_end=26,
            ),
            TyreStint(
                driver_number=driver_number,
                stint_number=2,
                compound="HARD",
                lap_start=27,
                lap_end=58,
            ),
        ]

    async def get_pit_stops(self, session_key: int) -> list[PitStop]:
        if self._empty_pit_stops:
            return []
        return [
            PitStop(driver_number=4, lap_number=26, pit_duration=21.4),
            PitStop(driver_number=16, lap_number=28, pit_duration=22.0),
        ]

    async def get_race_control_messages(self, session_key: int) -> list[RaceControlMessage]:
        return [
            RaceControlMessage(
                category="Flag",
                flag="GREEN",
                message="GREEN LIGHT - PIT EXIT OPEN",
                lap_number=1,
            ),
            RaceControlMessage(
                category="SafetyCar",
                message="VIRTUAL SAFETY CAR DEPLOYED",
                lap_number=27,
            ),
        ]

    async def get_weather(self, session_key: int) -> list[WeatherSample]:
        return [
            WeatherSample(
                air_temperature=26.0,
                track_temperature=31.0,
                rainfall=0,
            )
        ]


def _make_mcp_factory(*, empty_pit_stops: bool = False):
    @asynccontextmanager
    async def factory():
        yield _StubMCPClient(empty_pit_stops=empty_pit_stops)

    return factory


def _make_llm(plan_payload: dict) -> LLMService:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": json.dumps(plan_payload)}}]},
        )

    return LLMService(
        provider="openai",
        model="gpt-4o-mini",
        api_key="test-key",
        base_url="https://mock-llm.local/v1",
        client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
    )


class TestResearchGraph(unittest.IsolatedAsyncioTestCase):
    async def test_full_parallel_graph_and_bounded_second_pass(self) -> None:
        # Initial plan only requests laps + stints, omitting pit_stops and race_control.
        # Analysts will flag missing pit_stops/race_control -> verifier triggers 1 extra pass.
        llm = _make_llm(
            {
                "tasks": [
                    {
                        "task_type": "tyre_analysis",
                        "description": "Compare tyre compounds and stint lengths",
                        "required_data": ["stints", "laps"],
                    }
                ],
                "requires_historical_data": True,
            }
        )
        try:
            graph = build_research_graph(
                llm_service=llm,
                mcp_client_factory=_make_mcp_factory(),
            )
            result = await graph.ainvoke(
                {
                    "query": "Compare McLaren and Ferrari's pit strategies at the 2024 Abu Dhabi GP",
                    "season": 2024,
                    "grand_prix": "Abu Dhabi",
                    "thread_id": "conversation-123",
                }
            )

            # Bounded loop: 1 initial retrieval + 1 targeted pass = 2 max
            self.assertEqual(result["retrieval_pass"], 2)
            self.assertEqual(result["research_passes"], 1)

            # All three parallel analyst keys populated independently
            self.assertIn("race_research_output", result)
            self.assertIn("strategy_analysis_output", result)
            self.assertIn("tyre_analysis_output", result)

            report = FinalResearchReport.model_validate(result["final_report"])
            self.assertIn("Executive Summary", report.markdown_content)
            self.assertIn("Race Context", report.markdown_content)
            self.assertIn("Team Strategy Comparison", report.markdown_content)
            self.assertIn("Tyre and Stint Analysis", report.markdown_content)
            self.assertIn("Decisive Strategic Moments", report.markdown_content)
            self.assertIn("Supporting Evidence and Source References", report.markdown_content)
            self.assertIn("Limitations and Uncertain Conclusions", report.markdown_content)
            self.assertGreater(len(report.supporting_evidence), 0)
            self.assertTrue(
                any("Safety Car/VSC" in c for c in result["strategy_analysis_output"]["caveats"])
            )
        finally:
            await llm.close()

    async def test_verifier_stops_after_max_one_extra_pass_even_if_data_missing(self) -> None:
        llm = _make_llm(
            {
                "tasks": [
                    {
                        "task_type": "pace_analysis",
                        "description": "Check pace",
                        "required_data": ["laps"],
                    }
                ],
                "requires_historical_data": True,
            }
        )
        try:
            graph = build_research_graph(
                llm_service=llm,
                mcp_client_factory=_make_mcp_factory(empty_pit_stops=True),
            )
            result = await graph.ainvoke(
                {
                    "query": "Compare McLaren and Ferrari",
                    "season": 2024,
                    "grand_prix": "Abu Dhabi",
                    "thread_id": "t-1",
                }
            )
            # Even with missing stints/pit_stops, loop never exceeds 1 extra pass
            self.assertLessEqual(result["retrieval_pass"], 2)
            self.assertLessEqual(result["research_passes"], 1)
            self.assertIn("final_report", result)
        finally:
            await llm.close()

    def test_deterministic_verifier_flags_session_mismatch_and_missing_data(self) -> None:
        retrieved = {
            "session": {"session_key": 9662},
            "fetched_endpoints": ["/sessions", "/pit"],
            "pit_stops": [{"driver_number": 4, "lap_number": 26}],
        }
        wrong_session = ClaimEvidence(
            claim="Driver 4 pitted on lap 26",
            analyst="strategy_analyst",
            source_endpoint="/pit",
            session_key=1111,
            source_reference={"driver_number": 4, "lap_number": 26},
            supporting_data={"lap_number": 26},
        )
        checked = _verify_claim_against_data(wrong_session, retrieved)
        self.assertEqual(checked.verification_status, "conflicting")

        no_data = ClaimEvidence(
            claim="Driver 4 pitted",
            analyst="strategy_analyst",
            source_endpoint="/pit",
            session_key=9662,
            supporting_data={},
        )
        checked_no_data = _verify_claim_against_data(no_data, retrieved)
        self.assertEqual(checked_no_data.verification_status, "unsupported")

    async def test_tyre_analyst_handles_single_clean_lap_stint(self) -> None:
        from app.graph.analysts import tyre_analyst_node

        out = await tyre_analyst_node(
            {
                "retrieved_data": {
                    "session": {"session_key": 9662},
                    "drivers": [{"driver_number": 4, "name_acronym": "NOR", "team_name": "McLaren"}],
                    "stints": {"4": [{"stint_number": 1, "compound": "SOFT", "lap_start": 1, "lap_end": 1}]},
                    "laps": {"4": [{"lap_number": 1, "lap_duration": 90.5, "is_pit_out_lap": False}]},
                    "race_control": [],
                    "weather": [],
                }
            }
        )
        self.assertEqual(len(out["tyre_analysis_output"]["claims"]), 1)
        self.assertEqual(
            out["tyre_analysis_output"]["claims"][0]["supporting_data"]["late_minus_early_seconds"],
            0.0,
        )

    async def test_session_results_verifier_and_researcher(self) -> None:
        from app.graph.analysts import race_researcher_node

        retrieved = {
            "session": {"session_key": 9662, "year": 2024, "location": "Yas Island"},
            "fetched_endpoints": ["/sessions", "/drivers", "/session_result"],
            "drivers": [
                {"driver_number": 4, "name_acronym": "NOR", "team_name": "McLaren"},
                {"driver_number": 16, "name_acronym": "LEC", "team_name": "Ferrari"},
            ],
            "session_results": [
                {
                    "session_key": 9662,
                    "meeting_key": 1252,
                    "driver_number": 4,
                    "position": 1,
                    "duration": 5193.291,
                    "gap_to_leader": 0,
                    "number_of_laps": 58,
                    "dnf": False,
                    "dns": False,
                    "dsq": False,
                },
                {
                    "session_key": 9662,
                    "meeting_key": 1252,
                    "driver_number": 16,
                    "position": 2,
                    "duration": 5207.1,
                    "gap_to_leader": 13.809,
                    "number_of_laps": 58,
                    "dnf": False,
                    "dns": False,
                    "dsq": False,
                },
            ],
            "laps": {},
            "race_control": [],
        }

        out = await race_researcher_node(
            {"query": "Who won the race and what was the gap?", "retrieved_data": retrieved}
        )
        res_claims = [
            ClaimEvidence.model_validate(c)
            for c in out["race_research_output"]["claims"]
            if c["source_endpoint"] == "/session_result"
        ]
        self.assertGreaterEqual(len(res_claims), 2)
        for c in res_claims:
            checked = _verify_claim_against_data(c, retrieved)
            self.assertEqual(checked.verification_status, "verified")

        wrong_pos = ClaimEvidence(
            claim="Driver 4 finished P3",
            analyst="race_researcher",
            source_endpoint="/session_result",
            session_key=9662,
            source_reference={"driver_number": 4},
            supporting_data={"driver_number": 4, "position": 3},
        )
        self.assertEqual(
            _verify_claim_against_data(wrong_pos, retrieved).verification_status,
            "conflicting",
        )


if __name__ == "__main__":
    unittest.main()
