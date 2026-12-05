"""Deterministic evidence verifier and bounded verification router."""

from typing import Any

from app.core.config import get_settings
from app.core.logging import get_logger
from app.graph.schemas import (
    AnalystOutput,
    ClaimEvidence,
    UncertaintyLabel,
    VerificationResult,
)
from app.graph.state import ResearchGraphState
from app.planning.schemas import DATA_TO_MCP_TOOL

logger = get_logger(__name__)


def _with_status(
    claim: ClaimEvidence,
    *,
    status: str,
    note: str | None = None,
) -> ClaimEvidence:
    if status == "verified":
        u_label = "low" if claim.confidence >= 0.85 else "moderate"
    else:
        u_label = "high"
    return claim.model_copy(
        update={
            "verification_status": status,
            "uncertainty_label": u_label,
            "verification_note": note,
        }
    )


def _verify_claim_against_data(
    claim: ClaimEvidence,
    retrieved_data: dict[str, Any],
) -> ClaimEvidence:
    """Verify a single ClaimEvidence deterministically against retrieved OpenF1 data."""
    session = retrieved_data.get("session") or {}
    session_key = session.get("session_key")
    fetched_endpoints = set(retrieved_data.get("fetched_endpoints") or [])

    if not claim.supporting_data:
        return _with_status(
            claim,
            status="unsupported",
            note="Claim lacks supporting_data metrics.",
        )

    if session_key is None or claim.session_key != session_key:
        return _with_status(
            claim,
            status="conflicting",
            note=(
                f"Claim session_key ({claim.session_key}) does not match "
                f"retrieved session ({session_key})."
            ),
        )

    if claim.source_endpoint not in fetched_endpoints:
        return _with_status(
            claim,
            status="unsupported",
            note=f"Source endpoint '{claim.source_endpoint}' was not retrieved.",
        )

    endpoint = claim.source_endpoint
    ref = claim.source_reference

    if endpoint == "/sessions":
        return _with_status(claim, status="verified")

    if endpoint == "/pit":
        pits = retrieved_data.get("pit_stops") or []
        drv = ref.get("driver_number")
        lap = ref.get("lap_number")
        matched_pit = next(
            (
                p
                for p in pits
                if p.get("driver_number") == drv and p.get("lap_number") == lap
            ),
            None,
        )
        if matched_pit is None:
            return _with_status(
                claim,
                status="conflicting",
                note=f"No pit stop found for driver {drv} on lap {lap}.",
            )
        claimed_dur = claim.supporting_data.get("pit_duration")
        actual_dur = matched_pit.get("pit_duration")
        if (
            claimed_dur is not None
            and actual_dur is not None
            and abs(float(claimed_dur) - float(actual_dur)) > 0.25
        ):
            return _with_status(
                claim,
                status="conflicting",
                note=(
                    f"Claimed pit_duration ({claimed_dur}s) conflicts with "
                    f"retrieved value ({actual_dur}s)."
                ),
            )
        return _with_status(claim, status="verified")

    if endpoint == "/stints":
        stints_map = retrieved_data.get("stints") or {}
        drv = str(ref.get("driver_number"))
        drv_stints = stints_map.get(drv) or []
        if not drv_stints:
            return _with_status(
                claim,
                status="unsupported",
                note=f"No stint records retrieved for driver {drv}.",
            )
        compound = claim.supporting_data.get("compound")
        if compound is not None and not any(
            s.get("compound") == compound for s in drv_stints
        ):
            return _with_status(
                claim,
                status="conflicting",
                note=f"Compound '{compound}' not found in driver {drv} stints.",
            )
        return _with_status(claim, status="verified")

    if endpoint == "/laps":
        laps_map = retrieved_data.get("laps") or {}
        drv = str(ref.get("driver_number"))
        drv_laps = laps_map.get(drv) or []
        if not drv_laps:
            return _with_status(
                claim,
                status="unsupported",
                note=f"No lap records retrieved for driver {drv}.",
            )
        claimed_count = claim.supporting_data.get("lap_count")
        if claimed_count is not None and int(claimed_count) != len(drv_laps):
            return _with_status(
                claim,
                status="conflicting",
                note=(
                    f"Claimed lap_count ({claimed_count}) conflicts with "
                    f"retrieved lap count ({len(drv_laps)})."
                ),
            )
        return _with_status(claim, status="verified")

    if endpoint == "/race_control":
        rc = retrieved_data.get("race_control") or []
        if not rc:
            return _with_status(
                claim,
                status="unsupported",
                note="Race-control dataset is empty.",
            )
        claimed_total = claim.supporting_data.get("total_messages")
        if claimed_total is not None and int(claimed_total) != len(rc):
            return _with_status(
                claim,
                status="conflicting",
                note=(
                    f"Claimed total_messages ({claimed_total}) conflicts with "
                    f"retrieved race-control messages ({len(rc)})."
                ),
            )
        return _with_status(claim, status="verified")

    if endpoint == "/weather":
        weather = retrieved_data.get("weather") or []
        if not weather:
            return _with_status(
                claim,
                status="unsupported",
                note="Weather dataset is empty.",
            )
        return _with_status(claim, status="verified")

    if endpoint == "/session_result":
        results = retrieved_data.get("session_results") or []
        if not results:
            return _with_status(
                claim,
                status="unsupported",
                note="Session result dataset is empty.",
            )
        drv = ref.get("driver_number")
        matched_row = next(
            (r for r in results if r.get("driver_number") == drv),
            None,
        )
        if matched_row is None:
            return _with_status(
                claim,
                status="conflicting",
                note=f"No session_result record found for driver {drv}.",
            )
        claimed_pos = claim.supporting_data.get("position")
        if claimed_pos is not None and matched_row.get("position") != claimed_pos:
            return _with_status(
                claim,
                status="conflicting",
                note=(
                    f"Claimed position ({claimed_pos}) conflicts with "
                    f"retrieved position ({matched_row.get('position')})."
                ),
            )
        claimed_laps = claim.supporting_data.get("number_of_laps")
        if (
            claimed_laps is not None
            and matched_row.get("number_of_laps") is not None
            and int(claimed_laps) != int(matched_row["number_of_laps"])
        ):
            return _with_status(
                claim,
                status="conflicting",
                note=(
                    f"Claimed number_of_laps ({claimed_laps}) conflicts with "
                    f"retrieved laps ({matched_row.get('number_of_laps')})."
                ),
            )
        return _with_status(claim, status="verified")

    return _with_status(
        claim,
        status="unsupported",
        note=f"Unrecognized source endpoint '{endpoint}'.",
    )


