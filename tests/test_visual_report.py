import json
import unittest
from pathlib import Path
from typing import Any

import httpx
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from app.graph.checkpointer import get_thread_config
from app.graph.schemas import FinalResearchReport
from app.graph.visual_composer import compose_visual_report_node
from app.graph.visual_facts import build_facts_pack
from app.graph.visual_schemas import VisualReport
from app.graph.workflow import build_research_graph
from app.services.llm import LLMService
from tests.test_research_graph import _make_mcp_factory

FIXTURE_PATH = (
    Path(__file__).resolve().parent.parent
    / "client"
    / "fixtures"
    / "captured_responses.json"
)


def _load_sample_report() -> dict[str, Any]:
    raw = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    return raw["job_report_200"]["body"]


def _valid_visual_narrative_payload(
    *,
    overrides: dict[str, Any] | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "verdict_headline": "McLaren and Ferrari split on one-stop vs two-stop strategy",
        "verdict_summary": (
            "NOR and LEC stopped on Lap 16 while PIA ran a 41-lap opening HARD stint. "
            "Multiple stints showed late pace slowdowns consistent with degradation, though "
            "traffic may contribute. Final race classification and gaps were not retrieved."
        ),
        "takeaways": [
            {
                "title": "HAM pitted early on Lap 8 from SOFT",
                "text": "HAM stopped on Lap 8 after 7 clean SOFT laps averaging 90.731s before moving to HARD.",
                "severity": "decisive",
                "favours": "Ferrari",
                "evidence_ids": [2, 19],
            },
            {
                "title": "PIA ran a long 41-lap HARD opening stint",
                "text": "PIA completed 41 laps on HARD before pitting on Lap 41 (21.57s) for MEDIUM tyres.",
                "severity": "significant",
                "favours": "McLaren",
                "evidence_ids": [8, 12],
            },
            {
                "title": "Late stint slowdowns remain hedged",
                "text": "LEC Stint 3 slowed by +0.893s, consistent with degradation, though traffic or fuel may contribute.",
                "severity": "info",
                "favours": None,
                "evidence_ids": [18],
            },
        ],
        "team_comparison": {
            "text": "Ferrari pitted first on Lap 8 via HAM, while NOR and LEC both stopped on Lap 16.",
            "evidence_ids": [2, 3, 4],
        },
        "tyre_insights": [
            {
                "driver_code": "NOR",
                "stint_no": 1,
                "text": "NOR averaged 89.889s over 15 clean MEDIUM laps with no clear degradation signal (+0.179s).",
                "evidence_ids": [13],
            }
        ],
        "decisive_moments": [
            {
                "lap": 14,
                "title": "Car 30 5-second penalty",
                "text": "FIA stewards issued a 5-second time penalty for Car 30 (LAW) on Lap 14.",
                "rank": 1,
                "evidence_ids": [1],
            }
        ],
        "unanswered": [
            "Final race result, finishing order, and driver gaps are unavailable in the retrieved OpenF1 telemetry."
        ],
        "data_quality_notes": [
            "Question asks about 2024 while retrieved session 9839 is season 2025."
        ],
        "follow_up_questions": [
            "Did any safety car window overlap the Lap 16 pit stops?",
            "How did NOR compare against PIA on clean HARD laps?",
        ],
    }
    if overrides:
        payload.update(overrides)
    return payload


def _make_fake_llm(responses: list[tuple[int, Any]]) -> tuple[LLMService, list[int]]:
    calls: list[int] = []
    idx = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal idx
        calls.append(idx)
        pos = min(idx, len(responses) - 1)
        idx += 1
        status_code, body = responses[pos]
        if isinstance(body, Exception):
            raise body
        if isinstance(body, str):
            return httpx.Response(
                status_code,
                json={"choices": [{"message": {"content": body}}]},
            )
        return httpx.Response(
            status_code,
            json={"choices": [{"message": {"content": json.dumps(body)}}]},
        )

    llm = LLMService(
        provider="openai",
        model="gpt-4o-mini",
        api_key="test-key",
        base_url="https://mock-llm.local/v1",
        fallback_provider=None,
        max_retries=0,
        client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
    )
    return llm, calls


