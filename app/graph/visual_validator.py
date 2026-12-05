"""Deterministic grounding validator for LLM-generated VisualNarrative outputs."""

import json
import re
from typing import Any

from app.graph.visual_schemas import VisualFactsPack, VisualNarrative

_NUMBER_RE = re.compile(r"(?<![A-Za-z0-9_])(\d+(?:\.\d+)?)")
_HTML_TAG_RE = re.compile(r"<\s*/?\s*[a-zA-Z][^>]*>")
_URL_RE = re.compile(r"https?://\S+", re.IGNORECASE)
_MD_LINK_RE = re.compile(r"\[[^\]]+\]\([^)]+\)")
_DRIVER_CODE_RE = re.compile(r"\b([A-Z]{3})\b")

# Common 3-letter uppercase F1 / English words that are NOT driver acronyms.
_NON_DRIVER_THREE_LETTER = frozenset(
    {
        "THE",
        "AND",
        "FOR",
        "NOT",
        "ARE",
        "WAS",
        "HAS",
        "HAD",
        "CAN",
        "BUT",
        "ALL",
        "ONE",
        "TWO",
        "SIX",
        "TEN",
        "LAP",
        "PIT",
        "DRS",
        "VSC",
        "FIA",
        "AVG",
        "GAP",
        "MAX",
        "MIN",
        "LOW",
        "TOP",
        "END",
        "RUN",
        "SET",
        "OUT",
        "OFF",
        "NEW",
        "OLD",
        "KEY",
        "MAY",
        "USE",
        "VIA",
        "PER",
        "CAR",
    }
)

_KNOWN_TEAM_NAMES = (
    "McLaren",
    "Ferrari",
    "Red Bull",
    "Red Bull Racing",
    "Mercedes",
    "Aston Martin",
    "Alpine",
    "Williams",
    "Racing Bulls",
    "RB",
    "Haas",
    "Kick Sauber",
    "Sauber",
    "Audi",
    "Cadillac",
)

_TEAM_ALIASES: dict[str, tuple[str, ...]] = {
    "red bull": ("red bull", "red bull racing", "oracle red bull"),
    "rb": ("rb", "racing bulls", "visa cash app rb"),
    "racing bulls": ("racing bulls", "rb", "visa cash app rb"),
    "sauber": ("sauber", "kick sauber", "stake f1 team kick sauber"),
    "kick sauber": ("kick sauber", "sauber", "stake f1 team kick sauber"),
    "haas": ("haas", "haas f1 team", "moneygram haas"),
}


def _team_in_allowed(team_name: str, allowed_teams: set[str]) -> bool:
    """Match a team mention against OpenF1 constructor names (exact or known short alias)."""
    low = team_name.strip().lower()
    if not low:
        return False
    aliases = _TEAM_ALIASES.get(low, (low,))
    for candidate in allowed_teams:
        c_low = candidate.strip().lower()
        if c_low == low or c_low in aliases:
            return True
        if any(re.search(rf"\b{re.escape(alias)}\b", c_low) for alias in aliases):
            return True
    return False

_KNOWN_COMPOUNDS = ("SOFT", "MEDIUM", "HARD", "INTERMEDIATE", "WET")

_KNOWN_DRIVER_SURNAMES: dict[str, str] = {
    "VERSTAPPEN": "VER",
    "PEREZ": "PER",
    "LECLERC": "LEC",
    "SAINZ": "SAI",
    "HAMILTON": "HAM",
    "RUSSELL": "RUS",
    "NORRIS": "NOR",
    "PIASTRI": "PIA",
    "ALONSO": "ALO",
    "STROLL": "STR",
    "GASLY": "GAS",
    "OCON": "OCO",
    "ALBON": "ALB",
    "TSUNODA": "TSU",
    "LAWSON": "LAW",
    "RICCIARDO": "RIC",
    "BOTTAS": "BOT",
    "ZHOU": "ZHO",
    "HULKENBERG": "HUL",
    "MAGNUSSEN": "MAG",
    "ANTONELLI": "ANT",
    "BEARMAN": "BEA",
    "COLAPINTO": "COL",
    "HADJAR": "HAD",
    "DOOHAN": "DOO",
    "BORTOLETO": "BOR",
}


class VisualGroundingError(Exception):
    """Raised when an LLM VisualNarrative fails deterministic grounding validation."""

    def __init__(self, issues: list[str]) -> None:
        self.issues = issues
        super().__init__("; ".join(issues))


