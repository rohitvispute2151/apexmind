<script setup lang="ts">
import { computed } from "vue";
import type {
  ResearchReportResponse,
  VisualReport,
  VisualResultEntry,
  VisualStint,
} from "@/api/schemas";
import TyreBadge from "@/components/TyreBadge.vue";
import { useUiStore } from "@/stores/uiStore";

const props = defineProps<{
  report: ResearchReportResponse;
  visualReport: VisualReport;
}>();

const emit = defineEmits<{
  openEvidence: [evidenceId: number];
  prefillQuestion: [question: string];
}>();

const uiStore = useUiStore();
const facts = computed(() => props.visualReport.facts);
const narrative = computed(() => props.visualReport.narrative);

const sourceEndpoints = computed(() => {
  const counts: Record<string, number> = {};
  for (const ev of props.report.report_data.supporting_evidence) {
    counts[ev.source_endpoint] = (counts[ev.source_endpoint] ?? 0) + 1;
  }
  return Object.entries(counts).map(([endpoint, count]) => ({ endpoint, count }));
});

const driverRows = computed(() => {
  const byDriver = new Map<string, { driver: string; team: string; stints: VisualStint[] }>();
  for (const s of facts.value.stints) {
    const existing = byDriver.get(s.driver_code);
    if (existing) {
      existing.stints.push(s);
    } else {
      byDriver.set(s.driver_code, { driver: s.driver_code, team: s.team, stints: [s] });
    }
  }
  return Array.from(byDriver.values()).map((row) => ({
    ...row,
    stints: [...row.stints].sort((a, b) => a.stint_no - b.stint_no),
    pitLaps: facts.value.pit_stops
      .filter((p) => p.driver_code === row.driver)
      .map((p) => p.lap),
  }));
});

const timelineTotalLaps = computed(() => {
  const explicit = facts.value.kpis.total_laps;
  if (explicit && explicit > 0) return explicit;
  const maxEnd = Math.max(0, ...facts.value.stints.map((s) => s.lap_end));
  return maxEnd > 0 ? maxEnd : 58;
});

const sortedMoments = computed(() =>
  [...(narrative.value?.decisive_moments ?? [])].sort((a, b) => a.rank - b.rank)
);

const caveatItems = computed(() => {
  const n = narrative.value;
  const items = [
    ...(n?.unanswered ?? []),
    ...(n?.data_quality_notes ?? []),
  ];
  if (items.length === 0) {
    return facts.value.data_quality_flags;
  }
  return Array.from(new Set(items));
});

const insightByStint = computed(() => {
  const map = new Map<string, { text: string; evidence_ids: number[] }>();
  for (const ti of narrative.value?.tyre_insights ?? []) {
    map.set(`${ti.driver_code.toUpperCase()}:${ti.stint_no}`, {
      text: ti.text,
      evidence_ids: ti.evidence_ids,
    });
  }
  return map;
});

function compoundColorVar(compound: string): string {
  switch (compound.trim().toUpperCase()) {
    case "SOFT":
      return "var(--tyre-soft)";
    case "MEDIUM":
      return "var(--tyre-medium)";
    case "HARD":
      return "var(--tyre-hard)";
    case "INTERMEDIATE":
      return "var(--tyre-inter)";
    case "WET":
      return "var(--tyre-wet)";
    default:
      return "var(--text-muted)";
  }
}

function compoundShortCode(compound: string): string {
  return compound.trim().slice(0, 1).toUpperCase() || "?";
}

function degradationLabel(flag: VisualStint["degradation_flag"]): string {
  if (flag === "possible_degradation") {
    return "Possible degradation (may be traffic)";
  }
  if (flag === "insufficient_laps") {
    return "Too few clean laps";
  }
  return "No clear degradation";
}

function degradationTone(flag: VisualStint["degradation_flag"]): string {
  if (flag === "possible_degradation") return "deg-warn";
  if (flag === "insufficient_laps") return "deg-muted";
  return "deg-ok";
}