class TestVisualFactsPack(unittest.TestCase):
    def test_facts_pack_from_sample_fixture_and_lap1_collapse(self) -> None:
        sample = _load_sample_report()
        report_data = sample["report_data"]
        query = "Analyse the 2024 Abu Dhabi Grand Prix and explain how tyre choices affected the result and Russell-Leclerc gap."

        facts = build_facts_pack(
            query=query,
            final_report=report_data,
        )

        self.assertEqual(facts.kpis.session_key, 9839)
        self.assertEqual(facts.kpis.season, 2025)
        self.assertEqual(facts.kpis.total_laps, 58)
        self.assertEqual(facts.kpis.total_pit_stops, 7)
        self.assertEqual([p.lap for p in facts.pit_stops], [8, 16, 16, 31, 39, 40, 41])
        self.assertEqual(len(facts.stints), 11)
        self.assertEqual(len(facts.best_laps), 4)

        # Lap 1 noise (GREEN LIGHT, DOUBLE YELLOW IN TRACK SECTOR 14, DRS) must be collapsed
        lap1_events = [e for e in facts.events if e.lap == 1]
        self.assertLessEqual(len(lap1_events), 1)
        # Penalties on laps 14, 27, 29 must remain
        self.assertTrue(any(e.lap == 14 for e in facts.events))

        # Missing race classification / Russell-Leclerc gap flagged as uncovered
        self.assertTrue(any(not part.covered for part in facts.answerable_parts))
        # Question year 2024 vs session 2025 flagged
        self.assertTrue(
            any("mismatch" in flag.lower() for flag in facts.data_quality_flags)
        )

    def test_facts_pack_flags_pit_lap_vs_stint_boundary_discrepancy(self) -> None:
        synthetic_report = {
            "title": "Test GP Report",
            "executive_summary": "Summary",
            "race_context": "LEC (Ferrari) completed 58 recorded laps (best: Lap 45 at 86.725s).",
            "team_strategy_comparison": "",
            "tyre_and_stint_analysis": (
                "LEC (Ferrari) Stint 1 (MEDIUM, Laps 1-24): clean avg 90.000s over 23 laps; no clear degradation signal.\n"
                "HAM (Ferrari) Stint 1 (SOFT, Laps 1-27): clean avg 90.500s over 26 laps; no clear degradation signal."
            ),
            "decisive_strategic_moments": [],
            "supporting_evidence": [
                {
                    "claim": "LEC (Ferrari) made a pit stop on Lap 18 (21.50s).",
                    "analyst": "strategy_analyst",
                    "source_endpoint": "/pit",
                    "session_key": 9839,
                    "source_reference": {"driver_number": 16, "lap_number": 18},
                    "supporting_data": {
                        "driver_number": 16,
                        "lap_number": 18,
                        "pit_duration": 21.5,
                    },
                    "confidence": 0.95,
                    "verification_status": "verified",
                },
                {
                    "claim": "HAM (Ferrari) made a pit stop on Lap 18 (21.60s).",
                    "analyst": "strategy_analyst",
                    "source_endpoint": "/pit",
                    "session_key": 9839,
                    "source_reference": {"driver_number": 44, "lap_number": 18},
                    "supporting_data": {
                        "driver_number": 44,
                        "lap_number": 18,
                        "pit_duration": 21.6,
                    },
                    "confidence": 0.95,
                    "verification_status": "verified",
                },
                {
                    "claim": "LEC (Ferrari) Stint 1 on MEDIUM (Laps 1-24) averaged 90.000s.",
                    "analyst": "tyre_analyst",
                    "source_endpoint": "/stints",
                    "session_key": 9839,
                    "source_reference": {"driver_number": 16, "stint_number": 1},
                    "supporting_data": {
                        "driver_number": 16,
                        "compound": "MEDIUM",
                        "lap_start": 1,
                        "lap_end": 24,
                        "clean_lap_count": 23,
                        "avg_clean_lap_seconds": 90.0,
                        "late_minus_early_seconds": 0.2,
                    },
                    "confidence": 0.9,
                    "verification_status": "verified",
                },
                {
                    "claim": "LEC (Ferrari) Stint 2 on HARD (Laps 25-58) averaged 88.500s.",
                    "analyst": "tyre_analyst",
                    "source_endpoint": "/stints",
                    "session_key": 9839,
                    "source_reference": {"driver_number": 16, "stint_number": 2},
                    "supporting_data": {
                        "driver_number": 16,
                        "compound": "HARD",
                        "lap_start": 25,
                        "lap_end": 58,
                        "clean_lap_count": 33,
                        "avg_clean_lap_seconds": 88.5,
                        "late_minus_early_seconds": -0.1,
                    },
                    "confidence": 0.9,
                    "verification_status": "verified",
                },
                {
                    "claim": "HAM (Ferrari) Stint 1 on SOFT (Laps 1-27) averaged 90.500s.",
                    "analyst": "tyre_analyst",
                    "source_endpoint": "/stints",
                    "session_key": 9839,
                    "source_reference": {"driver_number": 44, "stint_number": 1},
                    "supporting_data": {
                        "driver_number": 44,
                        "compound": "SOFT",
                        "lap_start": 1,
                        "lap_end": 27,
                        "clean_lap_count": 26,
                        "avg_clean_lap_seconds": 90.5,
                        "late_minus_early_seconds": 0.1,
                    },
                    "confidence": 0.9,
                    "verification_status": "verified",
                },
                {
                    "claim": "HAM (Ferrari) Stint 2 on HARD (Laps 28-58) averaged 89.000s.",
                    "analyst": "tyre_analyst",
                    "source_endpoint": "/stints",
                    "session_key": 9839,
                    "source_reference": {"driver_number": 44, "stint_number": 2},
                    "supporting_data": {
                        "driver_number": 44,
                        "compound": "HARD",
                        "lap_start": 28,
                        "lap_end": 58,
                        "clean_lap_count": 30,
                        "avg_clean_lap_seconds": 89.0,
                        "late_minus_early_seconds": 0.1,
                    },
                    "confidence": 0.9,
                    "verification_status": "verified",
                },
            ],
            "limitations_and_uncertainties": [],
        }

        facts = build_facts_pack(
            query="Compare Ferrari pit stops",
            final_report=synthetic_report,
        )
        discrepancy_flags = [
            f for f in facts.data_quality_flags if "discrepancy" in f.lower()
        ]
        self.assertEqual(len(discrepancy_flags), 2)
        self.assertTrue(
            any("LEC" in f and "18" in f and "24" in f for f in discrepancy_flags)
        )
        self.assertTrue(
            any("HAM" in f and "18" in f and "27" in f for f in discrepancy_flags)
        )


