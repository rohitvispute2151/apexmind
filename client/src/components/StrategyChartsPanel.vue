<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import {
  BarController,
  BarElement,
  CategoryScale,
  Chart,
  Legend,
  LinearScale,
  Tooltip,
  type ChartConfiguration,
  type Plugin,
  type TooltipItem,
} from "chart.js";
import type { VisualEvent, VisualPitStop, VisualStint, VisualTeamDerived } from "@/api/schemas";
import { useUiStore } from "@/stores/uiStore";

Chart.register(BarController, BarElement, CategoryScale, LinearScale, Tooltip, Legend);

const MAX_RACING_PIT_DURATION_S = 120;

const props = withDefaults(
  defineProps<{
    teams: VisualTeamDerived[];
    stints: VisualStint[];
    pitStops: VisualPitStop[];
    totalLaps: number;
    events?: VisualEvent[];
  }>(),
  {
    events: () => [],
  }
);

const uiStore = useUiStore();
const stintCanvasRef = ref<globalThis.HTMLCanvasElement | null>(null);
const teamCanvasRef = ref<globalThis.HTMLCanvasElement | null>(null);
const pitCanvasRef = ref<globalThis.HTMLCanvasElement | null>(null);

const userSelectedPitView = ref<"team" | "stops" | null>(null);

let stintChart: Chart<"bar", Array<[number, number] | null>, string> | null = null;
let teamChart: Chart<"bar", number[], string> | null = null;
let pitChart: Chart<"bar", number[], string> | null = null;

interface DriverTimelineRow {
  driver: string;
  team: string;
  stints: VisualStint[];
  pitLaps: number[];
}

const redFlagLaps = computed(() => {
  const laps = new Set<number>();
  for (const ev of props.events) {
    if (ev.lap === null || ev.lap === undefined) continue;
    const upper = ev.summary.toUpperCase();
    if (upper.includes("RED FLAG") || upper.includes("RACE SUSPENDED")) {
      laps.add(ev.lap);
    }
  }
  return laps;
});

function isPitHoldOutlier(stop: VisualPitStop): boolean {
  if (typeof stop.duration_s === "number" && stop.duration_s > MAX_RACING_PIT_DURATION_S) {
    return true;
  }
  if (
    redFlagLaps.value.has(stop.lap) &&
    (stop.duration_s === null || stop.duration_s === undefined || stop.duration_s > 60)
  ) {
    return true;
  }
  return false;
}

const excludedHoldStops = computed(() =>
  props.pitStops.filter((p) => isPitHoldOutlier(p))
);

const racingPitStops = computed(() =>
  props.pitStops.filter((p) => !isPitHoldOutlier(p))
);

const excludedSummaryNote = computed(() => {
  const count = excludedHoldStops.value.length;
  if (count === 0) return "";
  const laps = Array.from(new Set(excludedHoldStops.value.map((p) => p.lap))).sort((a, b) => a - b);
  const lapText = laps.length === 1 ? ` (Lap ${laps[0]})` : "";
  return `Excludes ${count} red-flag / prolonged pit hold(s) > ${MAX_RACING_PIT_DURATION_S}s${lapText}.`;
});

const driverRows = computed<DriverTimelineRow[]>(() => {
  const byDriver = new Map<string, { driver: string; team: string; stints: VisualStint[] }>();
  for (const s of props.stints) {
    const existing = byDriver.get(s.driver_code);
    if (existing) {
      existing.stints.push(s);
    } else {
      byDriver.set(s.driver_code, { driver: s.driver_code, team: s.team, stints: [s] });
    }
  }
  const activePits = racingPitStops.value.length > 0 ? racingPitStops.value : props.pitStops;
  return Array.from(byDriver.values()).map((row) => ({
    ...row,
    stints: [...row.stints].sort((a, b) => a.stint_no - b.stint_no),
    pitLaps: activePits.filter((p) => p.driver_code === row.driver).map((p) => p.lap),
  }));
});

