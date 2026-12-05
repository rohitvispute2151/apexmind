<script setup lang="ts">
import { computed, nextTick, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { formatUserError } from "@/api/client";
import type { ResearchReportResponse, VisualReport } from "@/api/schemas";
import TyreBadge from "@/components/TyreBadge.vue";
import VisualReportView from "@/components/VisualReportView.vue";
import { useUiStore } from "@/stores/uiStore";

const props = defineProps<{
  report: ResearchReportResponse;
}>();

const uiStore = useUiStore();
const route = useRoute();
const router = useRouter();
const data = computed(() => props.report.report_data);

const visualReport = computed<VisualReport | null>(
  () => props.report.visual_report ?? props.report.report_data.visual_report ?? null
);

const isVisualReady = computed(
  () => visualReport.value?.status === "ready" && Boolean(visualReport.value?.narrative)
);

const fallbackBannerText = computed(() =>
  formatUserError(
    visualReport.value?.fallback_reason,
    "Visual briefing unavailable; showing verified dossier."
  )
);

const requestedMode = computed<"visual" | "dossier">(() => {
  const qView = route?.query?.view;
  if (qView === "dossier") return "dossier";
  if (qView === "visual" && isVisualReady.value) return "visual";
  return isVisualReady.value ? "visual" : "dossier";
});

const activeMode = ref<"visual" | "dossier">(requestedMode.value);
const activeEvidenceIdx = ref<number | null>(null);

watch(
  [requestedMode, isVisualReady],
  ([nextReq, ready]) => {
    activeMode.value = ready ? nextReq : "dossier";
  },
  { immediate: true }
);

function setViewMode(mode: "visual" | "dossier"): void {
  activeMode.value = mode;
  if (router && route) {
    void router.replace({
      query: { ...route.query, view: mode },
    });
  }
}

async function openEvidenceAccordion(evidenceId: number): Promise<void> {
  activeEvidenceIdx.value = evidenceId;
  await nextTick();
  if (typeof document === "undefined") return;
  const el = document.getElementById(`evidence-item-${evidenceId}`);
  if (el && "open" in el) {
    (el as HTMLElement & { open: boolean }).open = true;
    if (typeof el.scrollIntoView === "function") {
      el.scrollIntoView({ behavior: "smooth", block: "center" });
    }
  }
}

function handlePrefillQuestion(question: string): void {
  uiStore.prefillComposerQuery(question);
  if (typeof document !== "undefined") {
    const input = document.getElementById("composer-prompt");
    if (input) {
      if (typeof input.scrollIntoView === "function") {
        input.scrollIntoView({ behavior: "smooth", block: "center" });
      }
      if (input instanceof HTMLElement) {
        input.focus();
      }
      return;
    }
  }
  if (router) {
    void router.push({ name: "dispatch" });
  }
}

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

const sourceEndpoints = computed(() => {
  const counts: Record<string, number> = {};
  for (const ev of data.value.supporting_evidence) {
    counts[ev.source_endpoint] = (counts[ev.source_endpoint] ?? 0) + 1;
  }
  return Object.entries(counts).map(([endpoint, count]) => ({ endpoint, count }));
});
</script>

<template>
  <div class="report-shell">
    <!-- View Mode Toggle / Quiet Fallback Banner -->
    <div v-if="isVisualReady" class="view-toggle-bar" role="group" aria-label="Report view mode">
      <button
        type="button"
        class="toggle-tab"
        :class="{ active: activeMode === 'visual' }"
        :aria-pressed="activeMode === 'visual'"
        @click="setViewMode('visual')"
      >
        Visual report
      </button>
      <button
        type="button"
        class="toggle-tab"
        :class="{ active: activeMode === 'dossier' }"
        :aria-pressed="activeMode === 'dossier'"
        @click="setViewMode('dossier')"
      >
        Full data
      </button>
    </div>

    <div
      v-else-if="visualReport?.status === 'fallback'"
      class="quiet-banner tabular-nums"
      role="status"
    >
      {{ fallbackBannerText }}
    </div>

    <div v-else class="quiet-banner tabular-nums" role="status">
      Standard dossier view (no visual summary generated for this job).
    </div>

    <!-- Visual Report View -->
    <VisualReportView
      v-if="isVisualReady && activeMode === 'visual' && visualReport"
      :report="report"
      :visual-report="visualReport"
      @open-evidence="openEvidenceAccordion"
      @prefill-question="handlePrefillQuestion"
    />

    <!-- Existing Full Dossier View -->
    <article v-else class="dossier" aria-labelledby="dossier-title">
      <header class="dossier-hero">
        <div class="hero-meta">
          <span class="verified-pill tabular-nums">
            PURPLE SECTOR // {{ data.supporting_evidence.length }} VERIFIED CLAIMS
          </span>
        </div>
        <h1 id="dossier-title" class="dossier-title">{{ report.title }}</h1>
        <p class="dossier-summary">{{ data.executive_summary }}</p>

        <!-- Inline Source Citation Chips -->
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

      <div class="dossier-grid">
        <section class="hud-panel section-block" aria-labelledby="ctx-h">
          <h2 id="ctx-h" class="section-heading">Race Context</h2>
          <ul class="clean-list">
            <li v-for="(line, i) in splitLines(data.race_context)" :key="i">
              {{ line }}
            </li>
          </ul>
        </section>

        <section class="hud-panel section-block" aria-labelledby="strat-h">
          <h2 id="strat-h" class="section-heading">Team Strategy Comparison</h2>
          <ul class="clean-list">
            <li v-for="(line, i) in splitLines(data.team_strategy_comparison)" :key="i">
              {{ line }}
            </li>
          </ul>
        </section>
      </div>

      <section class="hud-panel section-block" aria-labelledby="tyre-h">
        <h2 id="tyre-h" class="section-heading">Tyre &amp; Stint Degradation</h2>
        <ul class="stint-rows">
          <li
            v-for="(line, i) in splitLines(data.tyre_and_stint_analysis)"
            :key="i"
            class="stint-row"
          >
            <TyreBadge
              v-if="extractCompound(line)"
              :compound="extractCompound(line) ?? ''"
            />
            <span class="tabular-nums stint-text">{{ line }}</span>
          </li>
        </ul>
      </section>

      <div class="dossier-grid">
        <section class="hud-panel section-block" aria-labelledby="moments-h">
          <h2 id="moments-h" class="section-heading">Decisive Moments</h2>
          <p v-if="!data.decisive_strategic_moments.length" class="empty-note">
            No race-control inflection points recorded.
          </p>
          <ul v-else class="clean-list tabular-nums">
            <li v-for="(m, i) in data.decisive_strategic_moments" :key="i">{{ m }}</li>
          </ul>
        </section>

        <section class="hud-panel section-block" aria-labelledby="limits-h">
          <h2 id="limits-h" class="section-heading">Limitations &amp; Caveats</h2>
          <p v-if="!data.limitations_and_uncertainties.length" class="empty-note">
            All emitted claims passed deterministic verification against retrieved OpenF1 records.
          </p>
          <ul v-else class="clean-list">
            <li v-for="(lim, i) in data.limitations_and_uncertainties" :key="i">{{ lim }}</li>
          </ul>
        </section>
      </div>
    </article>

    <!-- Shared Expandable Claim Evidence Accordion (accessible from both Visual & Dossier views) -->
    <!-- <section class="hud-panel section-block shared-evidence" aria-labelledby="expand-ev-h">
      <h2 id="expand-ev-h" class="section-heading">Expandable Claim Evidence</h2>
      <div class="evidence-accordions">
        <details
          v-for="(ev, idx) in data.supporting_evidence"
          :id="`evidence-item-${idx}`"
          :key="idx"
          class="ev-details"
          :class="{ 'ev-highlighted': activeEvidenceIdx === idx }"
          :open="activeEvidenceIdx === idx || undefined"
        >
          <summary class="ev-summary">
            <span class="ev-sum-id tabular-nums">#{{ idx }}</span>
            <span class="ev-sum-ep tabular-nums">{{ ev.source_endpoint }}</span>
            <span>{{ ev.claim }}</span>
          </summary>
          <pre class="ev-json tabular-nums">{{ JSON.stringify(ev.supporting_data, null, 2) }}</pre>
        </details>
      </div>
    </section> -->
  </div>
</template>

<style scoped>
.report-shell {
  display: grid;
  gap: var(--space-4);
  min-width: 0;
  max-width: 100%;
}

.view-toggle-bar {
  display: inline-flex;
  gap: 0.25rem;
  padding: 0.25rem;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-strong);
  background: var(--bg-surface);
  justify-self: start;
}