def _collect_allowed_numbers(
    *,
    facts: VisualFactsPack,
    query: str,
    supporting_evidence: list[dict[str, Any]],
) -> set[str]:
    """Collect exact and rounded numeric tokens present in facts, evidence, and question."""
    allowed: set[str] = set()
    sources = [
        json.dumps(facts.model_dump(mode="json"), ensure_ascii=True),
        query,
        json.dumps(supporting_evidence, ensure_ascii=True),
    ]
    for src in sources:
        for match in _NUMBER_RE.findall(src):
            allowed.add(match)
            try:
                val = float(match)
            except ValueError:
                continue
            # Allow clean rounding representations (0, 1, 2, 3 decimals) & stripped trailing zeros
            for decimals in (0, 1, 2, 3):
                rounded = f"{val:.{decimals}f}"
                allowed.add(rounded)
                if "." in rounded:
                    allowed.add(rounded.rstrip("0").rstrip("."))
    # Always allow small ordinal counts 1..5 used for narrative structure (e.g. "Stint 1", "2 stops")
    for small in ("1", "2", "3", "4", "5"):
        allowed.add(small)
    return allowed


def _collect_all_narrative_strings(narrative: VisualNarrative) -> list[tuple[str, str]]:
    items: list[tuple[str, str]] = [
        ("verdict_headline", narrative.verdict_headline),
        ("verdict_summary", narrative.verdict_summary),
        ("team_comparison", narrative.team_comparison.text),
    ]
    for i, t in enumerate(narrative.takeaways):
        items.append((f"takeaways[{i}].title", t.title))
        items.append((f"takeaways[{i}].text", t.text))
    for i, ti in enumerate(narrative.tyre_insights):
        items.append((f"tyre_insights[{i}].text", ti.text))
    for i, m in enumerate(narrative.decisive_moments):
        items.append((f"decisive_moments[{i}].title", m.title))
        items.append((f"decisive_moments[{i}].text", m.text))
    for i, u in enumerate(narrative.unanswered):
        items.append((f"unanswered[{i}]", u))
    for i, dq in enumerate(narrative.data_quality_notes):
        items.append((f"data_quality_notes[{i}]", dq))
    for i, fq in enumerate(narrative.follow_up_questions):
        items.append((f"follow_up_questions[{i}]", fq))
    return items