const effectiveTotalLaps = computed(() => {
  if (props.totalLaps > 0) return props.totalLaps;
  const maxEnd = Math.max(0, ...props.stints.map((s) => s.lap_end));
  return maxEnd > 0 ? maxEnd : 58;
});

const activeCompounds = computed(() => {
  const seen = new Set<string>();
  for (const s of props.stints) {
    const norm = s.compound.trim().toUpperCase();
    if (norm) seen.add(norm);
  }
  return Array.from(seen);
});

const racingTimedStops = computed(() =>
  [...racingPitStops.value]
    .filter((p): p is VisualPitStop & { duration_s: number } => typeof p.duration_s === "number")
    .sort((a, b) => a.lap - b.lap || a.driver_code.localeCompare(b.driver_code))
);

interface TeamRacingMetrics {
  team: string;
  drivers: string[];
  firstStopLap: number | null;
  meanFirstStintLaps: number | null;
  racingStopCount: number;
  meanPitDurationS: number | null;
  minPitDurationS: number | null;
  maxPitDurationS: number | null;
}

const derivedTeamMetrics = computed<TeamRacingMetrics[]>(() => {
  const byTeamStops = new Map<string, VisualPitStop[]>();
  for (const stop of racingPitStops.value) {
    const list = byTeamStops.get(stop.team) ?? [];
    list.push(stop);
    byTeamStops.set(stop.team, list);
  }

  return props.teams.map((t) => {
    const tRacing = byTeamStops.get(t.team) ?? [];
    const racingTimed = tRacing
      .map((s) => s.duration_s)
      .filter((d): d is number => typeof d === "number");
    const firstStopLap =
      tRacing.length > 0
        ? Math.min(...tRacing.map((s) => s.lap))
        : excludedHoldStops.value.some((h) => h.team === t.team && h.lap === t.first_stop_lap)
          ? null
          : (t.first_stop_lap ?? null);

    const meanFromStops =
      racingTimed.length > 0
        ? Number((racingTimed.reduce((a, b) => a + b, 0) / racingTimed.length).toFixed(3))
        : null;
    const fallbackTeamMean =
      typeof t.mean_pit_duration_s === "number" && t.mean_pit_duration_s <= MAX_RACING_PIT_DURATION_S
        ? t.mean_pit_duration_s
        : null;

    return {
      team: t.team,
      drivers: t.drivers,
      firstStopLap,
      meanFirstStintLaps: t.mean_first_stint_laps ?? null,
      racingStopCount: tRacing.length > 0 ? tRacing.length : t.pit_stop_count,
      meanPitDurationS: meanFromStops ?? fallbackTeamMean,
      minPitDurationS: racingTimed.length > 0 ? Math.min(...racingTimed) : null,
      maxPitDurationS: racingTimed.length > 0 ? Math.max(...racingTimed) : null,
    };
  });
});

const teamsWithFirstStop = computed(() =>
  derivedTeamMetrics.value
    .filter((t) => t.firstStopLap !== null || t.meanFirstStintLaps !== null)
    .sort((a, b) => (a.firstStopLap ?? 999) - (b.firstStopLap ?? 999))
);

const hasOpeningStintData = computed(() =>
  teamsWithFirstStop.value.some((t) => typeof t.meanFirstStintLaps === "number")
);

const teamPitAverages = computed(() =>
  derivedTeamMetrics.value
    .filter((t): t is TeamRacingMetrics & { meanPitDurationS: number } => t.meanPitDurationS !== null)
    .sort((a, b) => a.meanPitDurationS - b.meanPitDurationS)
);

const canTogglePitView = computed(
  () => racingTimedStops.value.length > 0 && teamPitAverages.value.length > 1
);

const effectivePitView = computed<"team" | "stops">(() => {
  if (userSelectedPitView.value && canTogglePitView.value) {
    return userSelectedPitView.value;
  }
  return racingTimedStops.value.length > 14 && teamPitAverages.value.length > 0
    ? "team"
    : "stops";
});

