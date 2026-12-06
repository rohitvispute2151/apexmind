"""Orchestrates LangGraph research execution, PostgreSQL checkpointing, and research history."""

from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from langgraph.errors import GraphRecursionError
from langgraph.types import Command
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.logging import get_logger
from app.core.resilience import sanitize_untrusted_text
from app.db.models import ResearchJob, ResearchReport
from app.graph.checkpointer import (
    get_job_checkpoint_thread_id,
    get_thread_config,
    postgres_checkpointer,
)
from app.repositories.research_repository import ResearchRepository

logger = get_logger(__name__)

MAX_CONVERSATION_SUMMARY_CHARS = 1200


def build_compact_conversation_summary(
    *,
    previous_summary: str | None,
    query: str,
    report_title: str,
    executive_summary: str,
) -> str:
    """Maintain a compact rolling summary of research completed on a conversation thread."""
    safe_query = sanitize_untrusted_text(query, max_length=140)
    safe_title = sanitize_untrusted_text(report_title, max_length=100)
    first_line = executive_summary.strip().splitlines()[0] if executive_summary else ""
    safe_exec = sanitize_untrusted_text(first_line, max_length=160)
    entry = f"- Q: {safe_query} | Report: {safe_title} ({safe_exec})"

    lines = [
        sanitize_untrusted_text(line, max_length=420)
        for line in (previous_summary or "").splitlines()
        if line.strip()
    ]
    lines.append(entry)

    while len("\n".join(lines)) > MAX_CONVERSATION_SUMMARY_CHARS and len(lines) > 1:
        lines.pop(0)
    return "\n".join(lines)[:MAX_CONVERSATION_SUMMARY_CHARS]


def _extract_interrupt_payload(result: dict[str, Any]) -> dict[str, Any] | None:
    interrupts = result.get("__interrupt__")
    if not interrupts:
        return None
    first = interrupts[0]
    value = getattr(first, "value", first)
    return value if isinstance(value, dict) else {"value": value}


