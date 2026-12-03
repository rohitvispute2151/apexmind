"""Deterministic evidence verifier and bounded verification router."""

from typing import Any

from app.core.logging import get_logger
from app.graph.schemas import AnalystOutput, ClaimEvidence, VerificationResult
from app.graph.state import ResearchGraphState
from app.planning.schemas import DATA_TO_MCP_TOOL

logger = get_logger(__name__)


def _verify_claim_against_data(
    claim: ClaimEvidence,
    retrieved_data: dict[str, Any],
) -> ClaimEvidence:
    """Verify a single ClaimEvidence deterministically against retrieved OpenF1 data."""
    session = retrieved_data.get("session") or {}
    session_key = session.get("session_key")
    fetched_endpoints = set(retrieved_data.get("fetched_endpoints") or [])

    if not claim.supporting_data:
        return claim.model_copy(
            update={
                "verification_status": "unsupported",
                "verification_note": "Claim lacks supporting_data metrics.",
            }
        )

    if session_key is None or claim.session_key != session_key:
        return claim.model_copy(
            update={
                "verification_status": "conflicting",
                "verification_note": (
                    f"Claim session_key ({claim.session_key}) does not match "
                    f"retrieved session ({session_key})."
                ),
            }
        )

    if claim.source_endpoint not in fetched_endpoints:
        return claim.model_copy(
            update={
                "verification_status": "unsupported",
                "verification_note": (
                    f"Source endpoint '{claim.source_endpoint}' was not retrieved."
                ),
            }
        )

    endpoint = claim.source_endpoint
    ref = claim.source_reference

    if endpoint == "/sessions":
        return claim.model_copy(update={"verification_status": "verified"})

    if endpoint == "/pit":
        pits = retrieved_data.get("pit_stops") or []
        drv = ref.get("driver_number")
        lap = ref.get("lap_number")
        matched = any(
            p.get("driver_number") == drv and p.get("lap_number") == lap
            for p in pits
        )
        if not matched:
            return claim.model_copy(
                update={
                    "verification_status": "conflicting",
                    "verification_note": f"No pit stop found for driver {drv} on lap {lap}.",
                }
            )
        return claim.model_copy(update={"verification_status": "verified"})

    if endpoint == "/stints":
        stints_map = retrieved_data.get("stints") or {}
        drv = str(ref.get("driver_number"))
        drv_stints = stints_map.get(drv) or []
        if not drv_stints:
            return claim.model_copy(
                update={
                    "verification_status": "unsupported",
                    "verification_note": f"No stint records retrieved for driver {drv}.",
                }
            )
        compound = claim.supporting_data.get("compound")
        if compound is not None and not any(
            s.get("compound") == compound for s in drv_stints
        ):
            return claim.model_copy(
                update={
                    "verification_status": "conflicting",
                    "verification_note": f"Compound '{compound}' not found in driver {drv} stints.",
                }
            )
        return claim.model_copy(update={"verification_status": "verified"})

    if endpoint == "/laps":
        laps_map = retrieved_data.get("laps") or {}
        drv = str(ref.get("driver_number"))
        if not (laps_map.get(drv) or []):
            return claim.model_copy(
                update={
                    "verification_status": "unsupported",
                    "verification_note": f"No lap records retrieved for driver {drv}.",
                }
            )
        return claim.model_copy(update={"verification_status": "verified"})

    if endpoint == "/race_control":
        if not (retrieved_data.get("race_control") or []):
            return claim.model_copy(
                update={
                    "verification_status": "unsupported",
                    "verification_note": "Race-control dataset is empty.",
                }
            )
        return claim.model_copy(update={"verification_status": "verified"})

    if endpoint == "/weather":
        if not (retrieved_data.get("weather") or []):
            return claim.model_copy(
                update={
                    "verification_status": "unsupported",
                    "verification_note": "Weather dataset is empty.",
                }
            )
        return claim.model_copy(update={"verification_status": "verified"})

    return claim.model_copy(
        update={
            "verification_status": "unsupported",
            "verification_note": f"Unrecognized source endpoint '{endpoint}'.",
        }
    )


async def evidence_verifier_node(state: ResearchGraphState) -> dict[str, Any]:
    """Step 5: Deterministically verify analyst claims and request at most 1 targeted pass."""
    retrieved = state.get("retrieved_data") or {}
    retrieval_pass = state.get("retrieval_pass", 1)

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

    can_do_extra_pass = retrieval_pass < 2 and bool(targeted_requests)
    notes: list[str] = []
    if unsupported_claims:
        notes.append(
            f"{len(unsupported_claims)} claim(s) marked unsupported/conflicting against retrieved data."
        )
    if targeted_requests and not can_do_extra_pass:
        notes.append(
            "Maximum research pass limit reached; proceeding to synthesis with documented gaps."
        )

    result = VerificationResult(
        verified_claims=verified_claims,
        unsupported_claims=unsupported_claims,
        missing_data=deduped_missing,
        needs_additional_research=can_do_extra_pass,
        targeted_data_requests=targeted_requests if can_do_extra_pass else [],
        notes=notes,
    )

    logger.info(
        "Evidence verification completed",
        extra={"path": "evidence_verifier"},
    )
    return {
        "verification_result": result.model_dump(mode="json"),
        "targeted_data_requests": result.targeted_data_requests,
        "research_passes": state.get("research_passes", 0)
        + (1 if can_do_extra_pass else 0),
    }


def verification_router(state: ResearchGraphState) -> str:
    """Step 7: Route to one additional retrieval pass when needed, otherwise synthesize."""
    verification = state.get("verification_result") or {}
    retrieval_pass = state.get("retrieval_pass", 1)
    if verification.get("needs_additional_research") and retrieval_pass < 2:
        return "retrieve_data"
    return "synthesize_report"
