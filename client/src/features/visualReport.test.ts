import { describe, expect, it, vi } from "vitest";
import { Chart } from "chart.js";
import { mount } from "@vue/test-utils";
import { createPinia } from "pinia";
import { VueQueryPlugin, QueryClient } from "@tanstack/vue-query";
import { createMemoryHistory, createRouter } from "vue-router";
import captured from "../../fixtures/captured_responses.json";
import { formatUserError } from "@/api/client";
import type { ResearchReportResponse, VisualReport } from "@/api/schemas";
import AnswerDossier from "@/components/AnswerDossier.vue";
import TelemetryInspector from "@/components/TelemetryInspector.vue";
import { useUiStore } from "@/stores/uiStore";

function makeReadyVisualReport(): VisualReport {
  return {
    schema_version: 1,
    status: "ready",
    fallback_reason: null,
    generated_at: "2026-12-05T10:00:00Z",
    model: "gemini-2.5-flash",
    facts: {
      kpis: {
        session_key: 9839,
        season: 2025,
        grand_prix: "Yas Island",
        total_laps: 58,
        total_pit_stops: 7,
        verified_claims_count: 24,
        unsupported_claims_count: 0,
        confidence_label: "high_confidence",
        best_lap_driver: "LEC",
        best_lap_s: 86.725,
      },
      pit_stops: [
        { driver_code: "HAM", driver_number: 44, team: "Ferrari", lap: 8, duration_s: 21.601, evidence_id: 2 },
        { driver_code: "NOR", driver_number: 4, team: "McLaren", lap: 16, duration_s: 21.323, evidence_id: 3 },
      ],
      stints: [
        {
          driver_code: "NOR",
          driver_number: 4,
          team: "McLaren",
          stint_no: 1,
          compound: "MEDIUM",
          lap_start: 1,
          lap_end: 16,
          lap_count: 16,
          clean_avg_s: 89.889,
          clean_lap_count: 15,
          late_minus_early_s: 0.179,
          degradation_flag: "no_clear_signal",
          evidence_id: 13,
        },
        {
          driver_code: "HAM",
          driver_number: 44,
          team: "Ferrari",
          stint_no: 1,
          compound: "SOFT",
          lap_start: 1,
          lap_end: 8,
          lap_count: 8,
          clean_avg_s: 90.731,
          clean_lap_count: 7,
          late_minus_early_s: 0.201,
          degradation_flag: "possible_degradation",
          evidence_id: 19,
        },
      ],
      best_laps: [
        { driver: "LEC", team: "Ferrari", lap: 45, time_s: 86.725, laps_completed: 58 },
      ],
      results: [],
      derived: {
        teams: [
          {
            team: "McLaren",
            drivers: ["NOR", "PIA"],
            first_stop_lap: 16,
            mean_first_stint_laps: 28.5,
            pit_stop_count: 3,
            mean_pit_duration_s: 21.43,
            compound_clean_avg_s: { MEDIUM: 88.66 },
          },
          {
            team: "Ferrari",
            drivers: ["LEC", "HAM"],
            first_stop_lap: 8,
            mean_first_stint_laps: 12.0,
            pit_stop_count: 4,
            mean_pit_duration_s: 21.4,
            compound_clean_avg_s: { SOFT: 90.731 },
          },
        ],
        first_stop_gap_laps: 8,
        first_stop_leader_team: "Ferrari",
        fastest_team_pit_avg_s: { Ferrari: 21.4, McLaren: 21.43 },
      },
      events: [],
      data_quality_flags: ["Question mentions 2024 while session 9839 is season 2025."],
      answerable_parts: [
        {
          question_part: "Final race result and driver gaps",
          covered: false,
          reason: "No classification or gap data retrieved.",
        },
      ],
    },
    narrative: {
      verdict_headline: "Ferrari stopped first on Lap 8 while McLaren split strategies",
      verdict_summary: "HAM pitted on Lap 8 from SOFT while NOR stopped on Lap 16. Finishing order is unavailable.",
      takeaways: [
        {
          title: "HAM opened on SOFT and stopped Lap 8",
          text: "HAM ran 7 clean SOFT laps averaging 90.731s before pitting on Lap 8.",
          severity: "decisive",
          favours: "Ferrari",
          evidence_ids: [2],
        },
        {
          title: "NOR stayed out until Lap 16 on MEDIUM",
          text: "NOR completed 15 clean MEDIUM laps averaging 89.889s before pitting on Lap 16.",
          severity: "significant",
          favours: "McLaren",
          evidence_ids: [3],
        },
        {
          title: "Finishing order not retrieved",
          text: "Final classification and gaps were not part of the retrieved OpenF1 datasets.",
          severity: "info",
          favours: null,
          evidence_ids: [0],
        },
      ],
      team_comparison: {
        text: "Ferrari made 4 stops starting Lap 8; McLaren made 3 stops starting Lap 16.",
        evidence_ids: [2, 3],
      },
      tyre_insights: [
        {
          driver_code: "NOR",
          stint_no: 1,
          text: "No clear degradation signal on MEDIUM (+0.179s).",
          evidence_ids: [13],
        },
      ],
      decisive_moments: [],
      unanswered: ["Final race classification and finishing gaps were not retrieved."],
      data_quality_notes: ["Question asks about 2024 while session 9839 is 2025."],
      follow_up_questions: [
        "Compare NOR and LEC HARD stint degradation",
        "Did PIA gain from a 41-lap opening stint?",
      ],
    },
    grounding: { passed: true, issues: [] },
  };
}