class TestComposeVisualReportNodeAndGraph(unittest.IsolatedAsyncioTestCase):
    async def test_node_ready_with_valid_llm_response_and_idempotency(self) -> None:
        sample = _load_sample_report()
        state: dict[str, Any] = {
            "query": "Analyse the 2024 Abu Dhabi GP strategy and result",
            "season": 2025,
            "final_report": sample["report_data"],
        }
        llm, calls = _make_fake_llm([(200, _valid_visual_narrative_payload())])
        try:
            out1 = await compose_visual_report_node(state, llm_service=llm)
            vr = VisualReport.model_validate(out1["visual_report"])
            self.assertEqual(vr.status, "ready")
            self.assertTrue(vr.grounding.passed)
            self.assertEqual(len(calls), 1)
            self.assertIsNotNone(vr.narrative)
            self.assertGreaterEqual(len(vr.narrative.unanswered), 1)

            # Second invocation with visual_report already populated must NOT call LLM again
            state["visual_report"] = out1["visual_report"]
            out2 = await compose_visual_report_node(state, llm_service=llm)
            self.assertEqual(out2, {})
            self.assertEqual(len(calls), 1)
        finally:
            await llm.close()

    async def test_node_fallbacks_for_all_failure_modes(self) -> None:
        sample = _load_sample_report()
        base_state: dict[str, Any] = {
            "query": "Analyse the 2024 Abu Dhabi GP strategy and result",
            "season": 2025,
            "final_report": sample["report_data"],
        }

        failure_cases: list[tuple[str, list[tuple[int, Any]]]] = [
            ("invalid_json", [(200, "not-valid-json")]),
            ("schema_violation", [(200, {"verdict_headline": "Short"})]),
            ("timeout", [(200, httpx.ReadTimeout("llm timeout"))]),
            (
                "ungrounded_number",
                [
                    (
                        200,
                        _valid_visual_narrative_payload(
                            overrides={
                                "verdict_headline": "NOR lost by 199.9s after pit stop"
                            }
                        ),
                    )
                ],
            ),
            (
                "unknown_evidence_id",
                [
                    (
                        200,
                        _valid_visual_narrative_payload(
                            overrides={
                                "team_comparison": {
                                    "text": "Ferrari pitted first on Lap 8.",
                                    "evidence_ids": [999],
                                }
                            }
                        ),
                    )
                ],
            ),
            (
                "hallucinated_driver",
                [
                    (
                        200,
                        _valid_visual_narrative_payload(
                            overrides={
                                "verdict_headline": "VER dominated on fresh SOFT tyres"
                            }
                        ),
                    )
                ],
            ),
        ]

        for case_name, responses in failure_cases:
            with self.subTest(case=case_name):
                llm, _ = _make_fake_llm(responses)
                try:
                    out = await compose_visual_report_node(
                        dict(base_state), llm_service=llm
                    )
                    vr = VisualReport.model_validate(out["visual_report"])
                    self.assertEqual(vr.status, "fallback")
                    self.assertIsNotNone(vr.fallback_reason)
                    self.assertNotIn("errors.pydantic.dev", vr.fallback_reason or "")
                    self.assertNotIn("\n", vr.fallback_reason or "")
                    self.assertLessEqual(len(vr.fallback_reason or ""), 160)
                    self.assertFalse(vr.grounding.passed)
                finally:
                    await llm.close()

    def test_visual_prompt_includes_exact_nested_schema_and_enums(self) -> None:
        from app.planning.visual_prompts import build_visual_report_prompt

        sample = _load_sample_report()
        facts = build_facts_pack(
            query="Compare Mercedes and Ferrari",
            final_report=sample["report_data"],
        )
        prompt = build_visual_report_prompt(
            query="Compare Mercedes and Ferrari",
            facts=facts,
            supporting_evidence=sample["report_data"]["supporting_evidence"],
        )
        self.assertIn("decisive | significant | minor | info", prompt)
        self.assertIn('"driver_code"', prompt)
        self.assertIn('"evidence_ids"', prompt)

    async def test_graph_runs_compose_visual_report_and_approval_rejected_unchanged(
        self,
    ) -> None:
        plan_payload = {
            "tasks": [
                {
                    "task_type": "strategy_analysis",
                    "description": "Compare McLaren and Ferrari pit stops",
                    "required_data": ["pit_stops", "stints", "laps", "race_control"],
                }
            ],
            "requires_historical_data": True,
        }
        llm, _ = _make_fake_llm(
            [
                (200, plan_payload),
                # Graph visual report gets a minimal valid fallback or ready payload:
                # even on schema mismatch it stays failure-safe; verify compose_visual_report runs!
                (200, {"verdict_headline": "Invalid so triggers controlled fallback"}),
                (200, {"verdict_headline": "Invalid so triggers controlled fallback"}),
            ]
        )
        try:
            graph = build_research_graph(
                llm_service=llm,
                mcp_client_factory=_make_mcp_factory(),
                checkpointer=InMemorySaver(),
            )
            result = await graph.ainvoke(
                {
                    "query": "Compare McLaren and Ferrari pit stops",
                    "season": 2024,
                    "grand_prix": "Abu Dhabi",
                    "thread_id": "visual-graph-thread",
                    "require_approval": False,
                },
                config=get_thread_config("visual-graph-thread"),
            )
            self.assertIn("final_report", result)
            self.assertIn("visual_report", result)
            FinalResearchReport.model_validate(result["final_report"])
            VisualReport.model_validate(result["visual_report"])

            # Approval-rejected path must still terminate without visual_report
            paused = await graph.ainvoke(
                {
                    "query": "Compare pit stops",
                    "season": 2024,
                    "grand_prix": "Abu Dhabi",
                    "thread_id": "visual-reject-thread",
                    "require_approval": True,
                },
                config=get_thread_config("visual-reject-thread"),
            )
            self.assertIn("__interrupt__", paused)
            rejected = await graph.ainvoke(
                Command(resume={"approved": False, "comment": "Stop"}),
                config=get_thread_config("visual-reject-thread"),
            )
            self.assertNotIn("final_report", rejected)
            self.assertIsNone(rejected.get("visual_report"))
        finally:
            await llm.close()

    def test_facts_pack_includes_session_results_and_marks_answerable(self) -> None:
        sample = _load_sample_report()
        report_data = dict(sample["report_data"])
        evidence = list(report_data.get("supporting_evidence") or [])
        evidence.append(
            {
                "claim": "NOR (McLaren) finished P1 in 58 laps (LEADER)",
                "analyst": "race_researcher",
                "source_endpoint": "/session_result",
                "session_key": 9662,
                "verification_status": "verified",
                "confidence": 1.0,
                "source_reference": {"driver_number": 4},
                "supporting_data": {
                    "driver_number": 4,
                    "position": 1,
                    "gap_to_leader": 0,
                    "number_of_laps": 58,
                    "dnf": False,
                    "dns": False,
                    "dsq": False,
                },
            }
        )
        report_data["supporting_evidence"] = evidence

        facts = build_facts_pack(
            query="Who won the race and what was the gap?",
            final_report=report_data,
        )
        self.assertEqual(len(facts.results), 1)
        self.assertEqual(facts.results[0].position, 1)
        self.assertEqual(facts.results[0].driver_code, "NOR")
        self.assertEqual(facts.results[0].status_flag, "FINISHED")
        res_part = next(
            p for p in facts.answerable_parts if "Final race result" in p.question_part
        )
        self.assertTrue(res_part.covered)

    def test_validator_matches_openf1_team_aliases(self) -> None:
        from app.graph.visual_schemas import VisualNarrative
        from app.graph.visual_validator import validate_visual_narrative

        sample = _load_sample_report()
        report_data = dict(sample["report_data"])
        evidence = list(report_data.get("supporting_evidence") or [])
        evidence.append(
            {
                "claim": "HAD (Red Bull Racing) finished P3 (Finished, gap +12.5s, 78 laps).",
                "analyst": "race_researcher",
                "source_endpoint": "/session_result",
                "session_key": 9839,
                "verification_status": "verified",
                "confidence": 1.0,
                "source_reference": {"driver_number": 6},
                "supporting_data": {
                    "driver_number": 6,
                    "position": 3,
                    "gap_to_leader": 12.5,
                    "number_of_laps": 78,
                    "dnf": False,
                    "dns": False,
                    "dsq": False,
                },
            }
        )
        report_data["supporting_evidence"] = evidence
        facts = build_facts_pack(
            query="Compare Mercedes and Ferrari at 2024 Abu Dhabi",
            final_report=report_data,
            season=2025,
            retrieved_data={
                "drivers": [
                    {"driver_number": 6, "name_acronym": "HAD", "team_name": "Red Bull Racing"},
                ]
            },
        )
        payload = _valid_visual_narrative_payload(
            overrides={
                "team_comparison": {
                    "text": "Ferrari pitted first on Lap 8 while Red Bull Racing and Red Bull trailed.",
                    "evidence_ids": [0],
                },
            }
        )
        narrative = VisualNarrative.model_validate(payload)
        issues = validate_visual_narrative(
            narrative,
            facts=facts,
            query="Compare Mercedes and Ferrari at 2024 Abu Dhabi",
            supporting_evidence=evidence,
        )
        self.assertEqual(issues, [])

    def test_facts_pack_excludes_red_flag_pit_holds_from_team_averages_and_first_stop(self) -> None:
        sample = _load_sample_report()
        report_data = dict(sample["report_data"])
        report_data["decisive_strategic_moments"] = ["Lap 2: [Other] RED FLAG - RACE SUSPENDED"]
        report_data["supporting_evidence"] = [
            {
                "claim": "NOR (McLaren) finished P1 (Finished, gap Leader, 72 laps).",
                "analyst": "race_researcher",
                "source_endpoint": "/session_result",
                "session_key": 11353,
                "verification_status": "verified",
                "confidence": 0.98,
                "source_reference": {"driver_number": 1},
                "supporting_data": {"driver_number": 1, "position": 1, "gap_to_leader": 0, "number_of_laps": 72},
            }
        ]
        retrieved = {
            "session": {"session_key": 11353, "year": 2026, "location": "Zandvoort"},
            "drivers": [
                {"driver_number": 1, "name_acronym": "NOR", "team_name": "McLaren"},
                {"driver_number": 12, "name_acronym": "ANT", "team_name": "Mercedes"},
            ],
            "pit_stops": [
                {"driver_number": 1, "lap_number": 2, "pit_duration": 1571.5},
                {"driver_number": 12, "lap_number": 2, "pit_duration": 1572.5},
                {"driver_number": 1, "lap_number": 21, "pit_duration": 18.074},
                {"driver_number": 1, "lap_number": 47, "pit_duration": 17.5},
                {"driver_number": 12, "lap_number": 21, "pit_duration": 18.7},
                {"driver_number": 12, "lap_number": 40, "pit_duration": 17.7},
            ],
            "race_control": [
                {"lap_number": 2, "category": "Flag", "message": "RED FLAG - RACE SUSPENDED"}
            ],
        }
        facts = build_facts_pack(
            query="How did the restart order on lap 3 affect pit stop windows?",
            final_report=report_data,
            season=2026,
            retrieved_data=retrieved,
        )
        self.assertEqual(facts.kpis.total_laps, 72)
        by_team = {t.team: t for t in facts.derived.teams}
        self.assertEqual(by_team["McLaren"].first_stop_lap, 21)
        self.assertEqual(by_team["McLaren"].pit_stop_count, 2)
        self.assertLess(by_team["McLaren"].mean_pit_duration_s or 999, 25.0)
        self.assertAlmostEqual(by_team["McLaren"].mean_pit_duration_s or 0.0, 17.787, places=3)
        self.assertTrue(
            any("red-flag or prolonged pit-lane hold" in f for f in facts.data_quality_flags)
        )