def validate_visual_narrative(
    narrative: VisualNarrative,
    *,
    facts: VisualFactsPack,
    query: str,
    supporting_evidence: list[dict[str, Any]],
) -> list[str]:
    """Validate grounding, entity/evidence consistency, formatting safety, and hedging.

    Returns a list of issue strings (empty list means grounding passed).
    """
    issues: list[str] = []
    ev_count = len(supporting_evidence)

    # 1. Check evidence_ids bounds
    def _check_ev_ids(label: str, ids: list[int]) -> None:
        if not ids:
            issues.append(f"{label} must cite at least one evidence_id")
            return
        bad = [eid for eid in ids if eid < 0 or eid >= ev_count]
        if bad:
            issues.append(
                f"{label} cites out-of-range evidence_id(s): {bad} (valid 0..{ev_count - 1})"
            )

    _check_ev_ids("team_comparison", narrative.team_comparison.evidence_ids)
    for i, t in enumerate(narrative.takeaways):
        _check_ev_ids(f"takeaways[{i}]", t.evidence_ids)
    for i, ti in enumerate(narrative.tyre_insights):
        _check_ev_ids(f"tyre_insights[{i}]", ti.evidence_ids)
    for i, m in enumerate(narrative.decisive_moments):
        _check_ev_ids(f"decisive_moments[{i}]", m.evidence_ids)

    # 2. Allowed entities (drivers, teams, compounds)
    allowed_drivers = (
        {p.driver_code.upper() for p in facts.pit_stops}
        | {s.driver_code.upper() for s in facts.stints}
        | {b.driver.upper() for b in facts.best_laps}
        | {r.driver_code.upper() for r in facts.results}
    )
    if facts.kpis.best_lap_driver:
        allowed_drivers.add(facts.kpis.best_lap_driver.upper())
    allowed_teams = {t.team for t in facts.derived.teams} | {
        r.team for r in facts.results if r.team and r.team != "Unknown"
    }
    allowed_compounds = {s.compound.upper() for s in facts.stints}

    for i, t in enumerate(narrative.takeaways):
        if t.favours is not None and not _team_in_allowed(t.favours, allowed_teams):
            issues.append(
                f"takeaways[{i}].favours '{t.favours}' is not in input teams {sorted(allowed_teams)}"
            )

    for i, ti in enumerate(narrative.tyre_insights):
        if ti.driver_code.upper() not in allowed_drivers:
            issues.append(
                f"tyre_insights[{i}].driver_code '{ti.driver_code}' not in retrieved drivers {sorted(allowed_drivers)}"
            )
        matching_stint = any(
            s.driver_code.upper() == ti.driver_code.upper()
            and s.stint_no == ti.stint_no
            for s in facts.stints
        )
        if facts.stints and not matching_stint:
            issues.append(
                f"tyre_insights[{i}] references non-existent {ti.driver_code} Stint {ti.stint_no}"
            )

    # 3. Numeric grounding, HTML/URL/link ban, and entity hallucination check on text fields
    allowed_numbers = _collect_allowed_numbers(
        facts=facts, query=query, supporting_evidence=supporting_evidence
    )
    query_upper = query.upper()
    facts_upper_words = set(
        _DRIVER_CODE_RE.findall(
            json.dumps(facts.model_dump(mode="json"), ensure_ascii=True)
        )
    )
    query_upper_words = set(_DRIVER_CODE_RE.findall(query_upper))

    for field_name, text in _collect_all_narrative_strings(narrative):
        if _HTML_TAG_RE.search(text):
            issues.append(f"{field_name} contains disallowed HTML markup")
        if _URL_RE.search(text):
            issues.append(f"{field_name} contains disallowed URL")
        if _MD_LINK_RE.search(text):
            issues.append(f"{field_name} contains disallowed markdown link")

        for num in _NUMBER_RE.findall(text):
            if num not in allowed_numbers:
                issues.append(
                    f"{field_name} introduces ungrounded number '{num}' not present in facts pack"
                )

        # Reject driver acronyms / team names / compounds not present in input facts (allow question mentions in unanswered)
        is_unanswered_or_followup = field_name.startswith(
            ("unanswered[", "follow_up_questions[")
        )
        for code in _DRIVER_CODE_RE.findall(text):
            if code in _NON_DRIVER_THREE_LETTER:
                continue
            if code in allowed_drivers or code in facts_upper_words:
                continue
            if is_unanswered_or_followup and code in query_upper_words:
                continue
            issues.append(
                f"{field_name} mentions unknown driver code '{code}' not in facts pack"
            )

        for team_name in _KNOWN_TEAM_NAMES:
            if re.search(rf"\b{re.escape(team_name)}\b", text, re.IGNORECASE):
                in_facts = _team_in_allowed(team_name, allowed_teams)
                if not in_facts and not (
                    is_unanswered_or_followup
                    and re.search(rf"\b{re.escape(team_name)}\b", query, re.IGNORECASE)
                ):
                    issues.append(
                        f"{field_name} mentions team '{team_name}' not present in retrieved facts"
                    )

        for comp in _KNOWN_COMPOUNDS:
            if re.search(rf"\b{comp}\b", text, re.IGNORECASE):
                if allowed_compounds and comp not in allowed_compounds:
                    issues.append(
                        f"{field_name} mentions compound '{comp}' not present in retrieved stints"
                    )

        for surname, code in _KNOWN_DRIVER_SURNAMES.items():
            if re.search(rf"\b{surname}\b", text, re.IGNORECASE):
                if code not in allowed_drivers and code not in facts_upper_words:
                    if is_unanswered_or_followup and re.search(
                        rf"\b{surname}\b", query, re.IGNORECASE
                    ):
                        continue
                    issues.append(
                        f"{field_name} mentions unknown driver '{surname.title()}' not present in facts pack"
                    )

    # 4. Hedging & causation heuristic:
    #    - Never claim a race winner / result victory when final classification is uncovered.
    #    - Never claim unqualified degradation causation when citing a possible_degradation stint.
    uncovered_result = any(not part.covered for part in facts.answerable_parts)
    stints_by_ev = {s.evidence_id: s for s in facts.stints if s.evidence_id is not None}

    if uncovered_result:
        if not narrative.unanswered:
            issues.append(
                "unanswered must explicitly note uncovered parts of the question"
            )
        outcome_claim_re = re.compile(
            r"\b(won the race|race winner|finished ahead|beat\s+[A-Z]{2,}|\bdecided the race\b)",
            re.IGNORECASE,
        )
        for idx, t in enumerate(narrative.takeaways):
            if outcome_claim_re.search(t.text):
                issues.append(
                    f"takeaways[{idx}] asserts race outcome/winner despite missing classification data"
                )

    unqualified_deg_re = re.compile(
        r"\b(caused degradation|proved degradation|purely due to degradation)\b",
        re.IGNORECASE,
    )
    hedge_words_re = re.compile(
        r"\b(possible|consistent with|may|might|could|traffic)\b",
        re.IGNORECASE,
    )
    for idx, t in enumerate(narrative.takeaways):
        cites_hedged_stint = any(
            (
                eid in stints_by_ev
                and stints_by_ev[eid].degradation_flag == "possible_degradation"
            )
            for eid in t.evidence_ids
        )
        if (
            cites_hedged_stint
            and unqualified_deg_re.search(t.text)
            and not hedge_words_re.search(t.text)
        ):
            issues.append(
                f"takeaways[{idx}] drops source hedging on possible tyre degradation"
            )

    return issues
