"""Three specialized parallel analyst nodes for race, strategy, and tyre analysis."""

from statistics import mean
from typing import Any

from app.core.resilience import sanitize_untrusted_text
from app.graph.schemas import AnalystOutput, ClaimEvidence
from app.graph.state import ResearchGraphState


def _driver_label_map(drivers: list[dict[str, Any]]) -> dict[int, str]:
    labels: dict[int, str] = {}
    for d in drivers:
        num = d.get("driver_number")
        if num is None:
            continue
        acronym = (
            sanitize_untrusted_text(d.get("name_acronym"), max_length=16) or f"#{num}"
        )
        team = (
            sanitize_untrusted_text(d.get("team_name"), max_length=60) or "Unknown Team"
        )
        labels[int(num)] = f"{acronym} ({team})"
    return labels


async def race_researcher_node(state: ResearchGraphState) -> dict[str, Any]:
    """Analyst 1: Summarizes race events, position/lap milestones, race control, and timeline."""
    data = state.get("retrieved_data") or {}
    session = data.get("session") or {}
    session_key = session.get("session_key")
    drivers = data.get("drivers") or []
    session_results = data.get("session_results")
    race_control = data.get("race_control")
    weather = data.get("weather")
    laps_map = data.get("laps") or {}
    target_drivers = set(data.get("target_driver_numbers") or [])

    labels = _driver_label_map(drivers)
    findings: list[str] = []
    timeline: list[str] = []
    claims: list[ClaimEvidence] = []
    data_gaps: list[str] = []
    caveats: list[str] = []

    if session:
        raw_gp = session.get("location") or session.get("country_name") or "Race"
        gp_label = sanitize_untrusted_text(raw_gp, max_length=80) or "Race"
        sess_name = (
            sanitize_untrusted_text(session.get("session_name"), max_length=40)
            or "Race"
        )
        findings.append(
            f"Session {session_key} resolved for {session.get('year')} {gp_label} ({sess_name})."
        )
        claims.append(
            ClaimEvidence(
                claim=f"Analyzed race session {session_key} ({session.get('year')} {gp_label}).",
                analyst="race_researcher",
                source_endpoint="/sessions",
                session_key=session_key,
                source_reference={"session_key": session_key},
                supporting_data={
                    "session_key": session_key,
                    "year": session.get("year"),
                    "location": gp_label,
                },
                confidence=1.0,
            )
        )
    else:
        data_gaps.append("session")

    query_low = str(state.get("query") or "").lower()
    asks_classification = any(
        kw in query_low
        for kw in (
            "result",
            "winner",
            "won",
            "gap",
            "finish",
            "position",
            "podium",
            "standing",
            "classification",
        )
    )
    if session_results is None:
        if asks_classification:
            data_gaps.append("session_results")
    elif session_results:
        ordered_results = sorted(
            session_results,
            key=lambda r: (r.get("position") is None, r.get("position") or 999),
        )
        emitted_drv: set[int] = set()
        for row in ordered_results:
            drv_num = row.get("driver_number")
            if drv_num is None:
                continue
            drv_int = int(drv_num)
            pos = row.get("position")
            if not ((pos is not None and pos <= 3) or drv_int in target_drivers):
                continue
            if drv_int in emitted_drv:
                continue
            emitted_drv.add(drv_int)
            label = labels.get(drv_int, f"#{drv_int}")
            gap = row.get("gap_to_leader")
            laps_done = row.get("number_of_laps")
            duration = row.get("duration")
            dnf = bool(row.get("dnf"))
            dns = bool(row.get("dns"))
            dsq = bool(row.get("dsq"))
            status_suffix = (
                "DNF" if dnf else "DNS" if dns else "DSQ" if dsq else "Finished"
            )
            if pos is not None:
                gap_str = (
                    "Leader"
                    if gap in (0, 0.0)
                    else f"+{gap}s"
                    if isinstance(gap, (int, float))
                    else str(gap)
                    if gap is not None
                    else "—"
                )
                findings.append(
                    f"P{pos} {label}: {status_suffix}, gap {gap_str}, {laps_done if laps_done is not None else '?'} laps."
                )
                claim_txt = (
                    f"{label} finished P{pos} ({status_suffix}, gap {gap_str}, "
                    f"{laps_done if laps_done is not None else 0} laps)."
                )
            else:
                findings.append(
                    f"{label}: {status_suffix}, {laps_done if laps_done is not None else '?'} laps."
                )
                claim_txt = f"{label} recorded session status {status_suffix}."

            claims.append(
                ClaimEvidence(
                    claim=claim_txt,
                    analyst="race_researcher",
                    source_endpoint="/session_result",
                    session_key=session_key,
                    source_reference={
                        "session_key": session_key,
                        "driver_number": drv_int,
                        "position": pos,
                    },
                    supporting_data={
                        "driver_number": drv_int,
                        "position": pos,
                        "gap_to_leader": gap,
                        "number_of_laps": laps_done,
                        "duration": duration,
                        "dnf": dnf,
                        "dns": dns,
                        "dsq": dsq,
                    },
                    confidence=0.98,
                )
            )

    if race_control is None:
        data_gaps.append("race_control")
        caveats.append(
            "Race-control messages were not retrieved; safety car/VSC windows cannot be verified."
        )
    else:
        high_signal_msgs = [
            msg
            for msg in race_control
            if any(
                kw
                in f"{msg.get('category', '')} {msg.get('flag', '')} {msg.get('message', '')}".lower()
                for kw in ("safety car", "virtual", "vsc", "red", "penalty")
            )
        ]
        routine_signal_msgs = [
            msg
            for msg in race_control
            if msg not in high_signal_msgs
            and any(
                kw
                in f"{msg.get('category', '')} {msg.get('flag', '')} {msg.get('message', '')}".lower()
                for kw in ("yellow", "drs", "green")
            )
        ]
        key_events = high_signal_msgs + routine_signal_msgs
        for msg in key_events[:15]:
            lap = msg.get("lap_number")
            lap_prefix = f"Lap {lap}: " if lap is not None else ""
            cat = (
                sanitize_untrusted_text(msg.get("category") or "Event", max_length=40)
                or "Event"
            )
            safe_msg = sanitize_untrusted_text(msg.get("message") or "", max_length=240)
            entry = f"{lap_prefix}[{cat}] {safe_msg}"
            timeline.append(entry)
            if msg in high_signal_msgs and len(findings) < 12:
                findings.append(entry)

        findings.append(
            f"Extracted {len(key_events)} key race-control events out of {len(race_control)} messages."
        )
        if race_control:
            claims.append(
                ClaimEvidence(
                    claim=f"Observed {len(key_events)} notable race-control events across {len(race_control)} messages.",
                    analyst="race_researcher",
                    source_endpoint="/race_control",
                    session_key=session_key,
                    source_reference={"session_key": session_key},
                    supporting_data={
                        "total_messages": len(race_control),
                        "key_event_count": len(key_events),
                    },
                    confidence=0.95,
                )
            )

    if laps_map:
        for drv_str, drv_laps in laps_map.items():
            drv_num = int(drv_str)
            label = labels.get(drv_num, f"#{drv_num}")
            valid_laps = [
                lap for lap in drv_laps if lap.get("lap_duration") is not None
            ]
            if valid_laps:
                fastest = min(valid_laps, key=lambda l: float(l["lap_duration"]))
                findings.append(
                    f"{label} completed {len(drv_laps)} recorded laps (best: Lap {fastest.get('lap_number')} at {fastest['lap_duration']:.3f}s)."
                )
                timeline.append(
                    f"Lap {fastest.get('lap_number')}: {label} set personal best {fastest['lap_duration']:.3f}s."
                )
    else:
        caveats.append(
            "Driver lap series unavailable; lap-by-lap position and pace milestones are limited."
        )

    if weather:
        air_temps = [
            w["air_temperature"]
            for w in weather
            if w.get("air_temperature") is not None
        ]
        track_temps = [
            w["track_temperature"]
            for w in weather
            if w.get("track_temperature") is not None
        ]
        rain = any((w.get("rainfall") or 0) > 0 for w in weather)
        if air_temps or track_temps:
            findings.append(
                f"Weather across {len(weather)} samples: avg air {mean(air_temps):.1f}C, avg track {mean(track_temps):.1f}C, rain={rain}."
                if air_temps and track_temps
                else f"Weather samples recorded ({len(weather)}); rain={rain}."
            )

    summary = findings[0] if findings else "No race context available."
    output = AnalystOutput(
        analyst="race_researcher",
        summary=summary,
        findings=findings,
        timeline=timeline,
        claims=claims,
        data_gaps=list(dict.fromkeys(data_gaps)),
        caveats=caveats,
    )
    return {"race_research_output": output.model_dump(mode="json")}