def _build_thread_history_inputs(
    turns: list[tuple[ResearchJob, ResearchReport | None]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Build bounded previous_queries and previous_results payloads for ResearchGraphState."""
    previous_queries: list[dict[str, Any]] = []
    previous_results: list[dict[str, Any]] = []

    for prev_job, prev_report in turns:
        previous_queries.append(
            {
                "job_id": str(prev_job.id),
                "query": sanitize_untrusted_text(prev_job.query, max_length=400),
                "season": prev_job.season,
                "grand_prix": sanitize_untrusted_text(
                    prev_job.grand_prix, max_length=80
                )
                if prev_job.grand_prix
                else None,
                "created_at": (
                    prev_job.created_at.isoformat() if prev_job.created_at else None
                ),
            }
        )
        if prev_report is None:
            continue
        rdata = prev_report.report_data if isinstance(prev_report.report_data, dict) else {}
        evidence = rdata.get("supporting_evidence") or []
        session_key = next(
            (
                ev.get("session_key")
                for ev in evidence
                if isinstance(ev, dict) and ev.get("session_key") is not None
            ),
            None,
        )
        compact_evidence = [
            {
                "endpoint": ev.get("source_endpoint"),
                "claim": sanitize_untrusted_text(str(ev.get("claim") or ""), max_length=180),
                "driver_number": (ev.get("supporting_data") or {}).get("driver_number")
                if isinstance(ev.get("supporting_data"), dict)
                else None,
            }
            for ev in evidence[:10]
            if isinstance(ev, dict)
        ]
        previous_results.append(
            {
                "job_id": str(prev_job.id),
                "query": sanitize_untrusted_text(prev_job.query, max_length=400),
                "season": prev_job.season,
                "grand_prix": sanitize_untrusted_text(
                    prev_job.grand_prix, max_length=80
                )
                if prev_job.grand_prix
                else None,
                "session_key": session_key,
                "title": sanitize_untrusted_text(prev_report.title, max_length=160),
                "executive_summary": sanitize_untrusted_text(
                    prev_report.executive_summary or rdata.get("executive_summary") or "",
                    max_length=400,
                ),
                "race_context": sanitize_untrusted_text(
                    str(rdata.get("race_context") or ""), max_length=500
                ),
                "team_strategy_comparison": sanitize_untrusted_text(
                    str(rdata.get("team_strategy_comparison") or ""), max_length=500
                ),
                "tyre_and_stint_analysis": sanitize_untrusted_text(
                    str(rdata.get("tyre_and_stint_analysis") or ""), max_length=500
                ),
                "decisive_strategic_moments": [
                    sanitize_untrusted_text(str(m), max_length=200)
                    for m in (rdata.get("decisive_strategic_moments") or [])[:5]
                ],
                "key_evidence": compact_evidence,
            }
        )

    return previous_queries, previous_results


class ResearchRunner:
    """Runs and resumes checkpointed LangGraph research jobs via ResearchRepository."""

    def __init__(self, *, compiled_graph: Any | None = None) -> None:
        self._compiled_graph = compiled_graph

    async def _persist_completion(
        self,
        repo: ResearchRepository,
        job: ResearchJob,
        result: dict[str, Any],
    ) -> None:
        final_report = result.get("final_report")
        if final_report is None:
            decision = result.get("approval_decision") or {}
            job.status = "cancelled" if decision.get("approved") is False else "failed"
            job.error_message = (
                "Research rejected at approval gate"
                if decision.get("approved") is False
                else "Workflow ended without final_report"
            )
            job.completed_at = datetime.now(timezone.utc)
            repo.add_agent_event(
                job_id=job.id,
                node_name="approval_gate",
                event_type="approval_rejected",
                status=job.status,
                output_metadata=decision,
            )
            await repo.commit()
            return

        report_payload = dict(final_report)
        visual_report = result.get("visual_report")
        if visual_report is not None:
            report_payload["visual_report"] = visual_report

        await repo.save_report_with_evidence(
            job_id=job.id,
            user_id=job.user_id,
            final_report=report_payload,
        )

        conversation = await repo.get_conversation_by_id(
            job.conversation_id, user_id=job.user_id
        )
        if conversation is not None:
            conversation.summary = build_compact_conversation_summary(
                previous_summary=conversation.summary,
                query=job.query,
                report_title=report_payload["title"],
                executive_summary=report_payload.get("executive_summary") or "",
            )

        job.status = "completed"
        job.progress = 100
        job.research_plan = result.get("plan")
        job.completed_at = datetime.now(timezone.utc)
        repo.add_agent_event(
            job_id=job.id,
            node_name="compose_visual_report",
            event_type="workflow_completed",
            status="completed",
            output_metadata={
                "evidence_count": len(report_payload.get("supporting_evidence") or []),
                "retrieval_pass": result.get("retrieval_pass"),
                "visual_report_status": (
                    visual_report.get("status") if isinstance(visual_report, dict) else None
                ),
            },
        )
        await repo.commit()

    async def execute_job(
        self,
        session: AsyncSession,
        job_id: UUID,
        *,
        user_id: UUID | None = None,
        require_approval: bool = False,
    ) -> dict[str, Any]:
        """Run a research job with PostgreSQL checkpointing and crash recovery."""
        cfg = get_settings()
        repo = ResearchRepository(session)
        job = await repo.get_job_by_id(job_id, user_id=user_id)
        if job is None:
            raise ValueError(f"ResearchJob '{job_id}' not found")
        effective_user_id = user_id or getattr(job, "user_id", None)

        if job.status == "completed":
            return {"status": "completed", "interrupt": None}

        existing_report = await repo.get_report_by_job_id(
            job.id, user_id=effective_user_id
        )
        if existing_report is not None:
            job.status = "completed"
            job.progress = 100
            job.completed_at = job.completed_at or datetime.now(timezone.utc)
            await repo.commit()
            return {"status": "completed", "interrupt": None}

        if job.status == "running" and job.started_at is not None:
            job.retry_count += 1
            if job.retry_count > cfg.worker_max_recovery_attempts:
                job.status = "failed"
                job.error_message = (
                    f"Worker crash recovery limit exceeded ({cfg.worker_max_recovery_attempts})"
                )
                job.completed_at = datetime.now(timezone.utc)
                repo.add_agent_event(
                    job_id=job.id,
                    node_name="worker",
                    event_type="worker_recovery_exhausted",
                    status="failed",
                    error_message=job.error_message,
                )
                await repo.commit()
                return {"status": "failed", "interrupt": None}
            repo.add_agent_event(
                job_id=job.id,
                node_name="worker",
                event_type="worker_recovery_started",
                status="running",
                input_metadata={"retry_count": job.retry_count},
            )

        conversation = await repo.get_conversation_by_id(
            job.conversation_id, user_id=effective_user_id
        )
        conversation_summary = conversation.summary if conversation else None
        previous_queries: list[dict[str, Any]] = []
        previous_results: list[dict[str, Any]] = []
        if conversation is not None:
            prior_turns = await repo.list_completed_thread_turns(
                job.thread_id,
                user_id=effective_user_id,
                exclude_job_id=job.id,
                limit=5,
            )
            previous_queries, previous_results = _build_thread_history_inputs(prior_turns)

        job.status = "running"
        job.error_message = None
        job.started_at = job.started_at or datetime.now(timezone.utc)
        job.progress = max(job.progress or 0, 10)
        await repo.commit()

        initial_state = {
            "query": job.query,
            "season": job.season,
            "grand_prix": job.grand_prix,
            "thread_id": job.thread_id,
            **({"user_id": str(effective_user_id)} if effective_user_id else {}),
            "conversation_summary": conversation_summary,
            "previous_queries": previous_queries,
            "previous_results": previous_results,
            "require_approval": require_approval,
            "plan": None,
            "approval_decision": None,
            "retrieved_data": {},
            "retrieval_pass": 0,
            "targeted_data_requests": [],
            "race_research_output": None,
            "strategy_analysis_output": None,
            "tyre_analysis_output": None,
            "verification_result": None,
            "research_passes": 0,
            "iteration_count": 0,
            "max_iterations": cfg.max_graph_iterations,
            "max_research_passes": cfg.max_research_passes,
            "final_report": None,
            "visual_report": None,
        }
        checkpoint_id = get_job_checkpoint_thread_id(
            job.thread_id, job.id, user_id=effective_user_id
        )
        config = get_thread_config(
            checkpoint_id, recursion_limit=cfg.max_graph_iterations
        )

        try:
            if self._compiled_graph is not None:
                result = await self._compiled_graph.ainvoke(initial_state, config=config)
            else:
                from app.graph.workflow import build_research_graph

                async with postgres_checkpointer() as checkpointer:
                    graph = build_research_graph(checkpointer=checkpointer)
                    result = await graph.ainvoke(initial_state, config=config)
        except GraphRecursionError as exc:
            job.status = "failed"
            job.error_message = (
                f"Maximum graph iteration limit reached ({cfg.max_graph_iterations})"
            )
            job.completed_at = datetime.now(timezone.utc)
            repo.add_agent_event(
                job_id=job.id,
                node_name="workflow",
                event_type="iteration_limit_exceeded",
                status="failed",
                error_message=str(exc),
            )
            await repo.commit()
            raise
        except Exception as exc:
            job.status = "failed"
            job.error_message = str(exc)
            job.completed_at = datetime.now(timezone.utc)
            repo.add_agent_event(
                job_id=job.id,
                node_name="workflow",
                event_type="workflow_failed",
                status="failed",
                error_message=str(exc),
            )
            await repo.commit()
            raise

        interrupt_payload = _extract_interrupt_payload(result)
        if interrupt_payload is not None:
            job.status = "waiting_for_approval"
            job.progress = 25
            job.research_plan = result.get("plan")
            repo.add_agent_event(
                job_id=job.id,
                node_name="approval_gate",
                event_type="approval_interrupt",
                status="waiting_for_approval",
                output_metadata=interrupt_payload,
            )
            await repo.commit()
            return {"status": "waiting_for_approval", "interrupt": interrupt_payload}

        await self._persist_completion(repo, job, result)
        return {"status": job.status, "interrupt": None}

    async def resume_job(
        self,
        session: AsyncSession,
        job_id: UUID,
        *,
        user_id: UUID | None = None,
        approved: bool,
        comment: str | None = None,
    ) -> dict[str, Any]:
        """Resume an interrupted research job on the same thread_id with the human decision."""
        repo = ResearchRepository(session)
        job = await repo.get_job_by_id(job_id, user_id=user_id)
        if job is None:
            raise ValueError(f"ResearchJob '{job_id}' not found")
        effective_user_id = user_id or getattr(job, "user_id", None)

        job.status = "running"
        job.progress = max(job.progress or 0, 35)
        job.error_message = None
        job.retry_count += 1
        repo.add_agent_event(
            job_id=job.id,
            node_name="approval_gate",
            event_type="approval_resumed",
            status="running",
            input_metadata={"approved": approved, "comment": comment},
        )
        await repo.commit()

        cfg = get_settings()
        checkpoint_id = get_job_checkpoint_thread_id(
            job.thread_id, job.id, user_id=effective_user_id
        )
        config = get_thread_config(
            checkpoint_id, recursion_limit=cfg.max_graph_iterations
        )
        resume_cmd = Command(resume={"approved": approved, "comment": comment})

        try:
            if self._compiled_graph is not None:
                result = await self._compiled_graph.ainvoke(resume_cmd, config=config)
            else:
                from app.graph.workflow import build_research_graph

                async with postgres_checkpointer() as checkpointer:
                    graph = build_research_graph(checkpointer=checkpointer)
                    result = await graph.ainvoke(resume_cmd, config=config)
        except Exception as exc:
            job.status = "failed"
            job.error_message = str(exc)
            job.completed_at = datetime.now(timezone.utc)
            await repo.commit()
            raise

        await self._persist_completion(repo, job, result)
        return {"status": job.status}