def _compute_uncertainty(
    *,
    verified_claims: list[ClaimEvidence],
    unsupported_claims: list[ClaimEvidence],
    missing_data: list[str],
    retrieved: dict[str, Any],
    plan_is_fallback: bool,
) -> tuple[UncertaintyLabel, str]:
    errors = retrieved.get("errors") or []
    mcp_unavailable = bool(retrieved.get("mcp_unavailable"))

    if not verified_claims:
        reason = (
            "No verified evidence claims; external MCP/OpenF1 data was unavailable or incomplete."
            if (mcp_unavailable or errors)
            else "No verified evidence claims could be established from retrieved datasets."
        )
        return "insufficient_evidence", reason

    if mcp_unavailable or len(unsupported_claims) >= len(verified_claims):
        return (
            "low_confidence",
            f"High uncertainty: {len(unsupported_claims)} unsupported/conflicting claim(s) or degraded retrieval.",
        )

    if unsupported_claims or missing_data or errors or plan_is_fallback:
        reasons: list[str] = []
        if unsupported_claims:
            reasons.append(f"{len(unsupported_claims)} unsupported/conflicting claim(s)")
        if missing_data:
            reasons.append(f"missing {', '.join(missing_data)}")
        if errors:
            reasons.append(f"{len(errors)} retrieval error(s)")
        if plan_is_fallback:
            reasons.append("deterministic fallback plan used")
        return "moderate_confidence", "Partial evidence: " + "; ".join(reasons) + "."

    return (
        "high_confidence",
        f"All {len(verified_claims)} claim(s) verified deterministically against retrieved OpenF1 data.",
    )