async def strategy_analyst_node(state: ResearchGraphState) -> dict[str, Any]:
    """Analyst 2: Compares pit-stop timing, stint lengths, and data-backed undercut/overcut opportunities."""
    data = state.get("retrieved_data") or {}
    session = data.get("session") or {}
    session_key = session.get("session_key")
    drivers = data.get("drivers") or []
    pit_stops = data.get("pit_stops")
    stints_map = data.get("stints") or {}
    laps_map = data.get("laps") or {}
    race_control = data.get("race_control") or []

    labels = _driver_label_map(drivers)
    target_drivers = set(data.get("target_driver_numbers") or [])

    findings: list[str] = []
    claims: list[ClaimEvidence] = []
    data_gaps: list[str] = []
    caveats: list[str] = []

    if pit_stops is None:
        data_gaps.append("pit_stops")
    if not stints_map:
        data_gaps.append("stints")

    sc_laps = {
        int(m["lap_number"])
        for m in race_control
        if m.get("lap_number") is not None
        and any(
            kw in str(m.get("message", "")).lower()
            for kw in ("safety car", "vsc", "virtual")
        )
    }

    relevant_pits = [
        p
        for p in (pit_stops or [])
        if not target_drivers or int(p.get("driver_number", -1)) in target_drivers
    ]

    driver_pit_laps: dict[int, list[int]] = {}
    for pit in relevant_pits:
        drv = int(pit["driver_number"])
        lap_num = int(pit.get("lap_number") or 0)
        driver_pit_laps.setdefault(drv, []).append(lap_num)
        dur = pit.get("pit_duration")
        dur_str = f"{dur:.2f}s" if dur is not None else "unknown duration"
        label = labels.get(drv, f"#{drv}")
        findings.append(f"{label} pitted on Lap {lap_num} ({dur_str}).")
        claims.append(
            ClaimEvidence(
                claim=f"{label} made a pit stop on Lap {lap_num} ({dur_str}).",
                analyst="strategy_analyst",
                source_endpoint="/pit",
                session_key=session_key,
                source_reference={
                    "session_key": session_key,
                    "driver_number": drv,
                    "lap_number": lap_num,
                },
                supporting_data={
                    "driver_number": drv,
                    "lap_number": lap_num,
                    "pit_duration": dur,
                },
                confidence=0.95,
            )
        )

    for drv_str, stints in stints_map.items():
        drv = int(drv_str)
        label = labels.get(drv, f"#{drv}")
        lengths = [
            max(0, int(s.get("lap_end", 1)) - int(s.get("lap_start", 1)) + 1)
            for s in stints
        ]
        findings.append(f"{label} ran {len(stints)} stint(s) with lengths {lengths}.")
        claims.append(
            ClaimEvidence(
                claim=f"{label} completed {len(stints)} stint(s) of lengths {lengths}.",
                analyst="strategy_analyst",
                source_endpoint="/stints",
                session_key=session_key,
                source_reference={"session_key": session_key, "driver_number": drv},
                supporting_data={"driver_number": drv, "stint_lengths": lengths},
                confidence=0.95,
            )
        )

    # Evaluate undercut/overcut ONLY when pit laps + lap times exist to check clean delta.
    if len(driver_pit_laps) >= 2 and laps_map:
        drv_items = sorted(driver_pit_laps.items())
        d1, laps1 = drv_items[0]
        d2, laps2 = drv_items[1]
        if laps1 and laps2:
            p1, p2 = laps1[0], laps2[0]
            if 0 < abs(p1 - p2) <= 3:
                earlier_drv, later_drv = (d1, d2) if p1 < p2 else (d2, d1)
                earlier_lap, later_lap = min(p1, p2), max(p1, p2)
                overlap_sc = any(earlier_lap <= l <= later_lap for l in sc_laps)
                if overlap_sc:
                    caveats.append(
                        f"Pit window between {labels.get(earlier_drv, earlier_drv)} (Lap {earlier_lap}) and "
                        f"{labels.get(later_drv, later_drv)} (Lap {later_lap}) overlapped Safety Car/VSC; "
                        "cannot isolate pure undercut effect."
                    )
                else:
                    findings.append(
                        f"Potential undercut window observed: {labels.get(earlier_drv, earlier_drv)} pitted on Lap {earlier_lap} "
                        f"before {labels.get(later_drv, later_drv)} on Lap {later_lap} (requires track-position/gap confirmation)."
                    )
    else:
        caveats.append(
            "Insufficient pit-stop and lap-timing pairs to confirm whether an undercut or overcut determined track position."
        )

    summary = (
        f"Analyzed {len(relevant_pits)} pit stops across {len(stints_map)} driver stint profiles."
        if relevant_pits or stints_map
        else "Limited strategy data retrieved."
    )
    output = AnalystOutput(
        analyst="strategy_analyst",
        summary=summary,
        findings=findings,
        claims=claims,
        data_gaps=list(dict.fromkeys(data_gaps)),
        caveats=caveats,
    )
    return {"strategy_analysis_output": output.model_dump(mode="json")}


