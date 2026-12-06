"""Deterministic facts-pack builder for the compose_visual_report node."""

import re
from statistics import mean
from typing import Any

from app.core.resilience import sanitize_untrusted_text
from app.graph.visual_schemas import (
    VisualAnswerablePart,
    VisualBestLap,
    VisualDerivedComparisons,
    VisualEvent,
    VisualFactsPack,
    VisualKPIs,
    VisualPitStop,
    VisualResultEntry,
    VisualStint,
    VisualTeamDerived,
)

_PIT_CLAIM_RE = re.compile(
    r"^([A-Z0-9]{2,5})\s*\(([^)]+)\)\s*made a pit stop on Lap\s*(\d+)\s*\(([^)]+)\)",
    re.IGNORECASE,
)
_STINT_CLAIM_RE = re.compile(
    r"^([A-Z0-9]{2,5})\s*\(([^)]+)\)\s*Stint\s*(\d+)\s*on\s*([A-Za-z]+)",
    re.IGNORECASE,
)
_BEST_LAP_LINE_RE = re.compile(
    r"([A-Z0-9]{2,5})\s*\(([^)]+)\)\s*completed\s*(\d+)\s*recorded laps\s*\(best:\s*Lap\s*(\d+)\s*at\s*([\d.]+)s\)",
    re.IGNORECASE,
)
_TYRE_ANALYSIS_LINE_RE = re.compile(
    r"([A-Z0-9]{2,5})\s*\(([^)]+)\)\s*Stint\s*(\d+)\s*\(([A-Za-z]+),\s*Laps\s*(\d+)-(\d+)\):\s*(.+)",
    re.IGNORECASE,
)
_MOMENT_LINE_RE = re.compile(
    r"^(?:Lap\s*(\d+):\s*)?(?:\[([^\]]+)\]\s*)?(.+)$",
    re.IGNORECASE,
)
_SEASON_YEAR_RE = re.compile(r"\b(201[89]|202\d|2030)\b")
MAX_RACING_PIT_DURATION_S = 120.0


def _extract_driver_lookup(
    retrieved_data: dict[str, Any],
    supporting_evidence: list[dict[str, Any]],
) -> dict[int, tuple[str, str]]:
    """Map driver_number -> (driver_code, team)."""
    lookup: dict[int, tuple[str, str]] = {}
    for d in retrieved_data.get("drivers") or []:
        num = d.get("driver_number")
        if num is None:
            continue
        code = (
            sanitize_untrusted_text(d.get("name_acronym"), max_length=12) or f"#{num}"
        )
        team = sanitize_untrusted_text(d.get("team_name"), max_length=48) or "Unknown"
        lookup[int(num)] = (code.upper(), team)

    for ev in supporting_evidence:
        claim = str(ev.get("claim") or "")
        sd = ev.get("supporting_data") or {}
        drv_num = sd.get("driver_number")
        if drv_num is None:
            continue
        m = _PIT_CLAIM_RE.match(claim) or _STINT_CLAIM_RE.match(claim)
        if m and int(drv_num) not in lookup:
            lookup[int(drv_num)] = (m.group(1).upper(), m.group(2).strip())

    return lookup


def _degradation_flag_from_line(
    line_text: str | None, clean_lap_count: int, delta: float | None
) -> str:
    if line_text:
        low = line_text.lower()
        if "consistent with degradation" in low:
            return "possible_degradation"
        if "too few clean laps" in low or "no clean lap" in low:
            return "insufficient_laps"
        if "no clear degradation" in low:
            return "no_clear_signal"

    if clean_lap_count < 4:
        return "insufficient_laps"
    if delta is not None and delta > 0.4:
        return "possible_degradation"
    return "no_clear_signal"