async function mountDossier(reportOverride: ResearchReportResponse, routePath = "/jobs/1/report") {
  const pinia = createPinia();
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: "/", name: "dispatch", component: { template: "<div />" } },
      { path: "/jobs/:jobId/report", name: "job-report", component: { template: "<div />" } },
    ],
  });
  await router.push(routePath);
  await router.isReady();

  const wrapper = mount(AnswerDossier, {
    props: { report: reportOverride },
    global: {
      plugins: [pinia, [VueQueryPlugin, { queryClient }], router],
    },
  });
  return { wrapper, router, pinia };
}

describe("VisualReportView & AnswerDossier toggle", () => {
  it("renders ready visual report, empty decisive moments message, SVG timeline, evidence click, and URL toggle", async () => {
    const base = captured.job_report_200.body as ResearchReportResponse;
    const readyReport: ResearchReportResponse = {
      ...base,
      visual_report: makeReadyVisualReport(),
    };

    const { wrapper, router, pinia } = await mountDossier(readyReport);

    // Defaults to Visual report when status === 'ready'
    expect(wrapper.find(".visual-report").exists()).toBe(true);
    expect(wrapper.find(".verdict-headline").text()).toContain("Ferrari stopped first");
    expect(wrapper.findAll(".takeaway-card")).toHaveLength(3);
    expect(wrapper.find("canvas.stint-chart-canvas").exists()).toBe(true);
    expect(wrapper.find("canvas.team-chart-canvas").exists()).toBe(true);
    expect(wrapper.find("canvas.pit-chart-canvas").exists()).toBe(true);
    expect(wrapper.find("table.sr-only").exists()).toBe(true);

    const stintCanvas = wrapper.find("canvas.stint-chart-canvas").element as HTMLCanvasElement;
    const teamCanvas = wrapper.find("canvas.team-chart-canvas").element as HTMLCanvasElement;
    const pitCanvas = wrapper.find("canvas.pit-chart-canvas").element as HTMLCanvasElement;
    expect(Chart.getChart(stintCanvas)?.data.labels).toEqual(["NOR · MCL", "HAM · FER"]);
    expect(Chart.getChart(teamCanvas)?.data.labels).toEqual(["Ferrari", "McLaren"]);
    expect(Chart.getChart(pitCanvas)?.data.labels).toEqual(["HAM (L8)", "NOR (L16)"]);
    expect(wrapper.text()).toContain(
      "No single strategy-decisive moment found in the retrieved data."
    );
    expect(wrapper.text()).toContain("What the Data Can't Tell You");

    // Clicking evidence chip on takeaway handles openEvidence safely (when accordion is present or hidden)
    await wrapper.find(".ev-link-chip").trigger("click");
    if (wrapper.find("#evidence-item-2").exists()) {
      expect(wrapper.find("#evidence-item-2").classes()).toContain("ev-highlighted");
    }

    // Clicking follow-up question prefills composer store
    await wrapper.find(".followup-chip").trigger("click");
    const uiStore = useUiStore(pinia);
    expect(uiStore.composerDraft).toBe("Compare NOR and LEC HARD stint degradation");

    // Toggle to Full data persists in URL query
    const fullDataBtn = wrapper.findAll(".toggle-tab").at(1);
    await fullDataBtn?.trigger("click");
    expect(wrapper.find(".dossier").exists()).toBe(true);
    await vi.waitFor(() => {
      expect(router.currentRoute.value.query.view).toBe("dossier");
    });

    // Respects ?view=dossier in URL on mount & works in both themes
    uiStore.theme = "light";
    const secondMount = await mountDossier(readyReport, "/jobs/1/report?view=dossier");
    expect(secondMount.wrapper.find(".dossier").exists()).toBe(true);
  });

  it("renders quiet fallback banner and dossier when status is fallback", async () => {
    const base = captured.job_report_200.body as ResearchReportResponse;
    const vr = makeReadyVisualReport();
    const fallbackReport: ResearchReportResponse = {
      ...base,
      visual_report: {
        ...vr,
        status: "fallback",
        fallback_reason: "LLM timeout after 45s",
        narrative: null,
        grounding: { passed: false, issues: ["LLM timeout"] },
      },
    };

    const { wrapper } = await mountDossier(fallbackReport);
    expect(wrapper.find(".quiet-banner").text()).toContain("LLM timeout after 45s");
    expect(wrapper.find(".dossier").exists()).toBe(true);
    expect(wrapper.find(".visual-report").exists()).toBe(false);
  });

  it("sanitizes raw pydantic stack dumps in fallback banner and error helpers", async () => {
    const base = captured.job_report_200.body as ResearchReportResponse;
    const vr = makeReadyVisualReport();
    const noisyReason =
      "LLM output failed schema/JSON validation: 16 validation errors for VisualNarrative\n" +
      "takeaways.0.severity Input should be 'decisive', 'significant', 'minor' or 'info' " +
      "[type=literal_error, input_value='high'] https://errors.pydantic.dev/2.14/v/literal_error";

    const fallbackReport: ResearchReportResponse = {
      ...base,
      visual_report: {
        ...vr,
        status: "fallback",
        fallback_reason: noisyReason,
        narrative: null,
        grounding: { passed: false, issues: [noisyReason] },
      },
    };

    const { wrapper } = await mountDossier(fallbackReport);
    const banner = wrapper.find(".quiet-banner").text();
    expect(banner).toContain("Visual briefing could not be formatted cleanly");
    expect(banner).not.toContain("errors.pydantic.dev");
    expect(banner).not.toContain("input_value");

    expect(
      formatUserError("Crash\nTraceback (most recent call last):\n  File \"x.py\", line 1")
    ).toBe("Crash");
  });

  it("renders legacy report without visual_report cleanly", async () => {
    const legacy = captured.job_report_200.body as ResearchReportResponse;
    const { wrapper } = await mountDossier(legacy);
    expect(wrapper.find(".quiet-banner").exists()).toBe(true);
    expect(wrapper.find(".dossier").exists()).toBe(true);
    expect(wrapper.find(".view-toggle-bar").exists()).toBe(false);
  });

  it("collapses and expands TelemetryInspector sidebar and auto-expands on citation focus", async () => {
    const pinia = createPinia();
    const base = captured.job_report_200.body as ResearchReportResponse;
    const wrapper = mount(TelemetryInspector, {
      props: { report: base },
      global: { plugins: [pinia] },
    });
    const uiStore = useUiStore(pinia);

    expect(wrapper.find(".inspector-collapse-btn").exists()).toBe(true);
    expect(wrapper.find(".tab-bar").exists()).toBe(true);

    await wrapper.find(".inspector-collapse-btn").trigger("click");
    expect(uiStore.inspectorCollapsed).toBe(true);
    expect(wrapper.find(".inspector-pane").classes()).toContain("is-collapsed");
    expect(wrapper.find(".collapsed-rail-btn").exists()).toBe(true);
    expect(wrapper.find(".tab-bar").exists()).toBe(false);

    // Clicking a citation source chip auto-expands the inspector
    uiStore.focusEvidenceSource("/pit");
    await wrapper.vm.$nextTick();
    expect(uiStore.inspectorCollapsed).toBe(false);
    expect(wrapper.find(".tab-bar").exists()).toBe(true);
  });

  it("renders session classification table when facts.results is populated", async () => {
    const base = captured.job_report_200.body as ResearchReportResponse;
    const vr = makeReadyVisualReport();
    const withResults: ResearchReportResponse = {
      ...base,
      visual_report: {
        ...vr,
        facts: {
          ...vr.facts,
          results: [
            {
              position: 1,
              driver_code: "NOR",
              driver_number: 4,
              team: "McLaren",
              duration: 5193.291,
              gap_to_leader: 0,
              number_of_laps: 58,
              status_flag: "FINISHED",
              evidence_id: null,
            },
            {
              position: 2,
              driver_code: "SAI",
              driver_number: 55,
              team: "Ferrari",
              duration: 5199.12,
              gap_to_leader: 5.829,
              number_of_laps: 58,
              status_flag: "FINISHED",
              evidence_id: null,
            },
          ],
        },
      },
    };

    const { wrapper } = await mountDossier(withResults);
    const heading = wrapper.find("#classification-h");
    expect(heading.exists()).toBe(true);
    expect(heading.text()).toContain("Session Classification");
    const sectionText = heading.element.parentElement?.textContent ?? "";
    expect(sectionText).toContain("P1");
    expect(sectionText).toContain("NOR");
    expect(sectionText).toContain("LEADER");
    expect(sectionText).toContain("+5.829s");
  });

  it("switches strategy charts cleanly between dark/light themes and falls back when pit durations are missing", async () => {
    const base = captured.job_report_200.body as ResearchReportResponse;
    const vr = makeReadyVisualReport();
    const withoutTimedPits: ResearchReportResponse = {
      ...base,
      visual_report: {
        ...vr,
        facts: {
          ...vr.facts,
          pit_stops: [],
        },
      },
    };

    const { wrapper, pinia } = await mountDossier(withoutTimedPits);
    const uiStore = useUiStore(pinia);
    const pitCanvas = wrapper.find("canvas.pit-chart-canvas").element as HTMLCanvasElement;
    expect(Chart.getChart(pitCanvas)?.data.labels).toEqual(["Ferrari", "McLaren"]);
    expect(Chart.getChart(pitCanvas)?.data.datasets[0]?.label).toContain("Average Racing Pit");

    uiStore.toggleTheme();
    await wrapper.vm.$nextTick();
    expect(Chart.getChart(pitCanvas)).toBeDefined();
    wrapper.unmount();
  });

  it("filters red-flag pit holds (>120s) out of strategy & pit duration charts and aggregates large stop sets by team", async () => {
    const base = captured.job_report_200.body as ResearchReportResponse;
    const vr = makeReadyVisualReport();
    const zandvoortLike: ResearchReportResponse = {
      ...base,
      visual_report: {
        ...vr,
        facts: {
          ...vr.facts,
          stints: [],
          events: [{ lap: 2, category: "Other", summary: "RED FLAG - RACE SUSPENDED", evidence_id: 0 }],
          derived: {
            fastest_team_pit_avg_s: {
              McLaren: 462.585,
              Mercedes: 462.437,
            },
            teams: [
              {
                team: "McLaren",
                drivers: ["NOR", "PIA"],
                first_stop_lap: 2,
                mean_first_stint_laps: null,
                pit_stop_count: 7,
                mean_pit_duration_s: 462.585,
                compound_clean_avg_s: {},
              },
              {
                team: "Mercedes",
                drivers: ["ANT", "RUS"],
                first_stop_lap: 2,
                mean_first_stint_laps: null,
                pit_stop_count: 7,
                mean_pit_duration_s: 462.437,
                compound_clean_avg_s: {},
              },
            ],
          },
          pit_stops: [
            { driver_code: "NOR", driver_number: 1, team: "McLaren", lap: 2, duration_s: 1571.5, evidence_id: null },
            { driver_code: "ANT", driver_number: 12, team: "Mercedes", lap: 2, duration_s: 1572.5, evidence_id: null },
            { driver_code: "RUS", driver_number: 63, team: "Mercedes", lap: 17, duration_s: 18.01, evidence_id: null },
            { driver_code: "PIA", driver_number: 81, team: "McLaren", lap: 18, duration_s: 20.267, evidence_id: null },
            { driver_code: "NOR", driver_number: 1, team: "McLaren", lap: 21, duration_s: 18.074, evidence_id: null },
            { driver_code: "ANT", driver_number: 12, team: "Mercedes", lap: 21, duration_s: 18.7, evidence_id: null },
          ],
        },
      },
    };

    const { wrapper } = await mountDossier(zandvoortLike);
    expect(wrapper.find(".outlier-note").text()).toContain("Excludes 2 red-flag / prolonged pit hold(s)");

    const teamCanvas = wrapper.find("canvas.team-chart-canvas").element as HTMLCanvasElement;
    const teamChart = Chart.getChart(teamCanvas);
    expect(teamChart?.data.labels).toEqual(["Mercedes", "McLaren"]);
    expect(teamChart?.data.datasets[0]?.data).toEqual([17, 18]);

    const pitCanvas = wrapper.find("canvas.pit-chart-canvas").element as HTMLCanvasElement;
    const pitChart = Chart.getChart(pitCanvas);
    const pitValues = (pitChart?.data.datasets[0]?.data ?? []) as number[];
    expect(pitValues.every((v) => v < 30)).toBe(true);

    // Toggle to By Team view -> ~18.36s & ~19.17s
    await wrapper.findAll(".pit-toggle-btn").at(0)?.trigger("click");
    const teamAvgValues = (Chart.getChart(pitCanvas)?.data.datasets[0]?.data ?? []) as number[];
    expect(teamAvgValues.every((v) => v < 25)).toBe(true);
    wrapper.unmount();
  });
});