.toggle-tab {
  padding: 0.3rem 0.75rem;
  border: 0;
  border-radius: var(--radius-xs);
  background: transparent;
  color: var(--text-secondary);
  font-family: var(--font-display);
  font-size: var(--text-xs);
  font-weight: 700;
  cursor: pointer;
}

.toggle-tab.active {
  background: var(--accent-live);
  color: var(--text-inverse);
}

.quiet-banner {
  padding: var(--space-2) var(--space-3);
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-hairline);
  background: var(--bg-row-alt);
  color: var(--text-muted);
  font-size: var(--text-xs);
  overflow-wrap: anywhere;
}

.ev-highlighted {
  border-color: var(--border-luminous);
  box-shadow: var(--accent-live-glow);
}

.ev-sum-id {
  color: var(--text-muted);
}

.dossier {
  display: grid;
  gap: var(--space-4);
  min-width: 0;
}

.dossier-hero {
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

.dossier-title {
  margin: 0 0 var(--space-2);
  font-size: var(--text-2xl);
  line-height: 1.2;
}

.dossier-summary {
  margin: 0 0 var(--space-4);
  color: var(--text-secondary);
  font-size: var(--text-sm);
}

.citation-strip {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}

.citation-chip {
  padding: 0.22rem 0.55rem;
  border-radius: var(--radius-xs);
  border: 1px solid var(--border-luminous);
  background: var(--accent-live-bg);
  color: var(--accent-live);
  font-size: var(--text-2xs);
  font-weight: 700;
  cursor: pointer;
}

.dossier-grid {
  display: grid;
  gap: var(--space-4);
  grid-template-columns: minmax(0, 1fr);
  min-width: 0;
}

@media (min-width: 780px) {
  .dossier-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

.section-block {
  padding: var(--space-4);
  min-width: 0;
}

.section-heading {
  margin: 0 0 var(--space-3);
  font-size: var(--text-sm);
  text-transform: uppercase;
  letter-spacing: 0.06em;
  color: var(--text-muted);
}

.clean-list {
  margin: 0;
  padding-left: 1.15rem;
  display: grid;
  gap: var(--space-2);
  font-size: var(--text-sm);
  overflow-wrap: anywhere;
}

.stint-rows {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  gap: var(--space-2);
  min-width: 0;
}

.stint-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-2);
  padding: var(--space-2);
  border-radius: var(--radius-sm);
  background: var(--bg-row-alt);
  border: 1px solid var(--border-hairline);
  min-width: 0;
}

.stint-text {
  font-size: var(--text-xs);
  overflow-wrap: anywhere;
}

.empty-note {
  margin: 0;
  color: var(--text-muted);
  font-size: var(--text-xs);
}

.evidence-accordions {
  display: grid;
  gap: var(--space-2);
}

.ev-details {
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  background: var(--bg-row-alt);
  padding: var(--space-2) var(--space-3);
}

.ev-summary {
  cursor: pointer;
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
  font-size: var(--text-xs);
  font-weight: 600;
}

.ev-sum-ep {
  color: var(--accent-live);
}

.ev-json {
  margin: var(--space-2) 0 0;
  padding: var(--space-2);
  border-radius: var(--radius-xs);
  background: var(--bg-canvas);
  font-size: var(--text-2xs);
  overflow-x: auto;
}
</style>