def _clean_race_control_events(
    *,
    retrieved_data: dict[str, Any],
    decisive_moments_raw: list[str],
    race_control_evidence_id: int | None,
) -> list[VisualEvent]:
    """Filter noise from race-control messages and collapse opening-lap chatter."""
    raw_items: list[tuple[int | None, str, str]] = []
    rc_rows = retrieved_data.get("race_control") or []
    if rc_rows:
        for row in rc_rows:
            lap = row.get("lap_number")
            cat = (
                sanitize_untrusted_text(row.get("category") or "Event", max_length=32)
                or "Event"
            )
            msg = sanitize_untrusted_text(row.get("message") or "", max_length=200)
            if msg:
                raw_items.append((int(lap) if lap is not None else None, cat, msg))
    else:
        for line in decisive_moments_raw:
            m = _MOMENT_LINE_RE.match(line.strip())
            if not m:
                continue
            lap = int(m.group(1)) if m.group(1) else None
            cat = (
                sanitize_untrusted_text(m.group(2) or "Event", max_length=32) or "Event"
            )
            msg = sanitize_untrusted_text(m.group(3), max_length=200)
            if msg:
                raw_items.append((lap, cat, msg))

    high_signal_kws = (
        "safety car",
        "virtual safety car",
        "vsc",
        "red flag",
        "penalty",
        "investigation",
        "collision",
        "retired",
        "drive through",
        "stop and go",
        "black and orange",
    )
    sector_noise_kws = (
        "yellow in track sector",
        "double yellow in track sector",
        "clear in track sector",
        "drs enabled",
        "drs disabled",
    )

    kept: list[VisualEvent] = []
    seen: set[tuple[int | None, str]] = set()
    opening_lap_noise_count = 0
    opening_lap_high_signal = False

    for lap, cat, msg in raw_items:
        low = msg.lower()
        if any(noise in low for noise in sector_noise_kws):
            if lap is not None and lap <= 2:
                opening_lap_noise_count += 1
            continue

        is_high_signal = any(kw in low for kw in high_signal_kws)
        if not is_high_signal and (lap is None or lap <= 2):
            opening_lap_noise_count += 1
            continue

        if not is_high_signal and "green light" in low:
            continue

        dedupe_key = (lap, low)
        if dedupe_key in seen:
            continue
        seen.add(dedupe_key)

        if lap is not None and lap <= 2:
            opening_lap_high_signal = True
        kept.append(
            VisualEvent(
                lap=lap,
                category=cat,
                summary=msg,
                evidence_id=race_control_evidence_id,
            )
        )

    if opening_lap_noise_count > 0 and not opening_lap_high_signal:
        kept.insert(
            0,
            VisualEvent(
                lap=1,
                category="TrackStatus",
                summary="Opening-lap incidents and routine Lap 1 track-status clearing",
                evidence_id=race_control_evidence_id,
            ),
        )

    return kept


def _compute_data_quality_flags(
    *,
    pit_stops: list[VisualPitStop],
    stints: list[VisualStint],
    query: str,
    session_season: int | None,
    session_key: int | None,
    limitations: list[str],
    unsupported_count: int,
) -> list[str]:
    flags: list[str] = []

    # 1) Cross-check pit stop laps against stint boundaries per driver
    stints_by_drv: dict[str, list[VisualStint]] = {}
    for s in stints:
        stints_by_drv.setdefault(s.driver_code, []).append(s)
    pits_by_drv: dict[str, list[VisualPitStop]] = {}
    for p in pit_stops:
        pits_by_drv.setdefault(p.driver_code, []).append(p)

    for drv_code, drv_stints in stints_by_drv.items():
        ordered_stints = sorted(drv_stints, key=lambda x: x.stint_no)
        drv_pits = sorted(pits_by_drv.get(drv_code, []), key=lambda x: x.lap)
        if not drv_pits or len(ordered_stints) <= 1:
            continue

        non_final_ends = [s.lap_end for s in ordered_stints[:-1]]
        for idx, pit in enumerate(drv_pits):
            if pit.lap not in non_final_ends:
                ref_stint = (
                    ordered_stints[idx]
                    if idx < len(ordered_stints) - 1
                    else ordered_stints[-2]
                )
                flags.append(
                    f"Pit/stint boundary discrepancy for {drv_code}: pit stop recorded on Lap "
                    f"{pit.lap}, while Stint {ref_stint.stint_no} ends on Lap {ref_stint.lap_end}."
                )

    # 2) Detect season mismatch between question text and retrieved session
    q_years = [int(y) for y in _SEASON_YEAR_RE.findall(query)]
    if session_season is not None and q_years and session_season not in q_years:
        flags.append(
            f"Session/question year mismatch: question mentions {q_years[0]}, whereas "
            f"retrieved session {session_key} is season {session_season}."
        )

    if unsupported_count > 0:
        flags.append(
            f"{unsupported_count} analyst claim(s) could not be verified and were excluded from verified evidence."
        )

    for lim in limitations:
        cleaned = sanitize_untrusted_text(lim, max_length=220)
        if cleaned and cleaned.lower() != "none reported.":
            flags.append(cleaned)

    return list(dict.fromkeys(flags))