const pitChartMode = computed<"stops" | "team-avg" | "team-count" | "none">(() => {
  if (racingTimedStops.value.length > 0) {
    return effectivePitView.value === "team" && teamPitAverages.value.length > 0
      ? "team-avg"
      : "stops";
  }
  if (teamPitAverages.value.length > 0) return "team-avg";
  if (derivedTeamMetrics.value.length > 0) return "team-count";
  return "none";
});

const pitChartTitle = computed(() => {
  if (pitChartMode.value === "stops") return "Pit-Stop Durations (s)";
  if (pitChartMode.value === "team-avg") return "Average Racing Pit Duration by Team (s)";
  return "Pit Stops by Team";
});

const stintAriaSummary = computed(() => {
  const driverList = driverRows.value
    .map((r) => `${r.driver}: ${r.stints.length} stint(s)`)
    .join("; ");
  return `Driver tyre stint and pit-stop timeline chart. ${driverList}`;
});

const teamAriaSummary = computed(() => {
  const parts = teamsWithFirstStop.value.map(
    (t) => `${t.team} first racing stop lap ${t.firstStopLap ?? "unknown"}`
  );
  return `First racing pit stop comparison chart. ${parts.join("; ")}`;
});

const pitAriaSummary = computed(() => `${pitChartTitle.value} chart.`);

function readCssToken(name: string, fallback: string): string {
  if (typeof window === "undefined" || typeof document === "undefined") return fallback;
  const value = window.getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  return value || fallback;
}

function resolvePalette() {
  const isLight = uiStore.theme === "light";
  return {
    isLight,
    textPrimary: readCssToken("--text-primary", isLight ? "#0f172a" : "#f1f5f9"),
    textSecondary: readCssToken("--text-secondary", isLight ? "#334155" : "#b4bfd3"),
    textMuted: readCssToken("--text-muted", isLight ? "#475569" : "#8d9ab3"),
    borderHairline: readCssToken(
      "--border-hairline",
      isLight ? "rgba(15, 23, 42, 0.11)" : "rgba(255, 255, 255, 0.08)"
    ),
    borderStrong: readCssToken(
      "--border-strong",
      isLight ? "rgba(15, 23, 42, 0.24)" : "rgba(255, 255, 255, 0.18)"
    ),
    bgSurfaceSolid: readCssToken("--bg-surface-solid", isLight ? "#ffffff" : "#0f131c"),
    bgCanvas: readCssToken("--bg-canvas", isLight ? "#f1f4f9" : "#080a0f"),
    accentLive: readCssToken("--accent-live", isLight ? "#007a5e" : "#00f0b5"),
    sectorPurple: readCssToken("--sector-purple", isLight ? "#7e22ce" : "#b85cff"),
    sectorYellow: readCssToken("--sector-yellow", isLight ? "#8f6300" : "#facc15"),
    sectorGreen: readCssToken("--sector-green", isLight ? "#007d3b" : "#00d964"),
    tyreSoft: readCssToken("--tyre-soft", "#ef4444"),
    tyreMedium: readCssToken("--tyre-medium", "#facc15"),
    tyreHard: readCssToken("--tyre-hard", isLight ? "#334155" : "#f1f5f9"),
    tyreInter: readCssToken("--tyre-inter", "#22c55e"),
    tyreWet: readCssToken("--tyre-wet", "#38bdf8"),
  };
}

type ChartPalette = ReturnType<typeof resolvePalette>;

function compoundColors(
  compound: string,
  palette: ChartPalette
): { bg: string; text: string } {
  switch (compound.trim().toUpperCase()) {
    case "SOFT":
      return { bg: palette.tyreSoft, text: "#ffffff" };
    case "MEDIUM":
      return { bg: palette.tyreMedium, text: "#080a0f" };
    case "HARD":
      return { bg: palette.tyreHard, text: palette.isLight ? "#ffffff" : "#080a0f" };
    case "INTERMEDIATE":
      return { bg: palette.tyreInter, text: "#080a0f" };
    case "WET":
      return { bg: palette.tyreWet, text: "#080a0f" };
    default:
      return { bg: palette.textMuted, text: "#ffffff" };
  }
}