function deltaBarWidthPct(delta: number | null | undefined): number {
  if (delta === null || delta === undefined) return 0;
  return Math.min(100, Math.max(8, Math.round((Math.abs(delta) / 1.5) * 100)));
}

function formatResultGap(entry: VisualResultEntry): string {
  const gap = entry.gap_to_leader;
  if (gap === null || gap === undefined) {
    return entry.position === 1 ? "LEADER" : "—";
  }
  if (Array.isArray(gap)) {
    const parts = gap
      .filter((v): v is number | string => v !== null && v !== undefined)
      .map((v) => (typeof v === "number" ? (v === 0 ? "0.000s" : `+${v.toFixed(3)}s`) : v));
    return parts.length ? parts.join(" / ") : "—";
  }
  if (typeof gap === "number") {
    if (gap === 0 && entry.position === 1) return "LEADER";
    return gap === 0 ? "0.000s" : `+${gap.toFixed(3)}s`;
  }
  return gap;
}

function severityMeta(severity: string): { label: string; cls: string; icon: string } {
  switch (severity) {
    case "decisive":
      return { label: "DECISIVE", cls: "sev-decisive", icon: "bolt" };
    case "significant":
      return { label: "SIGNIFICANT", cls: "sev-significant", icon: "warn" };
    case "minor":
      return { label: "MINOR", cls: "sev-minor", icon: "dot" };
    default:
      return { label: "INFO", cls: "sev-info", icon: "info" };
  }
}

const SVG_LEFT = 92;
const SVG_WIDTH = 660;
const SVG_PLOT_W = 544;
const ROW_H = 34;

function lapToX(lap: number): number {
  const total = timelineTotalLaps.value;
  return SVG_LEFT + ((lap - 1) / Math.max(1, total)) * SVG_PLOT_W;
}

function stintWidth(startLap: number, endLap: number): number {
  const total = timelineTotalLaps.value;
  return Math.max(8, ((endLap - startLap + 1) / Math.max(1, total)) * SVG_PLOT_W);
}

const xAxisTicks = computed(() => {
  const total = timelineTotalLaps.value;
  const ticks = [1];
  const step = total > 40 ? 15 : 10;
  for (let l = step; l < total; l += step) {
    ticks.push(l);
  }
  if (total > 1) ticks.push(total);
  return ticks;
});
</script>