def _compute_answerable_parts(
    *,
    query: str,
    pit_stops: list[VisualPitStop],
    stints: list[VisualStint],
    results: list[VisualResultEntry],
    events: list[VisualEvent],
    retrieved_data: dict[str, Any],
) -> list[VisualAnswerablePart]:
    low = query.lower()
    parts: list[VisualAnswerablePart] = []

    if any(w in low for w in ("strateg", "pit", "undercut", "overcut")):
        parts.append(
            VisualAnswerablePart(
                question_part="Pit-stop timing and stint strategy comparison",
                covered=bool(pit_stops or stints),
                reason=(
                    f"Covered by {len(pit_stops)} pit stop record(s) and {len(stints)} stint(s)."
                    if (pit_stops or stints)
                    else "Pit-stop and stint data were unavailable."
                ),
            )
        )

    if any(w in low for w in ("tyre", "tire", "compound", "stint", "degradation")):
        parts.append(
            VisualAnswerablePart(
                question_part="Tyre compound selection and clean-lap pace evolution",
                covered=bool(stints),
                reason=(
                    f"Covered by {len(stints)} stint pace profile(s) (confounded laps excluded)."
                    if stints
                    else "Tyre stint data was unavailable."
                ),
            )
        )

    if any(
        w in low for w in ("moment", "incident", "safety car", "vsc", "flag", "penalty")
    ):
        parts.append(
            VisualAnswerablePart(
                question_part="Race-control incidents and strategic windows",
                covered=bool(events)
                or ("/race_control" in (retrieved_data.get("fetched_endpoints") or [])),
                reason=(
                    f"Covered by {len(events)} cleaned race-control event(s)."
                    if events
                    else "No race-control incidents available."
                ),
            )
        )

    # Outcome / gap / finishing order check: covered when session_results or /session_result claims are present
    if any(
        w in low
        for w in (
            "result",
            "winner",
            "won",
            "win",
            "gap",
            "finish",
            "finished",
            "position",
            "podium",
            "classification",
            "beat",
            "ahead",
            "behind",
            "standings",
        )
    ):
        parts.append(
            VisualAnswerablePart(
                question_part="Final race result, finishing order, and driver gaps",
                covered=bool(results),
                reason=(
                    f"Covered by {len(results)} session classification record(s) from /session_result."
                    if results
                    else (
                        "Retrieved OpenF1 telemetry contains pit stops, stints, lap times, and "
                        "race-control messages, but does not include final race classification "
                        "or finishing gap/interval data."
                    )
                ),
            )
        )

    return parts


