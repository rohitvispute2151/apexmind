"""Final report synthesizer node producing all required report sections."""

from typing import Any

from app.core.resilience import sanitize_untrusted_text
from app.graph.schemas import (
    AnalystOutput,
    FinalResearchReport,
    VerificationResult,
)
from app.graph.state import ResearchGraphState


async def synthesize_report_node(state: ResearchGraphState) -> dict[str, Any]:
    """Step 6: Synthesize verified analyst findings into a structured final report."""
    retrieved = state.get("retrieved_data") or {}
    session = retrieved.get("session") or {}
    verification = VerificationResult.model_validate(
        state.get("verification_result") or {}
    )

    race_out = (
        AnalystOutput.model_validate(state["race_research_output"])
        if state.get("race_research_output")
        else AnalystOutput(analyst="race_researcher", summary="No race summary.")
    )
    strategy_out = (
        AnalystOutput.model_validate(state["strategy_analysis_output"])
        if state.get("strategy_analysis_output")
        else AnalystOutput(analyst="strategy_analyst", summary="No strategy summary.")
    )
    tyre_out = (
        AnalystOutput.model_validate(state["tyre_analysis_output"])
        if state.get("tyre_analysis_output")
        else AnalystOutput(analyst="tyre_analyst", summary="No tyre summary.")
    )

    raw_gp = (
        session.get("location")
        or session.get("country_name")
        or state.get("grand_prix")
        or "Grand Prix"
    )
    gp_name = sanitize_untrusted_text(str(raw_gp), max_length=80) or "Grand Prix"
    season = session.get("year") or state.get("season") or ""
    title = f"{season} {gp_name} Strategy & Performance Report".strip()
    safe_query = sanitize_untrusted_text(state["query"], max_length=500)

    executive_summary = (
        f"Research question: {safe_query} — "
        f"Confidence: {verification.uncertainty_label}. "
        f"Verified {len(verification.verified_claims)} evidence-backed claim(s) across "
        f"race context, pit-stop strategy, and tyre stint performance"
        + (
            f" ({len(verification.unsupported_claims)} claim(s) flagged as unsupported)."
            if verification.unsupported_claims
            else "."
        )
    )

    race_findings = race_out.findings or [race_out.summary]
    strategy_findings = strategy_out.findings or [strategy_out.summary]
    tyre_findings = tyre_out.findings or [tyre_out.summary]

    race_context = " ".join(race_findings)
    team_strategy_comparison = " ".join(strategy_findings)
    tyre_and_stint_analysis = " ".join(tyre_findings)

    decisive_moments = race_out.timeline[:10]
    if not decisive_moments:
        decisive_moments = [
            f for f in strategy_out.findings if "pit stop" in f.lower() or "undercut" in f.lower()
        ][:5]

    limitations: list[str] = []
    if verification.uncertainty_reason:
        limitations.append(
            f"Uncertainty assessment ({verification.uncertainty_label}): {verification.uncertainty_reason}"
        )
    limitations.extend(race_out.caveats)
    limitations.extend(strategy_out.caveats)
    limitations.extend(tyre_out.caveats)
    limitations.extend(verification.notes)
    if verification.missing_data:
        limitations.append(f"Missing datasets: {', '.join(verification.missing_data)}.")
    for err in retrieved.get("errors") or []:
        limitations.append(f"Retrieval error: {err}")
    for bad in verification.unsupported_claims:
        limitations.append(
            f"Unverified claim ({bad.verification_status}): {bad.claim} [{bad.verification_note}]"
        )
    limitations = list(dict.fromkeys(limitations))

    evidence_lines = [
        f"- [{ev.source_name}:{ev.source_endpoint}] (session={ev.session_key}, confidence={ev.confidence:.2f}) {ev.claim}"
        for ev in verification.verified_claims
    ]
    classification_lines = [
        ev.claim
        for ev in verification.verified_claims
        if ev.source_endpoint == "/session_result"
    ]
    markdown_sections = [
        f"# {title}",
        "## Executive Summary",
        executive_summary,
        "## Race Context",
        "\n".join(f"- {item}" for item in race_findings),
    ]
    if classification_lines:
        markdown_sections += [
            "## Final Session Classification",
            "\n".join(f"- {item}" for item in classification_lines),
        ]
    markdown_sections += [
        "## Team Strategy Comparison",
        "\n".join(f"- {item}" for item in strategy_findings),
        "## Tyre and Stint Analysis",
        "\n".join(f"- {item}" for item in tyre_findings),
        "## Decisive Strategic Moments",
        "\n".join(f"- {m}" for m in decisive_moments) or "- None identified from available data.",
        "## Supporting Evidence and Source References",
        "\n".join(evidence_lines) or "- No verified claims recorded.",
        "## Limitations and Uncertain Conclusions",
        "\n".join(f"- {lim}" for lim in limitations) or "- None reported.",
    ]

    report = FinalResearchReport(
        title=title,
        executive_summary=executive_summary,
        race_context=race_context,
        team_strategy_comparison=team_strategy_comparison,
        tyre_and_stint_analysis=tyre_and_stint_analysis,
        decisive_strategic_moments=decisive_moments,
        supporting_evidence=verification.verified_claims,
        limitations_and_uncertainties=limitations,
        uncertainty_label=verification.uncertainty_label,
        uncertainty_reason=verification.uncertainty_reason,
        markdown_content="\n\n".join(markdown_sections),
    )
    return {
        "final_report": report.model_dump(mode="json"),
        "iteration_count": state.get("iteration_count", 0) + 1,
    }
