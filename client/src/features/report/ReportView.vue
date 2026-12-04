<script setup lang="ts">
import { computed, ref } from "vue";
import { RouterLink } from "vue-router";
import { useVirtualizer } from "@tanstack/vue-virtual";
import DataStateShell from "@/components/DataStateShell.vue";
import TyreBadge from "@/components/TyreBadge.vue";
import { toDisplayError } from "@/api/client";
import {
  useJobReportMarkdownQuery,
  useJobReportQuery,
} from "@/queries/researchQueries";

const props = defineProps<{
  jobId: string;
}>();

const reportQuery = useJobReportQuery(() => props.jobId);
const showRawMarkdown = ref(false);
const markdownQuery = useJobReportMarkdownQuery(
  () => props.jobId,
  () => showRawMarkdown.value
);

const evidenceSearch = ref("");
const analystFilter = ref<string>("all");
const virtualContainerRef = ref<HTMLElement | null>(null);

const report = computed(() => reportQuery.data.value);
const reportData = computed(() => report.value?.report_data);

function splitLines(text: string | undefined | null): string[] {
  if (!text) return [];
  if (text.includes("\n")) {
    return text
      .split("\n")
      .map((l) => l.trim())
      .filter(Boolean);
  }
  return [text.trim()].filter(Boolean);
}

function extractCompound(line: string): string | null {
  const match = /\b(SOFT|MEDIUM|HARD|INTERMEDIATE|WET)\b/i.exec(line);
  return match?.[1]?.toUpperCase() ?? null;
}

const filteredEvidence = computed(() => {
  const rows = reportData.value?.supporting_evidence ?? [];
  const q = evidenceSearch.value.trim().toLowerCase();
  return rows.filter((ev) => {
    if (analystFilter.value !== "all" && ev.analyst !== analystFilter.value) {
      return false;
    }
    if (!q) return true;
    return (
      ev.claim.toLowerCase().includes(q) ||
      ev.source_endpoint.toLowerCase().includes(q)
    );
  });
});

const rowVirtualizer = useVirtualizer(
  computed(() => ({
    count: filteredEvidence.value.length,
    getScrollElement: () => virtualContainerRef.value,
    estimateSize: () => 84,
    overscan: 6,
  }))
);

const virtualRowItems = computed(() =>
  rowVirtualizer.value.getVirtualItems().map((vRow) => ({
    vRow,
    item: filteredEvidence.value[vRow.index],
  }))
);
const totalVirtualHeight = computed(() => rowVirtualizer.value.getTotalSize());
</script>