def build_facts_pack(
    *,
    query: str,
    final_report: dict[str, Any],
    retrieved_data: dict[str, Any] | None = None,
    season: int | None = None,
    grand_prix: str | None = None,
    verification_result: dict[str, Any] | None = None,
) -> VisualFactsPack:
    """Build a deterministic, token-lean VisualFactsPack from verified evidence and report data."""
    retrieved = retrieved_data or {}
    session = retrieved.get("session") or {}
    supporting_evidence: list[dict[str, Any]] = list(
        final_report.get("supporting_evidence") or []
    )
    verification = verification_result or {}
    unsupported_count = len(verification.get("unsupported_claims") or [])

    driver_lookup = _extract_driver_lookup(retrieved, supporting_evidence)

    # Locate session metadata from session claim if retrieved_data was absent
    session_key = session.get("session_key")
    session_season = session.get("year") or season
    gp_label = (
        sanitize_untrusted_text(
            session.get("location") or session.get("country_name") or grand_prix,
            max_length=80,
        )
        or None
    )
    race_control_ev_id: int | None = None

    for idx, ev in enumerate(supporting_evidence):
        ep = ev.get("source_endpoint")
        sd = ev.get("supporting_data") or {}
        if ep == "/sessions":
            if session_key is None:
                session_key = ev.get("session_key") or sd.get("session_key")
            if session_season is None and sd.get("year") is not None:
                session_season = int(sd["year"])
            if gp_label is None and sd.get("location"):
                gp_label = sanitize_untrusted_text(str(sd["location"]), max_length=80)
        elif ep == "/race_control" and race_control_ev_id is None:
            race_control_ev_id = idx

    # Parse tyre analysis wording lines for deterministic degradation flags
    tyre_lines_by_key: dict[tuple[str, int], str] = {}
    for line in str(final_report.get("tyre_and_stint_analysis") or "").splitlines():
        m = _TYRE_ANALYSIS_LINE_RE.search(line.strip())
        if m:
            tyre_lines_by_key[(m.group(1).upper(), int(m.group(3)))] = line.strip()

    # Build pit stops from supporting_evidence first (guaranteed verified + evidence_id), fallback to retrieved
    pit_stops: list[VisualPitStop] = []
    seen_pits: set[tuple[str, int]] = set()
    for idx, ev in enumerate(supporting_evidence):
        if ev.get("source_endpoint") != "/pit":
            continue
        sd = ev.get("supporting_data") or {}
        ref = ev.get("source_reference") or {}
        drv_num = sd.get("driver_number") or ref.get("driver_number")
        lap = sd.get("lap_number") or ref.get("lap_number")
        dur = sd.get("pit_duration")
        m = _PIT_CLAIM_RE.match(str(ev.get("claim") or ""))
        if drv_num is not None and int(drv_num) in driver_lookup:
            code, team = driver_lookup[int(drv_num)]
        elif m:
            code, team = m.group(1).upper(), m.group(2).strip()
        else:
            code, team = f"#{drv_num}", "Unknown"

        if lap is None:
            continue
        lap_int = int(lap)
        seen_pits.add((code, lap_int))
        pit_stops.append(
            VisualPitStop(
                driver_code=code,
                driver_number=int(drv_num) if drv_num is not None else None,
                team=team,
                lap=lap_int,
                duration_s=round(float(dur), 3) if dur is not None else None,
                evidence_id=idx,
            )
        )

    for raw_pit in retrieved.get("pit_stops") or []:
        drv_num = raw_pit.get("driver_number")
        lap = raw_pit.get("lap_number")
        if drv_num is None or lap is None:
            continue
        if int(drv_num) not in driver_lookup:
            continue
        code, team = driver_lookup[int(drv_num)]
        lap_int = int(lap)
        if (code, lap_int) in seen_pits:
            continue
        seen_pits.add((code, lap_int))
        dur = raw_pit.get("pit_duration")
        pit_stops.append(
            VisualPitStop(
                driver_code=code,
                driver_number=int(drv_num),
                team=team,
                lap=lap_int,
                duration_s=round(float(dur), 3) if dur is not None else None,
                evidence_id=None,
            )
        )
    pit_stops.sort(key=lambda p: (p.lap, p.driver_code))

    # Build stints from /stints claims with lap_start/lap_end + fallback to tyre_and_stint_analysis lines
    stints: list[VisualStint] = []
    seen_stints: set[tuple[str, int]] = set()
    for idx, ev in enumerate(supporting_evidence):
        if ev.get("source_endpoint") != "/stints":
            continue
        sd = ev.get("supporting_data") or {}
        ref = ev.get("source_reference") or {}
        if "lap_start" not in sd or "lap_end" not in sd:
            continue
        drv_num = sd.get("driver_number") or ref.get("driver_number")
        stint_no = ref.get("stint_number")
        m = _STINT_CLAIM_RE.match(str(ev.get("claim") or ""))
        if drv_num is not None and int(drv_num) in driver_lookup:
            code, team = driver_lookup[int(drv_num)]
        elif m:
            code, team = m.group(1).upper(), m.group(2).strip()
        else:
            code, team = f"#{drv_num}", "Unknown"
        if stint_no is None and m:
            stint_no = int(m.group(3))
        if stint_no is None:
            continue
        stint_int = int(stint_no)
        lap_start = int(sd["lap_start"])
        lap_end = int(sd["lap_end"])
        compound = str(sd.get("compound") or (m.group(4) if m else "UNKNOWN")).upper()
        clean_cnt = int(sd.get("clean_lap_count") or 0)
        clean_avg = sd.get("avg_clean_lap_seconds")
        delta = sd.get("late_minus_early_seconds")
        line_text = tyre_lines_by_key.get((code, stint_int))
        deg_flag = _degradation_flag_from_line(
            line_text,
            clean_cnt,
            float(delta) if delta is not None else None,
        )

        seen_stints.add((code, stint_int))
        stints.append(
            VisualStint(
                driver_code=code,
                driver_number=int(drv_num) if drv_num is not None else None,
                team=team,
                stint_no=stint_int,
                compound=compound,
                lap_start=lap_start,
                lap_end=lap_end,
                lap_count=max(1, lap_end - lap_start + 1),
                clean_avg_s=(
                    round(float(clean_avg), 3) if clean_avg is not None else None
                ),
                clean_lap_count=clean_cnt,
                late_minus_early_s=(
                    round(float(delta), 3) if delta is not None else None
                ),
                degradation_flag=deg_flag,  # type: ignore[arg-type]
                evidence_id=idx,
            )
        )

    stints.sort(key=lambda s: (s.team, s.driver_code, s.stint_no))

    # Build best laps from race_context lines first, then retrieved laps
    best_laps: list[VisualBestLap] = []
    seen_best: set[str] = set()
    for line in str(final_report.get("race_context") or "").splitlines():
        m = _BEST_LAP_LINE_RE.search(line.strip())
        if m:
            code = m.group(1).upper()
            seen_best.add(code)
            best_laps.append(
                VisualBestLap(
                    driver=code,
                    team=m.group(2).strip(),
                    laps_completed=int(m.group(3)),
                    lap=int(m.group(4)),
                    time_s=round(float(m.group(5)), 3),
                )
            )

    if not best_laps and retrieved.get("laps"):
        for drv_str, drv_laps in (retrieved.get("laps") or {}).items():
            drv_num = int(drv_str)
            code, team = driver_lookup.get(drv_num, (f"#{drv_num}", "Unknown"))
            if code in seen_best:
                continue
            valid = [l for l in drv_laps if l.get("lap_duration") is not None]
            if valid:
                fastest = min(valid, key=lambda l: float(l["lap_duration"]))
                seen_best.add(code)
                best_laps.append(
                    VisualBestLap(
                        driver=code,
                        team=team,
                        laps_completed=len(drv_laps),
                        lap=(
                            int(fastest["lap_number"])
                            if fastest.get("lap_number") is not None
                            else None
                        ),
                        time_s=round(float(fastest["lap_duration"]), 3),
                    )
                )

    # Build session classification results from /session_result claims and retrieved_data["session_results"]
    results: list[VisualResultEntry] = []
    seen_result_drivers: set[int] = set()
    for idx, ev in enumerate(supporting_evidence):
        if ev.get("source_endpoint") != "/session_result":
            continue
        sd = ev.get("supporting_data") or {}
        ref = ev.get("source_reference") or {}
        drv_num = (
            sd.get("driver_number")
            if sd.get("driver_number") is not None
            else ref.get("driver_number")
        )
        if drv_num is None:
            continue
        drv_int = int(drv_num)
        if drv_int in seen_result_drivers:
            continue
        seen_result_drivers.add(drv_int)
        code, team = driver_lookup.get(drv_int, (f"#{drv_int}", "Unknown"))
        pos = sd.get("position")
        laps_done = sd.get("number_of_laps")
        if sd.get("dsq"):
            status_flag = "DSQ"
        elif sd.get("dns"):
            status_flag = "DNS"
        elif sd.get("dnf"):
            status_flag = "DNF"
        else:
            status_flag = "FINISHED"
        results.append(
            VisualResultEntry(
                position=int(pos) if pos is not None else None,
                driver_code=code,
                driver_number=drv_int,
                team=team,
                duration=sd.get("duration"),
                gap_to_leader=sd.get("gap_to_leader"),
                number_of_laps=int(laps_done) if laps_done is not None else None,
                status_flag=status_flag,
                evidence_id=idx,
            )
        )

    for raw_res in retrieved.get("session_results") or []:
        drv_num = raw_res.get("driver_number")
        if drv_num is None:
            continue
        drv_int = int(drv_num)
        if drv_int in seen_result_drivers:
            continue
        seen_result_drivers.add(drv_int)
        code, team = driver_lookup.get(drv_int, (f"#{drv_int}", "Unknown"))
        pos = raw_res.get("position")
        laps_done = raw_res.get("number_of_laps")
        if raw_res.get("dsq"):
            status_flag = "DSQ"
        elif raw_res.get("dns"):
            status_flag = "DNS"
        elif raw_res.get("dnf"):
            status_flag = "DNF"
        else:
            status_flag = "FINISHED"
        results.append(
            VisualResultEntry(
                position=int(pos) if pos is not None else None,
                driver_code=code,
                driver_number=drv_int,
                team=team,
                duration=raw_res.get("duration"),
                gap_to_leader=raw_res.get("gap_to_leader"),
                number_of_laps=int(laps_done) if laps_done is not None else None,
                status_flag=status_flag,
                evidence_id=None,
            )
        )

    results.sort(
        key=lambda r: (
            r.position is None,
            r.position if r.position is not None else 999,
            r.driver_code,
        )
    )

    events = _clean_race_control_events(
        retrieved_data=retrieved,
        decisive_moments_raw=list(final_report.get("decisive_strategic_moments") or []),
        race_control_evidence_id=race_control_ev_id,
    )
    red_flag_laps = {
        ev.lap
        for ev in events
        if ev.lap is not None
        and ("RED FLAG" in ev.summary.upper() or "RACE SUSPENDED" in ev.summary.upper())
    }

    def _is_racing_pit(stop: VisualPitStop) -> bool:
        if stop.duration_s is not None and stop.duration_s > MAX_RACING_PIT_DURATION_S:
            return False
        if stop.lap in red_flag_laps and (
            stop.duration_s is None or stop.duration_s > 60.0
        ):
            return False
        return True

    excluded_pit_holds = [p for p in pit_stops if not _is_racing_pit(p)]

    # Team-level derived comparisons (exclude red-flag / prolonged holds when computing averages)
    teams_order = list(
        dict.fromkeys([s.team for s in stints] + [p.team for p in pit_stops])
    )
    team_summaries: list[VisualTeamDerived] = []
    fastest_team_pit_avg: dict[str, float] = {}

    for team in teams_order:
        t_stints = [s for s in stints if s.team == team]
        t_pits = [p for p in pit_stops if p.team == team]
        racing_t_pits = [p for p in t_pits if _is_racing_pit(p)]
        effective_pits = racing_t_pits or t_pits
        t_drivers = list(
            dict.fromkeys(
                [s.driver_code for s in t_stints] + [p.driver_code for p in t_pits]
            )
        )
        first_stop = min((p.lap for p in effective_pits), default=None)
        first_stints = [s.lap_count for s in t_stints if s.stint_no == 1]
        mean_first_stint = round(mean(first_stints), 2) if first_stints else None
        pit_durs = [p.duration_s for p in racing_t_pits if p.duration_s is not None]
        mean_pit_dur = round(mean(pit_durs), 3) if pit_durs else None
        if mean_pit_dur is not None:
            fastest_team_pit_avg[team] = mean_pit_dur

        comp_avgs: dict[str, float] = {}
        compounds_seen = list(dict.fromkeys(s.compound for s in t_stints))
        for comp in compounds_seen:
            avgs = [
                s.clean_avg_s
                for s in t_stints
                if s.compound == comp and s.clean_avg_s is not None
            ]
            if avgs:
                comp_avgs[comp] = round(mean(avgs), 3)

        team_summaries.append(
            VisualTeamDerived(
                team=team,
                drivers=t_drivers,
                first_stop_lap=first_stop,
                mean_first_stint_laps=mean_first_stint,
                pit_stop_count=len(racing_t_pits) if racing_t_pits else len(t_pits),
                mean_pit_duration_s=mean_pit_dur,
                compound_clean_avg_s=comp_avgs,
            )
        )

    teams_with_stop = [t for t in team_summaries if t.first_stop_lap is not None]
    first_stop_gap: int | None = None
    first_stop_leader: str | None = None
    if len(teams_with_stop) >= 2:
        sorted_stops = sorted(teams_with_stop, key=lambda t: int(t.first_stop_lap or 0))
        first_lap = int(sorted_stops[0].first_stop_lap or 0)
        last_lap = int(sorted_stops[-1].first_stop_lap or 0)
        first_stop_gap = last_lap - first_lap
        first_stop_leader = "tied" if first_stop_gap == 0 else sorted_stops[0].team

    derived = VisualDerivedComparisons(
        teams=team_summaries,
        first_stop_gap_laps=first_stop_gap,
        first_stop_leader_team=first_stop_leader,
        fastest_team_pit_avg_s=fastest_team_pit_avg,
    )

    total_laps = max(
        [s.lap_end for s in stints]
        + [b.laps_completed for b in best_laps if b.laps_completed is not None]
        + [r.number_of_laps for r in results if r.number_of_laps is not None],
        default=None,
    )
    overall_best = min(best_laps, key=lambda b: b.time_s) if best_laps else None

    kpis = VisualKPIs(
        session_key=int(session_key) if session_key is not None else None,
        season=int(session_season) if session_season is not None else None,
        grand_prix=gp_label,
        total_laps=total_laps,
        total_pit_stops=len(pit_stops),
        verified_claims_count=len(supporting_evidence),
        unsupported_claims_count=unsupported_count,
        confidence_label=str(
            final_report.get("uncertainty_label")
            or verification.get("uncertainty_label")
            or (
                "high_confidence"
                if supporting_evidence and unsupported_count == 0
                else "moderate_confidence"
            )
        ),
        best_lap_driver=overall_best.driver if overall_best else None,
        best_lap_s=overall_best.time_s if overall_best else None,
    )

    data_quality_flags = _compute_data_quality_flags(
        pit_stops=pit_stops,
        stints=stints,
        query=query,
        session_season=kpis.season,
        session_key=kpis.session_key,
        limitations=list(final_report.get("limitations_and_uncertainties") or []),
        unsupported_count=unsupported_count,
    )
    if excluded_pit_holds:
        data_quality_flags.append(
            f"Excluded {len(excluded_pit_holds)} red-flag or prolonged pit-lane hold(s) "
            f"(>{int(MAX_RACING_PIT_DURATION_S)}s) from team average pit durations and first-stop calculations."
        )

    answerable_parts = _compute_answerable_parts(
        query=query,
        pit_stops=pit_stops,
        stints=stints,
        results=results,
        events=events,
        retrieved_data=retrieved,
    )

    return VisualFactsPack(
        kpis=kpis,
        pit_stops=pit_stops,
        stints=stints,
        best_laps=best_laps,
        results=results,
        derived=derived,
        events=events,
        data_quality_flags=data_quality_flags,
        answerable_parts=answerable_parts,
    )