<template>
  <article v-if="narrative" class="visual-report" aria-labelledby="visual-verdict-title">
    <!-- 1. Verdict Hero -->
    <header class="verdict-hero">
      <div class="hero-meta">
        <span class="verified-pill tabular-nums">
          {{ facts.kpis.confidence_label.replace(/_/g, " ").toUpperCase() }} //
          {{ facts.kpis.verified_claims_count }} VERIFIED CLAIMS
        </span>
      </div>
      <h1 id="visual-verdict-title" class="verdict-headline">
        {{ narrative.verdict_headline }}
      </h1>
      <p class="verdict-summary">{{ narrative.verdict_summary }}</p>

      <div v-if="sourceEndpoints.length" class="citation-strip" role="group" aria-label="Source citations">
        <button
          v-for="src in sourceEndpoints"
          :key="src.endpoint"
          type="button"
          class="citation-chip tabular-nums"
          @click="uiStore.focusEvidenceSource(src.endpoint)"
        >
          openf1:{{ src.endpoint }} ({{ src.count }})
        </button>
      </div>
    </header>

    <!-- 2. Key Takeaways (3-5 severity cards) -->
    <section class="hud-panel section-block" aria-labelledby="takeaways-h">
      <h2 id="takeaways-h" class="section-heading">Key Takeaways</h2>
      <div class="takeaway-grid">
        <article
          v-for="(item, idx) in narrative.takeaways"
          :key="idx"
          class="takeaway-card"
          :class="severityMeta(item.severity).cls"
        >
          <div class="takeaway-top">
            <span class="sev-badge tabular-nums">
              <svg viewBox="0 0 14 14" width="12" height="12" aria-hidden="true">
                <polygon
                  v-if="severityMeta(item.severity).icon === 'bolt'"
                  points="8,1 3,8 7,8 6,13 11,6 7,6"
                  fill="currentColor"
                />
                <path
                  v-else-if="severityMeta(item.severity).icon === 'warn'"
                  d="M7 1.5 L13 12 L1 12 Z"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="1.4"
                />
                <circle v-else cx="7" cy="7" r="4" fill="currentColor" />
              </svg>
              <span>{{ severityMeta(item.severity).label }}</span>
            </span>
            <span v-if="item.favours" class="favour-pill">{{ item.favours }}</span>
          </div>
          <h3 class="takeaway-title">{{ item.title }}</h3>
          <p class="takeaway-text tabular-nums">{{ item.text }}</p>
          <div class="ev-chip-row" role="group" aria-label="Supporting evidence links">
            <button
              v-for="eid in item.evidence_ids"
              :key="eid"
              type="button"
              class="ev-link-chip tabular-nums"
              @click="emit('openEvidence', eid)"
            >
              ev #{{ eid }}
            </button>
          </div>
        </article>
      </div>
    </section>

    <!-- 3. KPI Strip -->
    <section class="kpi-strip" aria-label="Session telemetry key metrics">
      <div class="hud-panel kpi-card">
        <span class="kpi-label">LAPS</span>
        <span class="kpi-value tabular-nums">{{ facts.kpis.total_laps ?? "—" }}</span>
      </div>
      <div class="hud-panel kpi-card">
        <span class="kpi-label">PIT STOPS</span>
        <span class="kpi-value tabular-nums">{{ facts.kpis.total_pit_stops }}</span>
      </div>
      <div class="hud-panel kpi-card">
        <span class="kpi-label">BEST LAP</span>
        <span class="kpi-value tabular-nums">
          {{
            facts.kpis.best_lap_driver && facts.kpis.best_lap_s !== null && facts.kpis.best_lap_s !== undefined
              ? `${facts.kpis.best_lap_driver} ${facts.kpis.best_lap_s.toFixed(3)}s`
              : "—"
          }}
        </span>
      </div>
      <div class="hud-panel kpi-card">
        <span class="kpi-label">VERIFIED CLAIMS</span>
        <span class="kpi-value tabular-nums">{{ facts.kpis.verified_claims_count }}</span>
      </div>
    </section>

    <!-- 6. Decisive Moments -->
    <section class="hud-panel section-block" aria-labelledby="visual-moments-h">
      <h2 id="visual-moments-h" class="section-heading">Decisive Strategic Moments</h2>
      <p v-if="!sortedMoments.length" class="empty-note">
        No single strategy-decisive moment found in the retrieved data.
      </p>
      <ol v-else class="moment-timeline">
        <li v-for="m in sortedMoments" :key="`${m.rank}-${m.title}`" class="moment-item">
          <span class="moment-rank tabular-nums">#{{ m.rank }}</span>
          <div class="moment-body">
            <div class="moment-head">
              <span v-if="m.lap !== null && m.lap !== undefined" class="moment-lap tabular-nums">
                Lap {{ m.lap }}
              </span>
              <strong class="moment-title">{{ m.title }}</strong>
            </div>
            <p class="moment-text tabular-nums">{{ m.text }}</p>
            <div class="ev-chip-row">
              <button
                v-for="eid in m.evidence_ids"
                :key="eid"
                type="button"
                class="ev-link-chip tabular-nums"
                @click="emit('openEvidence', eid)"
              >
                ev #{{ eid }}
              </button>
            </div>
          </div>
        </li>
      </ol>
    </section>
    
    <!-- 4. Strategy Comparison + SVG Stint Timeline + Pit-Stop Table -->
    <section class="hud-panel section-block" aria-labelledby="strategy-h">
      <div class="section-head-row">
        <h2 id="strategy-h" class="section-heading">Team Strategy &amp; Stint Timeline</h2>
        <div class="ev-chip-row">
          <button
            v-for="eid in narrative.team_comparison.evidence_ids"
            :key="eid"
            type="button"
            class="ev-link-chip tabular-nums"
            @click="emit('openEvidence', eid)"
          >
            ev #{{ eid }}
          </button>
        </div>
      </div>

      <p class="strategy-summary tabular-nums">{{ narrative.team_comparison.text }}</p>

      <div v-if="facts.derived.teams.length" class="team-grid">
        <div v-for="team in facts.derived.teams" :key="team.team" class="team-card">
          <div class="team-head">
            <strong class="team-name">{{ team.team }}</strong>
            <span class="team-drivers tabular-nums">{{ team.drivers.join(" · ") }}</span>
          </div>
          <dl class="team-metrics tabular-nums">
            <div>
              <dt>First stop</dt>
              <dd>{{ team.first_stop_lap !== null && team.first_stop_lap !== undefined ? `Lap ${team.first_stop_lap}` : "—" }}</dd>
            </div>
            <div>
              <dt>Avg 1st stint</dt>
              <dd>{{ team.mean_first_stint_laps !== null && team.mean_first_stint_laps !== undefined ? `${team.mean_first_stint_laps} laps` : "—" }}</dd>
            </div>
            <div>
              <dt>Stops</dt>
              <dd>{{ team.pit_stop_count }}</dd>
            </div>
            <div>
              <dt>Avg pit time</dt>
              <dd>{{ team.mean_pit_duration_s !== null && team.mean_pit_duration_s !== undefined ? `${team.mean_pit_duration_s.toFixed(2)}s` : "—" }}</dd>
            </div>
          </dl>
        </div>
      </div>

      <!-- Pure SVG Stint Timeline -->
      <div v-if="driverRows.length" class="timeline-wrap">
        <svg
          class="stint-svg"
          :viewBox="`0 0 ${SVG_WIDTH} ${driverRows.length * ROW_H + 34}`"
          role="img"
          aria-hidden="true"
        >
          <g v-for="(row, rIdx) in driverRows" :key="row.driver">
            <text
              x="8"
              :y="rIdx * ROW_H + 22"
              class="svg-drv-label"
            >
              {{ row.driver }}
            </text>
            <text
              x="44"
              :y="rIdx * ROW_H + 22"
              class="svg-team-label"
            >
              {{ row.team.slice(0, 3).toUpperCase() }}
            </text>
            <g v-for="stint in row.stints" :key="`${row.driver}-${stint.stint_no}`">
              <rect
                :x="lapToX(stint.lap_start)"
                :y="rIdx * ROW_H + 8"
                :width="stintWidth(stint.lap_start, stint.lap_end)"
                height="20"
                rx="3"
                :fill="compoundColorVar(stint.compound)"
                fill-opacity="0.85"
                stroke="var(--bg-canvas)"
                stroke-width="1.5"
              />
              <text
                :x="lapToX(stint.lap_start) + stintWidth(stint.lap_start, stint.lap_end) / 2"
                :y="rIdx * ROW_H + 22"
                text-anchor="middle"
                class="svg-stint-code"
              >
                {{ compoundShortCode(stint.compound) }} ({{ stint.lap_count }})
              </text>
            </g>
            <circle
              v-for="pitLap in row.pitLaps"
              :key="`pit-${row.driver}-${pitLap}`"
              :cx="lapToX(pitLap + 1)"
              :cy="rIdx * ROW_H + 18"
              r="4"
              fill="var(--bg-canvas)"
              stroke="var(--accent-live)"
              stroke-width="2"
            />
          </g>
          <!-- Lap Axis -->
          <line
            :x1="SVG_LEFT"
            :y1="driverRows.length * ROW_H + 8"
            :x2="SVG_LEFT + SVG_PLOT_W"
            :y2="driverRows.length * ROW_H + 8"
            stroke="var(--border-strong)"
            stroke-width="1"
          />
          <g v-for="tick in xAxisTicks" :key="tick">
            <text
              :x="lapToX(tick)"
              :y="driverRows.length * ROW_H + 24"
              text-anchor="middle"
              class="svg-axis-label"
            >
              L{{ tick }}
            </text>
          </g>
        </svg>

        <!-- Accessible Data Table Alternative -->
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

      <!-- Pit-Stop Table -->
      <div v-if="facts.pit_stops.length" class="table-wrap">
        <table class="pit-table tabular-nums">
          <thead>
            <tr>
              <th>Driver</th>
              <th>Team</th>
              <th>Lap</th>
              <th>Duration</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(pit, idx) in facts.pit_stops" :key="`${pit.driver_code}-${pit.lap}-${idx}`">
              <td><strong>{{ pit.driver_code }}</strong></td>
              <td>{{ pit.team }}</td>
              <td>Lap {{ pit.lap }}</td>
              <td>{{ pit.duration_s !== null && pit.duration_s !== undefined ? `${pit.duration_s.toFixed(2)}s` : "—" }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <!-- 5. Tyre Analysis -->
    <section class="hud-panel section-block" aria-labelledby="visual-tyre-h">
      <h2 id="visual-tyre-h" class="section-heading">Tyre Pace &amp; Degradation Signals</h2>
      <ul class="tyre-list">
        <li
          v-for="stint in facts.stints"
          :key="`${stint.driver_code}-${stint.stint_no}`"
          class="tyre-item"
        >
          <div class="tyre-row-top">
            <div class="tyre-id">
              <TyreBadge :compound="stint.compound" />
              <strong class="tabular-nums">{{ stint.driver_code }} S{{ stint.stint_no }}</strong>
              <span class="stint-laps tabular-nums">
                L{{ stint.lap_start }}–{{ stint.lap_end }}
                <template v-if="stint.clean_avg_s !== null && stint.clean_avg_s !== undefined">
                  · {{ stint.clean_avg_s.toFixed(3) }}s avg ({{ stint.clean_lap_count }} clean)
                </template>
              </span>
            </div>
            <span class="deg-badge" :class="degradationTone(stint.degradation_flag)">
              {{ degradationLabel(stint.degradation_flag) }}
            </span>
          </div>

          <div class="delta-bar-row">
            <span class="delta-label tabular-nums">
              Pace delta:
              {{
                stint.late_minus_early_s !== null && stint.late_minus_early_s !== undefined
                  ? `${stint.late_minus_early_s >= 0 ? "+" : ""}${stint.late_minus_early_s.toFixed(3)}s`
                  : "—"
              }}
            </span>
            <div class="delta-track" aria-hidden="true">
              <div
                class="delta-fill"
                :class="(stint.late_minus_early_s ?? 0) > 0.4 ? 'fill-slow' : 'fill-clean'"
                :style="{ width: `${deltaBarWidthPct(stint.late_minus_early_s)}%` }"
              />
            </div>
          </div>

          <div
            v-if="insightByStint.get(`${stint.driver_code.toUpperCase()}:${stint.stint_no}`)"
            class="stint-insight-row"
          >
            <p class="stint-insight-text tabular-nums">
              {{ insightByStint.get(`${stint.driver_code.toUpperCase()}:${stint.stint_no}`)?.text }}
            </p>
            <button
              v-for="eid in insightByStint.get(`${stint.driver_code.toUpperCase()}:${stint.stint_no}`)?.evidence_ids"
              :key="eid"
              type="button"
              class="ev-link-chip tabular-nums"
              @click="emit('openEvidence', eid)"
            >
              ev #{{ eid }}
            </button>
          </div>
        </li>
      </ul>
    </section>

    <!-- 3b. Session Classification Table -->
    <section
      v-if="facts.results.length"
      class="hud-panel section-block"
      aria-labelledby="classification-h"
    >
      <h2 id="classification-h" class="section-heading">Session Classification</h2>
      <div class="table-wrap">
        <table class="pit-table tabular-nums">
          <thead>
            <tr>
              <th>Pos</th>
              <th>Driver</th>
              <th>Team</th>
              <th>Laps</th>
              <th>Gap</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="row in facts.results"
              :key="`${row.driver_number}-${row.position ?? 'na'}`"
            >
              <td><strong>{{ row.position !== null && row.position !== undefined ? `P${row.position}` : "—" }}</strong></td>
              <td><strong>{{ row.driver_code }}</strong></td>
              <td>{{ row.team }}</td>
              <td>{{ row.number_of_laps ?? "—" }}</td>
              <td>{{ formatResultGap(row) }}</td>
              <td>{{ row.status_flag }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <!-- 7. What the Data Can't Tell You -->
    <section
      v-if="caveatItems.length"
      class="hud-panel section-block caveat-panel"
      aria-labelledby="cant-tell-h"
    >
      <h2 id="cant-tell-h" class="section-heading caveat-heading">
        What the Data Can't Tell You
      </h2>
      <ul class="clean-list tabular-nums">
        <li v-for="(item, idx) in caveatItems" :key="idx">{{ item }}</li>
      </ul>
    </section>

    <!-- 8. Follow-up Questions -->
    <section
      v-if="narrative.follow_up_questions.length"
      class="hud-panel section-block"
      aria-labelledby="followup-h"
    >
      <h2 id="followup-h" class="section-heading">Suggested Follow-up Questions</h2>
      <div class="followup-row">
        <button
          v-for="(q, idx) in narrative.follow_up_questions"
          :key="idx"
          type="button"
          class="followup-chip"
          @click="emit('prefillQuestion', q)"
        >
          {{ q }}
        </button>
      </div>
    </section>
  </article>
</template>

<style scoped>
.visual-report {
  display: grid;
  gap: var(--space-4);
  min-width: 0;
  max-width: 100%;
}

.verdict-hero {
  padding: var(--space-5);
  border-radius: var(--radius-lg);
  border: 1px solid var(--border-strong);
  border-left: 3px solid var(--sector-purple);
  background: var(--bg-surface);
  min-width: 0;
}

.hero-meta {
  margin-bottom: var(--space-2);
}

.verified-pill {
  display: inline-block;
  padding: 0.16rem 0.55rem;
  border-radius: var(--radius-xs);
  background: var(--sector-purple-bg);
  color: var(--sector-purple);
  border: 1px solid var(--sector-purple);
  font-size: var(--text-2xs);
  font-weight: 700;
  letter-spacing: 0.06em;
}

.verdict-headline {
  margin: 0 0 var(--space-2);
  font-size: var(--text-2xl);
  line-height: 1.2;
}

.verdict-summary {
  margin: 0 0 var(--space-4);
  color: var(--text-secondary);
  font-size: var(--text-sm);
}

.citation-strip,
.ev-chip-row,
.followup-row {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}

.citation-chip,
.ev-link-chip {
  padding: 0.2rem 0.5rem;
  border-radius: var(--radius-xs);
  border: 1px solid var(--border-luminous);
  background: var(--accent-live-bg);
  color: var(--accent-live);
  font-size: var(--text-2xs);
  font-weight: 700;
  cursor: pointer;
}

.ev-link-chip {
  border-color: var(--border-strong);
  background: var(--bg-elevated);
}

.ev-link-chip:hover {
  border-color: var(--border-luminous);
}

.section-block {
  padding: var(--space-4);
}

.section-head-row {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: var(--space-2);
  margin-bottom: var(--space-3);
}

.section-head-row .section-heading {
  margin-bottom: 0;
}

.section-heading {
  margin: 0 0 var(--space-3);
  font-size: var(--text-sm);
  text-transform: uppercase;
  letter-spacing: 0.06em;
  color: var(--text-muted);
}

.takeaway-grid {
  display: grid;
  gap: var(--space-3);
  grid-template-columns: minmax(0, 1fr);
  min-width: 0;
}

@media (min-width: 720px) {
  .takeaway-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

.takeaway-card {
  padding: var(--space-3);
  border-radius: var(--radius-md);
  border: 1px solid var(--border-hairline);
  border-left-width: 3px;
  background: var(--bg-row-alt);
  display: grid;
  gap: var(--space-2);
  min-width: 0;
  overflow-wrap: anywhere;
}

.sev-decisive {
  border-left-color: var(--sector-purple);
  background: var(--sector-purple-bg);
}

.sev-decisive .sev-badge {
  color: var(--sector-purple);
}

.sev-significant {
  border-left-color: var(--sector-yellow);
  background: var(--sector-yellow-bg);
}

.sev-significant .sev-badge {
  color: var(--sector-yellow);
}

.sev-minor,
.sev-info {
  border-left-color: var(--sector-neutral);
  background: var(--sector-neutral-bg);
}

.sev-minor .sev-badge,
.sev-info .sev-badge {
  color: var(--sector-neutral);
}

.takeaway-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: var(--space-2);
}

.sev-badge {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  font-size: var(--text-2xs);
  font-weight: 700;
  letter-spacing: 0.06em;
}

.favour-pill {
  padding: 0.1rem 0.45rem;
  border-radius: var(--radius-xs);
  border: 1px solid var(--border-strong);
  font-size: var(--text-2xs);
  color: var(--text-secondary);
}

.takeaway-title {
  margin: 0;
  font-size: var(--text-base);
}

.takeaway-text {
  margin: 0;
  font-size: var(--text-sm);
  color: var(--text-secondary);
}

.kpi-strip {
  display: grid;
  gap: var(--space-3);
  grid-template-columns: repeat(2, minmax(0, 1fr));
  min-width: 0;
}

@media (min-width: 680px) {
  .kpi-strip {
    grid-template-columns: repeat(4, minmax(0, 1fr));
  }
}

.kpi-card {
  padding: var(--space-3);
  display: grid;
  gap: 0.2rem;
}

.kpi-label {
  font-family: var(--font-mono);
  font-size: var(--text-2xs);
  color: var(--text-muted);
  letter-spacing: 0.06em;
}

.kpi-value {
  font-size: var(--text-lg);
  font-weight: 700;
  color: var(--text-primary);
}

.strategy-summary {
  margin: 0 0 var(--space-3);
  font-size: var(--text-sm);
  color: var(--text-secondary);
}

.team-grid {
  display: grid;
  gap: var(--space-3);
  grid-template-columns: minmax(0, 1fr);
  margin-bottom: var(--space-4);
  min-width: 0;
}

@media (min-width: 680px) {
  .team-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

.team-card {
  padding: var(--space-3);
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-hairline);
  background: var(--bg-row-alt);
  min-width: 0;
}

.team-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: var(--space-2);
}

.team-drivers {
  font-size: var(--text-xs);
  color: var(--text-muted);
}

.team-metrics {
  margin: 0;
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: var(--space-2);
}

.team-metrics dt {
  font-size: var(--text-2xs);
  color: var(--text-muted);
}

.team-metrics dd {
  margin: 0;
  font-size: var(--text-sm);
  font-weight: 700;
}

.timeline-wrap {
  margin-bottom: var(--space-4);
  overflow-x: auto;
  max-width: 100%;
  min-width: 0;
}

.stint-svg {
  width: 100%;
  min-width: 480px;
  height: auto;
  display: block;
}

.svg-drv-label {
  fill: var(--text-primary);
  font-family: var(--font-mono);
  font-size: 11px;
  font-weight: 700;
}

.svg-team-label,
.svg-axis-label {
  fill: var(--text-muted);
  font-family: var(--font-mono);
  font-size: 10px;
}

.svg-stint-code {
  fill: var(--text-inverse);
  font-family: var(--font-mono);
  font-size: 10px;
  font-weight: 700;
}

.table-wrap {
  overflow-x: auto;
  max-width: 100%;
  min-width: 0;
}

.pit-table {
  width: 100%;
  border-collapse: collapse;
  font-size: var(--text-xs);
}

.pit-table th,
.pit-table td {
  text-align: left;
  padding: var(--space-2);
  border-bottom: 1px solid var(--border-hairline);
}

.pit-table th {
  color: var(--text-muted);
  font-size: var(--text-2xs);
  text-transform: uppercase;
  letter-spacing: 0.05em;
}

.tyre-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  gap: var(--space-2);
}