<template>
  <div class="report-page">
    <div class="breadcrumb-row">
      <RouterLink :to="{ name: 'job-telemetry', params: { jobId } }">
        ← Job Telemetry
      </RouterLink>
      <button
        type="button"
        class="btn btn-compact"
        @click="showRawMarkdown = !showRawMarkdown"
      >
        {{ showRawMarkdown ? "Show Structured Dossier" : "View Raw Markdown" }}
      </button>
    </div>

    <DataStateShell
      :is-loading="reportQuery.isLoading.value"
      :is-error="reportQuery.isError.value"
      :is-empty="!reportQuery.isLoading.value && !reportQuery.isError.value && !report"
      :is-stale="reportQuery.isStale.value"
      :is-fetching="reportQuery.isFetching.value"
      :error-message="toDisplayError(reportQuery.error.value)"
      :data-updated-at="reportQuery.dataUpdatedAt.value"
      empty-title="Report unavailable"
      empty-message="No report payload was returned for this job."
      @retry="() => reportQuery.refetch()"
    >
      <div v-if="report && reportData" class="dossier-stack">
        <!-- Raw Markdown View -->
        <section v-if="showRawMarkdown" class="card" aria-label="Raw Markdown report">
          <h1 class="report-title">{{ report.title }} (Markdown)</h1>
          <p v-if="markdownQuery.isLoading.value">Loading Markdown...</p>
          <p v-else-if="markdownQuery.isError.value" role="alert">
            {{ toDisplayError(markdownQuery.error.value) }}
          </p>
          <pre v-else class="markdown-pre">{{ markdownQuery.data.value ?? report.markdown_content }}</pre>
        </section>

        <!-- Structured F1 Dossier -->
        <template v-else>
          <header class="card hero-card">
            <span class="kicker">VERIFIED STRATEGY DEBRIEF // {{ reportData.supporting_evidence.length }} CLAIMS</span>
            <h1 class="report-title">{{ report.title }}</h1>
            <p class="exec-summary">{{ reportData.executive_summary }}</p>
          </header>

          <div class="two-col">
            <section class="card" aria-labelledby="race-context-h">
              <h2 id="race-context-h" class="section-title">Race Context</h2>
              <ul class="bullet-list">
                <li v-for="(line, i) in splitLines(reportData.race_context)" :key="i">
                  {{ line }}
                </li>
              </ul>
            </section>

            <section class="card" aria-labelledby="strategy-h">
              <h2 id="strategy-h" class="section-title">Team Strategy Comparison</h2>
              <ul class="bullet-list">
                <li
                  v-for="(line, i) in splitLines(reportData.team_strategy_comparison)"
                  :key="i"
                >
                  {{ line }}
                </li>
              </ul>
            </section>
          </div>

          <section class="card" aria-labelledby="tyre-h">
            <h2 id="tyre-h" class="section-title">Tyre &amp; Stint Analysis</h2>
            <ul class="stint-list">
              <li
                v-for="(line, i) in splitLines(reportData.tyre_and_stint_analysis)"
                :key="i"
                class="stint-row"
              >
                <TyreBadge
                  v-if="extractCompound(line)"
                  :compound="extractCompound(line) ?? ''"
                />
                <span class="tabular-nums">{{ line }}</span>
              </li>
            </ul>
          </section>

          <div class="two-col">
            <section class="card" aria-labelledby="moments-h">
              <h2 id="moments-h" class="section-title">Decisive Strategic Moments</h2>
              <p v-if="!reportData.decisive_strategic_moments.length" class="muted">
                No decisive race-control moments recorded.
              </p>
              <ul v-else class="bullet-list tabular-nums">
                <li
                  v-for="(moment, i) in reportData.decisive_strategic_moments"
                  :key="i"
                >
                  {{ moment }}
                </li>
              </ul>
            </section>

            <section class="card" aria-labelledby="limits-h">
              <h2 id="limits-h" class="section-title">Limitations &amp; Uncertainties</h2>
              <p v-if="!reportData.limitations_and_uncertainties.length" class="muted">
                None reported. All emitted claims passed deterministic verification.
              </p>
              <ul v-else class="bullet-list">
                <li
                  v-for="(lim, i) in reportData.limitations_and_uncertainties"
                  :key="i"
                >
                  {{ lim }}
                </li>
              </ul>
            </section>
          </div>

          <!-- Virtualized Supporting Evidence Table -->
          <section class="card" aria-labelledby="evidence-h">
            <div class="evidence-header">
              <div>
                <h2 id="evidence-h" class="section-title">
                  Supporting Evidence ({{ filteredEvidence.length }})
                </h2>
              </div>
              <div class="evidence-controls">
                <label class="sr-only" for="ev-search">Filter claims</label>
                <input
                  id="ev-search"
                  v-model="evidenceSearch"
                  type="search"
                  class="input-compact"
                  placeholder="Filter claims or endpoint..."
                />
                <label class="sr-only" for="ev-analyst">Filter by analyst</label>
                <select id="ev-analyst" v-model="analystFilter" class="input-compact">
                  <option value="all">All Analysts</option>
                  <option value="race_researcher">Race Researcher</option>
                  <option value="strategy_analyst">Strategy Analyst</option>
                  <option value="tyre_analyst">Tyre Analyst</option>
                </select>
              </div>
            </div>

            <div
              ref="virtualContainerRef"
              class="virtual-viewport"
              role="region"
              aria-label="Virtualized evidence table"
              tabindex="0"
            >
              <div
                class="virtual-inner"
                :style="{ height: `${totalVirtualHeight}px` }"
              >
                <div
                  v-for="{ vRow, item } in virtualRowItems"
                  :key="String(vRow.key)"
                  class="evidence-row"
                  :style="{
                    transform: `translateY(${vRow.start}px)`,
                    height: `${vRow.size}px`,
                  }"
                >
                  <template v-if="item">
                    <div class="ev-top">
                      <span class="ev-endpoint tabular-nums">
                        {{ item.source_name }}:{{ item.source_endpoint }}
                      </span>
                      <span class="ev-meta tabular-nums">
                        <span>{{ item.analyst }}</span>
                        <span>
                          conf {{ (item.confidence * 100).toFixed(0) }}%
                        </span>
                        <span class="ev-status">
                          ✓ {{ item.verification_status.toUpperCase() }}
                        </span>
                      </span>
                    </div>
                    <p class="ev-claim">{{ item.claim }}</p>
                  </template>
                </div>
              </div>
            </div>
          </section>
        </template>
      </div>
    </DataStateShell>
  </div>