async def evidence_verifier_node(state: ResearchGraphState) -> dict[str, Any]:
    """Step 5: Deterministically verify analyst claims and request at most 1 targeted pass."""
    cfg = get_settings()
    retrieved = state.get("retrieved_data") or {}
    retrieval_pass = state.get("retrieval_pass", 1)
    max_passes = state.get("max_research_passes") or cfg.max_research_passes
    iteration_count = state.get("iteration_count", 0) + 1
    max_iterations = state.get("max_iterations") or cfg.max_graph_iterations
    plan_dict = state.get("plan") or {}
    plan_is_fallback = bool(plan_dict.get("is_fallback"))

    analyst_keys = (
        "race_research_output",
        "strategy_analysis_output",
        "tyre_analysis_output",
    )
    all_claims: list[ClaimEvidence] = []
    missing_data: list[str] = []

    for key in analyst_keys:
        raw_output = state.get(key)
        if not raw_output:
            continue
        parsed = AnalystOutput.model_validate(raw_output)
        all_claims.extend(parsed.claims)
        missing_data.extend(parsed.data_gaps)

    deduped_missing = list(dict.fromkeys(missing_data))
    verified_claims: list[ClaimEvidence] = []
    unsupported_claims: list[ClaimEvidence] = []

    for claim in all_claims:
        checked = _verify_claim_against_data(claim, retrieved)
        if checked.verification_status == "verified":
            verified_claims.append(checked)
        else:
            unsupported_claims.append(checked)

    # Identify missing datasets that are valid OpenF1 data requirements not yet fetched.
    targeted_requests = [
        req
        for req in deduped_missing
        if req in DATA_TO_MCP_TOOL and req not in retrieved
    ]

    can_do_extra_pass = (
        not bool(retrieved.get("mcp_unavailable"))
        and retrieval_pass < max_passes
        and iteration_count < max_iterations
        and bool(targeted_requests)
    )
    notes: list[str] = []
    if unsupported_claims:
        notes.append(
            f"{len(unsupported_claims)} claim(s) marked unsupported/conflicting against retrieved data."
        )
    if targeted_requests and not can_do_extra_pass:
        notes.append(
            "Maximum research pass limit reached; proceeding to synthesis with documented gaps."
        )

    uncertainty_label, uncertainty_reason = _compute_uncertainty(
        verified_claims=verified_claims,
        unsupported_claims=unsupported_claims,
        missing_data=deduped_missing,
        retrieved=retrieved,
        plan_is_fallback=plan_is_fallback,
    )

    result = VerificationResult(
        verified_claims=verified_claims,
        unsupported_claims=unsupported_claims,
        missing_data=deduped_missing,
        needs_additional_research=can_do_extra_pass,
        targeted_data_requests=targeted_requests if can_do_extra_pass else [],
        uncertainty_label=uncertainty_label,
        uncertainty_reason=uncertainty_reason,
        notes=notes,
    )

    logger.info(
        "Evidence verification completed",
        extra={"path": f"evidence_verifier:{uncertainty_label}"},
    )
    return {
        "verification_result": result.model_dump(mode="json"),
        "targeted_data_requests": result.targeted_data_requests,
        "iteration_count": iteration_count,
        "research_passes": state.get("research_passes", 0)
        + (1 if can_do_extra_pass else 0),
    }


def verification_router(state: ResearchGraphState) -> str:
    """Step 7: Route to one additional retrieval pass when needed, otherwise synthesize."""
    cfg = get_settings()
    verification = state.get("verification_result") or {}
    retrieval_pass = state.get("retrieval_pass", 1)
    max_passes = state.get("max_research_passes") or cfg.max_research_passes
    iteration_count = state.get("iteration_count", 0)
    max_iterations = state.get("max_iterations") or cfg.max_graph_iterations
    if (
        verification.get("needs_additional_research")
        and retrieval_pass < max_passes
        and iteration_count < max_iterations
    ):
        return "retrieve_data"
    return "synthesize_report"