.tyre-item {
  padding: var(--space-3);
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-hairline);
  background: var(--bg-row-alt);
  display: grid;
  gap: var(--space-2);
}

.tyre-row-top {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: var(--space-2);
}

.tyre-id {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-2);
}

.stint-laps {
  font-size: var(--text-xs);
  color: var(--text-secondary);
}

.deg-badge {
  padding: 0.14rem 0.5rem;
  border-radius: var(--radius-xs);
  font-size: var(--text-2xs);
  font-weight: 700;
}

.deg-ok {
  color: var(--sector-green);
  background: var(--sector-green-bg);
}

.deg-warn {
  color: var(--sector-yellow);
  background: var(--sector-yellow-bg);
}

.deg-muted {
  color: var(--sector-neutral);
  background: var(--sector-neutral-bg);
}

.delta-bar-row {
  display: grid;
  grid-template-columns: 165px 1fr;
  align-items: center;
  gap: var(--space-3);
}

.delta-label {
  font-size: var(--text-xs);
  color: var(--text-secondary);
}

.delta-track {
  height: 6px;
  border-radius: 999px;
  background: var(--bg-elevated-solid);
  overflow: hidden;
}

.delta-fill {
  height: 100%;
  border-radius: 999px;
  transition: width var(--motion-base) var(--ease-telemetry);
}