</template>

<style scoped>
.report-page {
  display: grid;
  gap: var(--space-4);
}

.breadcrumb-row {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: var(--space-2);
}

.btn-compact {
  min-height: 32px;
  font-size: var(--text-xs);
}

.dossier-stack {
  display: grid;
  gap: var(--space-4);
}

.hero-card {
  border-left: 4px solid var(--accent-primary);
}

.kicker {
  display: block;
  font-family: var(--font-mono);
  font-size: var(--text-xs);
  color: var(--accent-secondary);
  margin-bottom: var(--space-1);
}

.report-title {
  margin: 0 0 var(--space-2);
  font-size: var(--text-2xl);
}

.exec-summary {
  margin: 0;
  color: var(--text-secondary);
}

.two-col {
  display: grid;
  gap: var(--space-4);
  grid-template-columns: 1fr;
}

@media (min-width: 860px) {
  .two-col {
    grid-template-columns: 1fr 1fr;
  }
}

.section-title {
  margin: 0 0 var(--space-3);
  font-size: var(--text-lg);
}

.bullet-list {
  margin: 0;
  padding-left: 1.25rem;
  display: grid;
  gap: var(--space-2);
  font-size: var(--text-sm);
}

.stint-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  gap: var(--space-2);
}

.stint-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-2);
  padding: var(--space-2) var(--space-3);
  border-radius: var(--radius-md);
  background: var(--bg-row-alt);
  border: 1px solid var(--border-subtle);
  font-size: var(--text-sm);
}

.muted {
  margin: 0;
  color: var(--text-muted);
  font-size: var(--text-sm);
}

.evidence-header {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: var(--space-3);
  margin-bottom: var(--space-3);
}

.evidence-controls {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}

.input-compact {
  padding: 0.35rem 0.6rem;
  border-radius: var(--radius-md);
  border: 1px solid var(--border-strong);
  background: var(--bg-canvas);
  color: var(--text-primary);
  font-size: var(--text-xs);
}

.virtual-viewport {
  height: 360px;
  overflow-y: auto;
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-md);
  background: var(--bg-canvas);
}

.virtual-inner {
  position: relative;
  width: 100%;
}

.evidence-row {
  position: absolute;
  top: 0;
  left: 0;
  width: 100%;
  padding: var(--space-2) var(--space-3);
  border-bottom: 1px solid var(--border-subtle);
  display: flex;
  flex-direction: column;
  justify-content: center;
  gap: 0.25rem;
}

.ev-top {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: var(--space-2);
  font-size: var(--text-xs);
}

.ev-endpoint {
  color: var(--accent-secondary);
  font-weight: 700;
}

.ev-meta {
  display: flex;
  gap: var(--space-3);
  color: var(--text-muted);
}

.ev-status {
  color: var(--status-green);
  font-weight: 700;
}

.ev-claim {
  margin: 0;
  font-size: var(--text-sm);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.markdown-pre {
  white-space: pre-wrap;
  word-break: break-word;
  font-family: var(--font-mono);
  font-size: var(--text-xs);
  background: var(--bg-canvas);
  padding: var(--space-4);
  border-radius: var(--radius-md);
  border: 1px solid var(--border-subtle);
  overflow-x: auto;
}
</style>