function legendDotStyle(compound: string): Record<string, string> {
  const map: Record<string, string> = {
    SOFT: "var(--tyre-soft)",
    MEDIUM: "var(--tyre-medium)",
    HARD: "var(--tyre-hard)",
    INTERMEDIATE: "var(--tyre-inter)",
    WET: "var(--tyre-wet)",
  };
  return { backgroundColor: map[compound] ?? "var(--text-muted)" };
}

function prefersReducedMotion(): boolean {
  if (typeof window === "undefined" || typeof window.matchMedia !== "function") {
    return true;
  }
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

function baseTooltipConfig(palette: ChartPalette) {
  return {
    backgroundColor: palette.bgSurfaceSolid,
    titleColor: palette.textPrimary,
    bodyColor: palette.textSecondary,
    borderColor: palette.borderStrong,
    borderWidth: 1,
    padding: 10,
    cornerRadius: 6,
    titleFont: { family: "'JetBrains Mono', monospace", size: 11, weight: "bold" as const },
    bodyFont: { family: "'Space Grotesk', sans-serif", size: 12 },
  };
}

function renderStintChart(palette: ChartPalette): void {
  if (stintChart) {
    stintChart.destroy();
    stintChart = null;
  }
  const canvas = stintCanvasRef.value;
  if (!canvas || driverRows.value.length === 0) return;

  const rows = driverRows.value;
  const maxStints = Math.max(0, ...rows.map((r) => r.stints.length));
  const labels = rows.map((r) => `${r.driver} · ${r.team.slice(0, 3).toUpperCase()}`);

  const datasets = Array.from({ length: maxStints }, (_, slotIdx) => {
    const slotStints = rows.map((r) => r.stints[slotIdx] ?? null);
    return {
      label: `Stint ${slotIdx + 1}`,
      grouped: false,
      barThickness: 22,
      borderRadius: 4,
      borderSkipped: false as const,
      borderWidth: 1.5,
      borderColor: palette.bgCanvas,
      backgroundColor: slotStints.map((s) =>
        s ? compoundColors(s.compound, palette).bg : "transparent"
      ),
      data: slotStints.map((s): [number, number] | null =>
        s ? [Math.max(0, s.lap_start - 1), s.lap_end] : null
      ),
    };
  });

  const stintOverlayPlugin: Plugin<"bar"> = {
    id: "stintOverlay",
    afterDatasetsDraw(chart) {
      const { ctx, scales } = chart;
      const xScale = scales.x;
      const yScale = scales.y;
      if (!xScale || !yScale) return;

      ctx.save();
      ctx.font = "700 10px 'JetBrains Mono', monospace";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";

      rows.forEach((row, rIdx) => {
        row.stints.forEach((stint, sIdx) => {
          const meta = chart.getDatasetMeta(sIdx);
          const element = meta.data[rIdx];
          if (!element) return;
          const xStart = xScale.getPixelForValue(Math.max(0, stint.lap_start - 1));
          const xEnd = xScale.getPixelForValue(stint.lap_end);
          const width = Math.abs(xEnd - xStart);
          if (width >= 38) {
            const label = `${stint.compound.slice(0, 1).toUpperCase()} (${stint.lap_count})`;
            ctx.fillStyle = compoundColors(stint.compound, palette).text;
            ctx.fillText(label, (xStart + xEnd) / 2, element.y);
          }
        });

        row.pitLaps.forEach((pitLap) => {
          const px = xScale.getPixelForValue(pitLap);
          const py = yScale.getPixelForValue(rIdx);
          ctx.beginPath();
          ctx.arc(px, py, 4.5, 0, Math.PI * 2);
          ctx.fillStyle = palette.bgCanvas;
          ctx.fill();
          ctx.lineWidth = 2;
          ctx.strokeStyle = palette.accentLive;
          ctx.stroke();
        });
      });

      ctx.restore();
    },
  };

  const config: ChartConfiguration<"bar", Array<[number, number] | null>, string> = {
    type: "bar",
    data: { labels, datasets },
    plugins: [stintOverlayPlugin],
    options: {
      indexAxis: "y",
      responsive: true,
      maintainAspectRatio: false,
      animation: prefersReducedMotion() ? false : { duration: 250 },
      scales: {
        x: {
          min: 0,
          max: effectiveTotalLaps.value,
          title: {
            display: true,
            text: "Race Lap",
            color: palette.textMuted,
            font: { family: "'JetBrains Mono', monospace", size: 10 },
          },
          ticks: {
            color: palette.textMuted,
            font: { family: "'JetBrains Mono', monospace", size: 10 },
            callback: (val) => `L${val}`,
          },
          grid: { color: palette.borderHairline },
        },
        y: {
          ticks: {
            color: palette.textPrimary,
            font: { family: "'JetBrains Mono', monospace", size: 11, weight: "bold" },
          },
          grid: { display: false },
        },
      },
      plugins: {
        legend: { display: false },
        tooltip: {
          ...baseTooltipConfig(palette),
          callbacks: {
            title: (items: TooltipItem<"bar">[]) => {
              const item = items[0];
              if (!item) return "";
              const row = rows[item.dataIndex];
              const stint = row?.stints[item.datasetIndex];
              if (!row || !stint) return "";
              return `${row.driver} (${row.team}) · Stint ${stint.stint_no}`;
            },
            label: (item: TooltipItem<"bar">) => {
              const row = rows[item.dataIndex];
              const stint = row?.stints[item.datasetIndex];
              if (!stint) return "";
              const lines = [
                `${stint.compound}: Laps ${stint.lap_start}–${stint.lap_end} (${stint.lap_count} laps)`,
              ];
              if (typeof stint.clean_avg_s === "number") {
                lines.push(`Clean pace: ${stint.clean_avg_s.toFixed(3)}s (${stint.clean_lap_count} laps)`);
              }
              if (typeof stint.late_minus_early_s === "number") {
                const sign = stint.late_minus_early_s >= 0 ? "+" : "";
                lines.push(`Deg delta: ${sign}${stint.late_minus_early_s.toFixed(3)}s`);
              }
              return lines;
            },
          },
        },
      },
    },
  };

  stintChart = new Chart(canvas, config);
}

function renderTeamChart(palette: ChartPalette): void {
  if (teamChart) {
    teamChart.destroy();
    teamChart = null;
  }
  const canvas = teamCanvasRef.value;
  if (!canvas || teamsWithFirstStop.value.length === 0) return;

  const teams = teamsWithFirstStop.value;
  const datasets = [
    {
      label: "First Racing Stop (Lap)",
      data: teams.map((t) => t.firstStopLap ?? 0),
      backgroundColor: palette.accentLive,
      borderRadius: 4,
      maxBarThickness: 32,
    },
  ];
  if (hasOpeningStintData.value) {
    datasets.push({
      label: "Avg 1st Stint (Laps)",
      data: teams.map((t) => t.meanFirstStintLaps ?? 0),
      backgroundColor: palette.sectorPurple,
      borderRadius: 4,
      maxBarThickness: 32,
    });
  }

  const config: ChartConfiguration<"bar", number[], string> = {
    type: "bar",
    data: {
      labels: teams.map((t) => t.team),
      datasets,
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: prefersReducedMotion() ? false : { duration: 250 },
      scales: {
        x: {
          ticks: {
            color: palette.textPrimary,
            font: { family: "'Space Grotesk', sans-serif", size: 11, weight: "bold" },
          },
          grid: { display: false },
        },
        y: {
          beginAtZero: true,
          ticks: {
            color: palette.textMuted,
            font: { family: "'JetBrains Mono', monospace", size: 10 },
            callback: (val) => `L${val}`,
          },
          grid: { color: palette.borderHairline },
        },
      },
      plugins: {
        legend: {
          display: hasOpeningStintData.value,
          labels: {
            color: palette.textSecondary,
            boxWidth: 10,
            boxHeight: 10,
            font: { family: "'Space Grotesk', sans-serif", size: 11 },
          },
        },
        tooltip: {
          ...baseTooltipConfig(palette),
          callbacks: {
            afterBody: (items: TooltipItem<"bar">[]) => {
              const first = items[0];
              if (!first) return [];
              const team = teams[first.dataIndex];
              if (!team) return [];
              return [
                `Drivers: ${team.drivers.join(" · ")}`,
                `Racing stops: ${team.racingStopCount}`,
              ];
            },
          },
        },
      },
    },
  };

  teamChart = new Chart(canvas, config);
}

function renderPitChart(palette: ChartPalette): void {
  if (pitChart) {
    pitChart.destroy();
    pitChart = null;
  }
  const canvas = pitCanvasRef.value;
  if (!canvas || pitChartMode.value === "none") return;

  const teamColorPool = [
    palette.accentLive,
    palette.sectorPurple,
    palette.sectorYellow,
    palette.sectorGreen,
  ];
  const teamColorMap = new Map<string, string>();
  const getTeamColor = (team: string): string => {
    const existing = teamColorMap.get(team);
    if (existing) return existing;
    const next = teamColorPool[teamColorMap.size % teamColorPool.length] ?? palette.accentLive;
    teamColorMap.set(team, next);
    return next;
  };

  let labels: string[] = [];
  let values: number[] = [];
  let colors: string[] = [];
  let unit = "s";
  let tooltipExtra: string[] = [];

  if (pitChartMode.value === "stops") {
    const stops = racingTimedStops.value;
    labels = stops.map((s) => `${s.driver_code} (L${s.lap})`);
    values = stops.map((s) => Number(s.duration_s.toFixed(2)));
    colors = stops.map((s) => getTeamColor(s.team));
    tooltipExtra = stops.map((s) => `${s.team} · Lap ${s.lap}`);
  } else if (pitChartMode.value === "team-avg") {
    const teams = teamPitAverages.value;
    labels = teams.map((t) => t.team);
    values = teams.map((t) => Number(t.meanPitDurationS.toFixed(2)));
    colors = teams.map((t) => getTeamColor(t.team));
    tooltipExtra = teams.map((t) => {
      if (t.minPitDurationS !== null && t.maxPitDurationS !== null) {
        return `${t.racingStopCount} stop(s) · Range ${t.minPitDurationS.toFixed(2)}s–${t.maxPitDurationS.toFixed(2)}s`;
      }
      return `${t.racingStopCount} stop(s)`;
    });
  } else {
    unit = " stops";
    labels = derivedTeamMetrics.value.map((t) => t.team);
    values = derivedTeamMetrics.value.map((t) => t.racingStopCount);
    colors = derivedTeamMetrics.value.map((t) => getTeamColor(t.team));
    tooltipExtra = derivedTeamMetrics.value.map((t) => `Drivers: ${t.drivers.join(" · ")}`);
  }

  const config: ChartConfiguration<"bar", number[], string> = {
    type: "bar",
    data: {
      labels,
      datasets: [
        {
          label: pitChartTitle.value,
          data: values,
          backgroundColor: colors,
          borderRadius: 4,
          maxBarThickness: 32,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: prefersReducedMotion() ? false : { duration: 250 },
      scales: {
        x: {
          ticks: {
            color: palette.textPrimary,
            font: { family: "'JetBrains Mono', monospace", size: 10, weight: "bold" },
          },
          grid: { display: false },
        },
        y: {
          beginAtZero: true,
          ticks: {
            color: palette.textMuted,
            font: { family: "'JetBrains Mono', monospace", size: 10 },
            callback: (val) => `${val}${unit}`,
          },
          grid: { color: palette.borderHairline },
        },
      },
      plugins: {
        legend: { display: false },
        tooltip: {
          ...baseTooltipConfig(palette),
          callbacks: {
            label: (item: TooltipItem<"bar">) => {
              const raw = item.parsed.y ?? 0;
              return unit === "s" ? `Duration: ${raw.toFixed(2)}s` : `Pit stops: ${raw}`;
            },
            afterLabel: (item: TooltipItem<"bar">) => tooltipExtra[item.dataIndex] ?? "",
          },
        },
      },
    },
  };

  pitChart = new Chart(canvas, config);
}

function renderAllCharts(): void {
  const palette = resolvePalette();
  renderStintChart(palette);
  renderTeamChart(palette);
  renderPitChart(palette);
}

onMounted(() => {
  renderAllCharts();
});

watch(
  [
    () => uiStore.theme,
    () => props.teams,
    () => props.stints,
    () => props.pitStops,
    () => props.totalLaps,
    () => props.events,
    effectivePitView,
  ],
  () => {
    renderAllCharts();
  },
  { flush: "post" }
);

onBeforeUnmount(() => {
  stintChart?.destroy();
  teamChart?.destroy();
  pitChart?.destroy();
  stintChart = null;
  teamChart = null;
  pitChart = null;
});
</script>

<template>
  <div class="charts-panel">
    <!-- 1. Driver Stint & Pit-Stop Timeline Chart -->
    <div v-if="driverRows.length" class="chart-card">
      <div class="chart-head">
        <h3 class="chart-title">Driver Stint &amp; Pit-Stop Timeline</h3>
        <div class="compound-legend" aria-label="Tyre compound legend">
          <span v-for="comp in activeCompounds" :key="comp" class="legend-item tabular-nums">
            <span class="legend-dot" :style="legendDotStyle(comp)" aria-hidden="true" />
            <span>{{ comp }}</span>
          </span>
          <span v-if="racingPitStops.length" class="legend-item tabular-nums">
            <span class="legend-pit-marker" aria-hidden="true" />
            <span>Pit stop</span>
          </span>
        </div>
      </div>

      <div
        class="chart-box stint-chart-box"
        :style="{ height: `${Math.max(170, driverRows.length * 42 + 64)}px` }"
      >
        <canvas
          ref="stintCanvasRef"
          class="chart-canvas stint-chart-canvas"
          role="img"
          :aria-label="stintAriaSummary"
        />
      </div>

      <!-- Accessible Screen Reader Table -->
      <table class="sr-only">
        <caption>Driver stint and pit-stop timeline</caption>
        <thead>
          <tr>
            <th>Driver</th>
            <th>Team</th>
            <th>Stints</th>
            <th>Pit Laps</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in driverRows" :key="row.driver">
            <td>{{ row.driver }}</td>
            <td>{{ row.team }}</td>
            <td>
              {{
                row.stints
                  .map((s) => `Stint ${s.stint_no}: ${s.compound} Laps ${s.lap_start}-${s.lap_end}`)
                  .join("; ")
              }}
            </td>
            <td>{{ row.pitLaps.join(", ") || "None" }}</td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- 2. Team Opening Strategy & Pit-Stop Durations Grid -->
    <div v-if="teamsWithFirstStop.length || pitChartMode !== 'none'" class="strategy-charts-grid">
      <div v-if="teamsWithFirstStop.length" class="chart-card">
        <h3 class="chart-title">
          {{ hasOpeningStintData ? "First Stop & Opening Stint Comparison" : "First Racing Pit Stop (Lap)" }}
        </h3>
        <div class="chart-box metric-chart-box">
          <canvas
            ref="teamCanvasRef"
            class="chart-canvas team-chart-canvas"
            role="img"
            :aria-label="teamAriaSummary"
          />
        </div>
        <table class="sr-only">
          <caption>Team opening strategy summary</caption>
          <thead>
            <tr>
              <th>Team</th>
              <th>Drivers</th>
              <th>First Racing Stop Lap</th>
              <th>Avg First Stint</th>
              <th>Racing Stops</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="t in teamsWithFirstStop" :key="t.team">
              <td>{{ t.team }}</td>
              <td>{{ t.drivers.join(", ") }}</td>
              <td>{{ t.firstStopLap ?? "—" }}</td>
              <td>{{ t.meanFirstStintLaps ?? "—" }}</td>
              <td>{{ t.racingStopCount }}</td>
            </tr>
          </tbody>
        </table>
      </div>

      <div v-if="pitChartMode !== 'none'" class="chart-card">
        <div class="chart-head">
          <h3 class="chart-title">{{ pitChartTitle }}</h3>
          <div v-if="canTogglePitView" class="pit-view-toggle" role="group" aria-label="Pit duration grouping">
            <button
              type="button"
              class="pit-toggle-btn"
              :class="{ active: effectivePitView === 'team' }"
              @click="userSelectedPitView = 'team'"
            >
              By Team
            </button>
            <button
              type="button"
              class="pit-toggle-btn"
              :class="{ active: effectivePitView === 'stops' }"
              @click="userSelectedPitView = 'stops'"
            >
              All ({{ racingTimedStops.length }})
            </button>
          </div>
        </div>

        <p v-if="excludedSummaryNote" class="outlier-note tabular-nums">
          {{ excludedSummaryNote }}
        </p>

        <div class="chart-scroll-x">
          <div
            class="chart-box metric-chart-box"
            :style="
              pitChartMode === 'stops' && racingTimedStops.length > 16
                ? { minWidth: `${racingTimedStops.length * 32}px` }
                : undefined
            "
          >
            <canvas
              ref="pitCanvasRef"
              class="chart-canvas pit-chart-canvas"
              role="img"
              :aria-label="pitAriaSummary"
            />
          </div>
        </div>

        <table v-if="racingPitStops.length" class="sr-only">
          <caption>Racing pit-stop timings</caption>
          <thead>
            <tr>
              <th>Driver</th>
              <th>Team</th>
              <th>Lap</th>
              <th>Duration (s)</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(p, idx) in racingPitStops" :key="`${p.driver_code}-${p.lap}-${idx}`">
              <td>{{ p.driver_code }}</td>
              <td>{{ p.team }}</td>
              <td>{{ p.lap }}</td>
              <td>{{ p.duration_s ?? "—" }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>

<style scoped>
.charts-panel {
  display: grid;
  gap: var(--space-3);
  min-width: 0;
}

.strategy-charts-grid {
  display: grid;
  gap: var(--space-3);
  grid-template-columns: minmax(0, 1fr);
}

@media (min-width: 720px) {
  .strategy-charts-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

.chart-card {
  padding: var(--space-3);
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-hairline);
  background: var(--bg-row-alt);
  display: grid;
  gap: var(--space-2);
  align-content: start;
  min-width: 0;
}

.chart-head {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: var(--space-2);
}

.chart-title {
  margin: 0;
  font-size: var(--text-xs);
  font-weight: 700;
  letter-spacing: 0.04em;
  color: var(--text-primary);
}

.pit-view-toggle {
  display: inline-flex;
  border-radius: var(--radius-xs);
  border: 1px solid var(--border-strong);
  overflow: hidden;
}

.pit-toggle-btn {
  border: 0;
  background: transparent;
  color: var(--text-muted);
  font-family: var(--font-mono);
  font-size: var(--text-2xs);
  font-weight: 600;
  padding: 0.16rem 0.45rem;
  cursor: pointer;
}

.pit-toggle-btn.active {
  background: var(--accent-live-bg);
  color: var(--accent-live);
}

.outlier-note {
  margin: 0;
  font-size: var(--text-2xs);
  color: var(--text-muted);
}

.compound-legend {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-2);
}

.legend-item {
  display: inline-flex;
  align-items: center;
  gap: 0.3rem;
  font-size: var(--text-2xs);
  color: var(--text-secondary);
}

.legend-dot {
  width: 9px;
  height: 9px;
  border-radius: 2px;
  border: 1px solid var(--border-strong);
  flex-shrink: 0;
}

.legend-pit-marker {
  width: 9px;
  height: 9px;
  border-radius: 50%;
  background: var(--bg-canvas);
  border: 2px solid var(--accent-live);
  flex-shrink: 0;
}

.chart-scroll-x {
  overflow-x: auto;
  min-width: 0;
  max-width: 100%;
}

.chart-box {
  position: relative;
  width: 100%;
  min-width: 0;
}

.metric-chart-box {
  height: 230px;
}

.chart-canvas {
  display: block;
  width: 100%;
  height: 100%;
}
</style>