.fill-clean {
  background: var(--sector-green);
}

.fill-slow {
  background: var(--sector-yellow);
}

.stint-insight-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-2);
}

.stint-insight-text {
  margin: 0;
  font-size: var(--text-xs);
  color: var(--text-secondary);
}

.moment-timeline {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  gap: var(--space-3);
}

.moment-item {
  display: flex;
  gap: var(--space-3);
  padding-left: var(--space-2);
  border-left: 2px solid var(--border-luminous);
}

.moment-rank {
  font-size: var(--text-xs);
  font-weight: 700;
  color: var(--accent-live);
}

.moment-body {
  display: grid;
  gap: 0.25rem;
}

.moment-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-2);
}

.moment-lap {
  padding: 0.08rem 0.4rem;
  border-radius: var(--radius-xs);
  background: var(--bg-elevated);
  border: 1px solid var(--border-strong);
  font-size: var(--text-2xs);
  font-weight: 700;
}

.moment-title {
  font-size: var(--text-sm);
}

.moment-text {
  margin: 0;
  font-size: var(--text-xs);
  color: var(--text-secondary);
}

.caveat-panel {
  border-color: var(--sector-yellow);
  background: var(--sector-yellow-bg);
}

.caveat-heading {
  color: var(--sector-yellow);
}

.clean-list {
  margin: 0;
  padding-left: 1.15rem;
  display: grid;
  gap: var(--space-2);
  font-size: var(--text-sm);
}

.empty-note {
  margin: 0;
  color: var(--text-muted);
  font-size: var(--text-xs);
}

.followup-chip {
  padding: 0.35rem 0.7rem;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-strong);
  background: var(--bg-elevated);
  color: var(--text-primary);
  font-family: var(--font-display);
  font-size: var(--text-xs);
  cursor: pointer;
  text-align: left;
  transition: border-color var(--motion-fast) var(--ease-telemetry);
}

.followup-chip:hover {
  border-color: var(--border-luminous);
}
</style>