async def tyre_analyst_node(state: ResearchGraphState) -> dict[str, Any]:
    """Analyst 3: Compares compounds, stint averages, lap-time evolution, and confounders."""
    data = state.get("retrieved_data") or {}
    session = data.get("session") or {}
    session_key = session.get("session_key")
    drivers = data.get("drivers") or []
    stints_map = data.get("stints") or {}
    laps_map = data.get("laps") or {}
    race_control = data.get("race_control") or []
    weather = data.get("weather") or []

    labels = _driver_label_map(drivers)
    findings: list[str] = []
    claims: list[ClaimEvidence] = []
    data_gaps: list[str] = []
    caveats: list[str] = []

    if not stints_map:
        data_gaps.append("stints")
    if not laps_map:
        data_gaps.append("laps")

    sc_laps = {
        int(m["lap_number"])
        for m in race_control
        if m.get("lap_number") is not None
        and any(
            kw in str(m.get("message", "")).lower()
            for kw in ("safety car", "vsc", "virtual", "yellow")
        )
    }
    rain_present = any((w.get("rainfall") or 0) > 0 for w in weather)

    for drv_str, stints in stints_map.items():
        drv = int(drv_str)
        label = labels.get(drv, f"#{drv}")
        drv_laps = {
            int(l["lap_number"]): l
            for l in (laps_map.get(drv_str) or [])
            if l.get("lap_number") is not None
        }

        for stint in stints:
            stint_num = int(stint.get("stint_number") or 1)
            compound = (
                sanitize_untrusted_text(
                    stint.get("compound") or "UNKNOWN", max_length=24
                )
                or "UNKNOWN"
            )
            lap_start = int(stint.get("lap_start") or 1)
            lap_end = int(stint.get("lap_end") or lap_start)

            clean_times: list[float] = []
            confounded_laps: list[int] = []
            for lap_no in range(lap_start, lap_end + 1):
                lap = drv_laps.get(lap_no)
                if not lap or lap.get("lap_duration") is None:
                    continue
                if lap.get("is_pit_out_lap") or lap_no in sc_laps:
                    confounded_laps.append(lap_no)
                    continue
                clean_times.append(float(lap["lap_duration"]))

            if clean_times:
                avg_time = mean(clean_times)
                if len(clean_times) >= 2:
                    mid = len(clean_times) // 2
                    first_half = mean(clean_times[:mid])
                    second_half = mean(clean_times[mid:])
                    delta = round(second_half - first_half, 3)
                else:
                    delta = 0.0

                # Never claim tyre degradation caused a slowdown without noting confounders!
                if len(clean_times) >= 4 and delta > 0.4 and not rain_present:
                    deg_note = (
                        f"pace slowed by +{delta:.3f}s from early to late clean stint laps "
                        "(consistent with degradation, though traffic/driver pace may contribute)"
                    )
                elif len(clean_times) < 4:
                    deg_note = "too few clean laps to infer degradation"
                else:
                    deg_note = f"late-vs-early clean pace delta was {delta:+.3f}s (no clear degradation signal)"

                findings.append(
                    f"{label} Stint {stint_num} ({compound}, Laps {lap_start}-{lap_end}): "
                    f"clean avg {avg_time:.3f}s over {len(clean_times)} laps; {deg_note}."
                )
                claims.append(
                    ClaimEvidence(
                        claim=(
                            f"{label} Stint {stint_num} on {compound} (Laps {lap_start}-{lap_end}) "
                            f"averaged {avg_time:.3f}s over {len(clean_times)} clean laps (delta {delta:+.3f}s)."
                        ),
                        analyst="tyre_analyst",
                        source_endpoint="/stints",
                        session_key=session_key,
                        source_reference={
                            "session_key": session_key,
                            "driver_number": drv,
                            "stint_number": stint_num,
                        },
                        supporting_data={
                            "driver_number": drv,
                            "compound": compound,
                            "lap_start": lap_start,
                            "lap_end": lap_end,
                            "clean_lap_count": len(clean_times),
                            "avg_clean_lap_seconds": round(avg_time, 3),
                            "late_minus_early_seconds": delta,
                            "excluded_confounded_laps": confounded_laps,
                        },
                        confidence=0.9 if len(clean_times) >= 4 else 0.7,
                    )
                )
            else:
                findings.append(
                    f"{label} Stint {stint_num} ({compound}, Laps {lap_start}-{lap_end}): no clean lap times available."
                )
                caveats.append(
                    f"{label} Stint {stint_num} had no clean non-SC/non-outlap laps to evaluate tyre pace."
                )

    if rain_present:
        caveats.append(
            "Rainfall was recorded during the session; wet-track evolution confounds dry degradation signals."
        )
    if not race_control:
        caveats.append(
            "Race-control data absent; safety-car/yellow-flag laps could not be filtered from stint pace."
        )

    summary = (
        f"Evaluated tyre stints across {len(stints_map)} driver(s) with confounder filtering."
        if stints_map
        else "No tyre stint data available."
    )
    output = AnalystOutput(
        analyst="tyre_analyst",
        summary=summary,
        findings=findings,
        claims=claims,
        data_gaps=list(dict.fromkeys(data_gaps)),
        caveats=caveats,
    )
    return {"tyre_analysis_output": output.model_dump(mode="json")}
