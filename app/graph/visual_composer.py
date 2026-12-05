"""LangGraph compose_visual_report node turning verified research data into a visual report."""

from datetime import datetime, timezone
from typing import Any

from app.core.config import get_settings
from app.core.logging import get_logger
from app.graph.state import ResearchGraphState
from app.graph.visual_facts import build_facts_pack
from app.graph.visual_schemas import (
    GroundingSummary,
    VisualFactsPack,
    VisualNarrative,
    VisualReport,
)
from app.graph.visual_validator import validate_visual_narrative
from app.planning.visual_prompts import (
    VISUAL_REPORT_SYSTEM_PROMPT,
    build_visual_report_prompt,
)
from app.services.llm import (
    LLMError,
    LLMRateLimitError,
    LLMResponseFormatError,
    LLMService,
    LLMTimeoutError,
)

logger = get_logger(__name__)


def _friendly_fallback_reason(exc: Exception) -> str:
    if isinstance(exc, LLMTimeoutError):
        return "Visual briefing timed out; showing verified dossier."
    if isinstance(exc, LLMRateLimitError):
        return "LLM rate limit reached while composing visual briefing; showing verified dossier."
    if isinstance(exc, LLMResponseFormatError):
        return "Visual briefing output did not match the expected structure; showing verified dossier."
    if isinstance(exc, LLMError):
        return "Visual briefing service unavailable; showing verified dossier."
    return "Visual briefing unavailable; showing verified dossier."
def _build_fallback_report(
    *,
    facts: VisualFactsPack,
    reason: str,
    model_name: str | None = None,
    issues: list[str] | None = None,
) -> dict[str, Any]:
    report = VisualReport(
        schema_version=1,
        status="fallback",
        fallback_reason=reason,
        generated_at=datetime.now(timezone.utc).isoformat(),
        model=model_name,
        facts=facts,
        narrative=None,
        grounding=GroundingSummary(passed=False, issues=issues or [reason]),
    )
    return report.model_dump(mode="json")


async def compose_visual_report_node(
    state: ResearchGraphState,
    *,
    llm_service: LLMService | None = None,
) -> dict[str, Any]:
    """Step 8: Compose a grounded VisualReport from verified facts and LLM narrative.

    Failure-safe and idempotent: never raises or fails the research job, and skips
    LLM execution if `visual_report` is already present in state.
    """
    existing = state.get("visual_report")
    if existing is not None:
        return {}

    cfg = get_settings()
    final_report = state.get("final_report") or {}
    retrieved = state.get("retrieved_data") or {}
    verification = state.get("verification_result") or {}
    supporting_evidence: list[dict[str, Any]] = list(
        final_report.get("supporting_evidence") or []
    )
    query = str(state.get("query") or "")

    facts = build_facts_pack(
        query=query,
        final_report=final_report,
        retrieved_data=retrieved,
        season=state.get("season"),
        grand_prix=state.get("grand_prix"),
        verification_result=verification,
    )

    if not cfg.visual_report_enabled:
        return {
            "visual_report": _build_fallback_report(
                facts=facts,
                reason="Visual report generation is disabled (VISUAL_REPORT_ENABLED=false)",
            ),
            "iteration_count": state.get("iteration_count", 0) + 1,
        }

    if not supporting_evidence:
        return {
            "visual_report": _build_fallback_report(
                facts=facts,
                reason="Insufficient verified evidence to compose a grounded visual report",
            ),
            "iteration_count": state.get("iteration_count", 0) + 1,
        }

    llm = llm_service or LLMService()
    owns_llm = llm_service is None
    effective_model = cfg.visual_report_model or llm.model

    try:
        validation_errors: list[str] | None = None
        last_reason = "Visual report generation failed"
        last_issues: list[str] = []

        for attempt in range(2):
            user_prompt = build_visual_report_prompt(
                query=query,
                facts=facts,
                supporting_evidence=supporting_evidence,
                conversation_summary=state.get("conversation_summary"),
                validation_errors=validation_errors,
            )
            try:
                narrative = await llm.complete_json(
                    system_prompt=VISUAL_REPORT_SYSTEM_PROMPT,
                    user_prompt=user_prompt,
                    response_schema=VisualNarrative,
                    model=cfg.visual_report_model,
                    temperature=cfg.visual_report_temperature,
                    max_tokens=cfg.visual_report_max_tokens,
                    timeout_seconds=cfg.visual_report_timeout_seconds,
                )
            except LLMResponseFormatError as exc:
                last_reason = _friendly_fallback_reason(exc)
                last_issues = [str(exc)]
                validation_errors = last_issues
                logger.warning(
                    "Visual narrative schema error; retrying once"
                    if attempt == 0
                    else "Visual narrative schema retry failed; falling back",
                    extra={"path": str(exc)[:300]},
                )
                continue
            except LLMError as exc:
                last_reason = _friendly_fallback_reason(exc)
                last_issues = [str(exc)]
                logger.warning(
                    "Visual report LLM error; falling back to dossier",
                    extra={"path": str(exc)[:300]},
                )
                break
            except Exception as exc:
                last_reason = _friendly_fallback_reason(exc)
                last_issues = [str(exc)]
                logger.warning(
                    "Unexpected visual report failure; falling back to dossier",
                    extra={"path": str(exc)[:300]},
                )
                break

            issues = validate_visual_narrative(
                narrative,
                facts=facts,
                query=query,
                supporting_evidence=supporting_evidence,
            )
            if not issues:
                report = VisualReport(
                    schema_version=1,
                    status="ready",
                    fallback_reason=None,
                    generated_at=datetime.now(timezone.utc).isoformat(),
                    model=effective_model,
                    facts=facts,
                    narrative=narrative,
                    grounding=GroundingSummary(passed=True, issues=[]),
                )
                logger.info(
                    "Visual report composed and grounded",
                    extra={"path": "compose_visual_report"},
                )
                return {
                    "visual_report": report.model_dump(mode="json"),
                    "iteration_count": state.get("iteration_count", 0) + 1,
                }

            last_issues = issues
            last_reason = (
                "Visual briefing failed grounding checks; showing verified dossier."
            )
            validation_errors = issues
            logger.warning(
                "Visual narrative failed grounding; retrying once"
                if attempt == 0
                else "Visual narrative grounding retry failed; falling back",
                extra={"path": "; ".join(issues[:3])},
            )

        return {
            "visual_report": _build_fallback_report(
                facts=facts,
                reason=last_reason,
                model_name=effective_model,
                issues=last_issues,
            ),
            "iteration_count": state.get("iteration_count", 0) + 1,
        }
    finally:
        if owns_llm:
            await llm.close()
