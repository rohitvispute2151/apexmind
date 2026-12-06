<script setup lang="ts">
import { computed, ref } from "vue";
import { useVirtualizer } from "@tanstack/vue-virtual";
import type { ResearchReportResponse, ResearchStatusResponse } from "@/api/schemas";
import { useUiStore } from "@/stores/uiStore";

const props = defineProps<{
  job?: ResearchStatusResponse;
  report?: ResearchReportResponse;
  rawMarkdown?: string;
  isPolling?: boolean;
  isReconnecting?: boolean;
  lastUpdatedAt?: number;
}>();

const uiStore = useUiStore();
const evidenceFilter = ref("");
const virtualRef = ref<HTMLElement | null>(null);
const rawMode = ref<"json" | "markdown">("json");

const hasContent = computed(() =>
  Boolean(
    props.job ||
      props.report ||
      (props.rawMarkdown && props.rawMarkdown.trim().length > 0)
  )
);

const transportLabel = computed(() => {
  if (typeof navigator !== "undefined" && !navigator.onLine) return "OFFLINE";
  if (props.isReconnecting) return "RECONNECTING";
  if (props.isPolling) return "POLLING 2.5s";
  return "STANDBY";
});

const evidenceList = computed(() => {
  const rows = props.report?.report_data.supporting_evidence ?? [];
  const activeEndpoint = uiStore.highlightedEndpoint;
  const search = evidenceFilter.value.trim().toLowerCase();

  return rows.filter((ev) => {
    if (activeEndpoint && ev.source_endpoint !== activeEndpoint) {
      return false;
    }
    if (!search) return true;
    return (
      ev.claim.toLowerCase().includes(search) ||
      ev.source_endpoint.toLowerCase().includes(search) ||
      ev.analyst.toLowerCase().includes(search)
    );
  });
});

const virtualizer = useVirtualizer(
  computed(() => ({
    count: evidenceList.value.length,
    getScrollElement: () => virtualRef.value,
    estimateSize: () => 96,
    overscan: 5,
  }))
);

const virtualRows = computed(() =>
  virtualizer.value.getVirtualItems().map((vRow) => ({
    vRow,
    item: evidenceList.value[vRow.index],
  }))
);

const totalHeight = computed(() => virtualizer.value.getTotalSize());

const formattedRaw = computed(() => {
  if (rawMode.value === "markdown") {
    return (
      props.rawMarkdown ??
      props.report?.markdown_content ??
      "No Markdown report loaded."
    );
  }
  return JSON.stringify(props.report ?? props.job ?? {}, null, 2);
});
</script>

<template>
  <aside
    v-if="hasContent"
    class="inspector-pane"
    :class="{
      'mobile-open': uiStore.mobileInspectorOpen,
      'is-collapsed': uiStore.inspectorCollapsed && !uiStore.mobileInspectorOpen,
    }"
    aria-label="Telemetry and source inspector"
  >
    <template v-if="uiStore.inspectorCollapsed && !uiStore.mobileInspectorOpen">
      <button
        type="button"
        class="collapsed-rail-btn"
        aria-label="Expand telemetry inspector"
        :aria-expanded="false"
        title="Expand inspector"
        @click="uiStore.toggleInspectorCollapsed()"
      >
        <svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true">
          <path
            d="M10.5 3.5 L6 8 L10.5 12.5"
            fill="none"
            stroke="currentColor"
            stroke-width="1.6"
            stroke-linecap="round"
            stroke-linejoin="round"
          />
        </svg>
        <span class="collapsed-rail-label tabular-nums">
          {{ transportLabel }} · SOURCES ({{ evidenceList.length }})
        </span>
      </button>
    </template>

    <template v-else>
      <div class="inspector-head">
        <div class="transport-status tabular-nums" :class="`tr-${transportLabel.toLowerCase().replace(/\s+/g, '-')}`">
          <span>{{ transportLabel }}</span>
          <span v-if="lastUpdatedAt" class="sync-time">
            {{ new Date(lastUpdatedAt).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' }) }}
          </span>
        </div>
        <div class="head-actions">
          <button
            type="button"
            class="inspector-collapse-btn"
            aria-label="Collapse telemetry inspector"
            :aria-expanded="true"
            title="Collapse inspector"
            @click="uiStore.toggleInspectorCollapsed()"
          >
            <svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true">
              <path
                d="M5.5 3.5 L10 8 L5.5 12.5"
                fill="none"
                stroke="currentColor"
                stroke-width="1.6"
                stroke-linecap="round"
                stroke-linejoin="round"
              />
            </svg>
          </button>
          <button
            type="button"
            class="inspector-close"
            aria-label="Close inspector"
            @click="uiStore.mobileInspectorOpen = false"
          >
            ×
          </button>
        </div>
      </div>

      <div class="tab-bar" role="tablist">
        <button
          type="button"
          role="tab"
          class="tab-btn"
          :aria-selected="uiStore.inspectorTab === 'evidence'"
          @click="uiStore.inspectorTab = 'evidence'"
        >
          Sources ({{ evidenceList.length }})
        </button>
        <button
          type="button"
          role="tab"
          class="tab-btn"
          :aria-selected="uiStore.inspectorTab === 'telemetry'"
          @click="uiStore.inspectorTab = 'telemetry'"
        >
          Telemetry
        </button>
        <button
          type="button"
          role="tab"
          class="tab-btn"
          :aria-selected="uiStore.inspectorTab === 'raw'"
          @click="uiStore.inspectorTab = 'raw'"
        >
          Raw
        </button>
      </div>

      <!-- Tab 1: Virtualized Evidence & Sources -->
      <div v-if="uiStore.inspectorTab === 'evidence'" class="inspector-body">
        <div class="filter-row">
          <label for="inspector-ev-search" class="sr-only">Filter sources</label>
          <input
            id="inspector-ev-search"
            v-model="evidenceFilter"
            type="search"
            class="insp-input"
            placeholder="Filter evidence claims..."
          />
          <button
            v-if="uiStore.highlightedEndpoint"
            type="button"
            class="clear-chip tabular-nums"
            @click="uiStore.highlightedEndpoint = null"
          >
            {{ uiStore.highlightedEndpoint }} ×
          </button>
        </div>

        <p v-if="evidenceList.length === 0" class="insp-empty">
          Verified evidence claims will appear here once the research report completes.
        </p>

        <div
          v-else
          ref="virtualRef"
          class="virtual-box"
          tabindex="0"
          role="region"
          aria-label="Evidence source list"
        >
          <div class="virtual-inner" :style="{ height: `${totalHeight}px` }">
            <div
              v-for="{ vRow, item } in virtualRows"
              :key="String(vRow.key)"
              class="ev-card"
              :style="{
                transform: `translateY(${vRow.start}px)`,
                height: `${vRow.size}px`,
              }"
            >
              <template v-if="item">
                <div class="ev-card-top tabular-nums">
                  <span class="ev-ep">{{ item.source_name }}:{{ item.source_endpoint }}</span>
                  <span class="ev-conf">{{ (item.confidence * 100).toFixed(0) }}%</span>
                </div>
                <p class="ev-claim">{{ item.claim }}</p>
                <div class="ev-ref tabular-nums">{{ item.analyst }} · {{ item.verification_status }}</div>
              </template>
            </div>
          </div>
        </div>
      </div>

      <!-- Tab 2: Job Telemetry -->
      <div v-else-if="uiStore.inspectorTab === 'telemetry'" class="inspector-body">
        <p v-if="!job" class="insp-empty">Select or dispatch a job to inspect live telemetry.</p>
        <dl v-else class="tel-list tabular-nums">
          <div class="tel-row"><dt>Job ID</dt><dd>{{ job.job_id }}</dd></div>
          <div class="tel-row"><dt>Thread ID</dt><dd>{{ job.thread_id }}</dd></div>
          <div class="tel-row"><dt>Status</dt><dd>{{ job.status }}</dd></div>
          <div class="tel-row"><dt>Progress</dt><dd>{{ job.progress }}%</dd></div>
          <div class="tel-row"><dt>Season</dt><dd>{{ job.season ?? "—" }}</dd></div>
          <div class="tel-row"><dt>Grand Prix</dt><dd>{{ job.grand_prix ?? "—" }}</dd></div>
          <div class="tel-row"><dt>Retries</dt><dd>{{ job.retry_count }}</dd></div>
          <div class="tel-row"><dt>Updated</dt><dd>{{ new Date(job.updated_at).toLocaleString() }}</dd></div>
        </dl>
      </div>

      <!-- Tab 3: Raw JSON / Markdown -->
      <div v-else class="inspector-body">
        <div class="raw-toggle">
          <button
            type="button"
            class="clear-chip"
            :class="{ active: rawMode === 'json' }"
            @click="rawMode = 'json'"
          >
            JSON
          </button>
          <button
            type="button"
            class="clear-chip"
            :class="{ active: rawMode === 'markdown' }"
            @click="rawMode = 'markdown'"
          >
            Markdown
          </button>
        </div>
        <pre class="raw-pre tabular-nums">{{ formattedRaw }}</pre>
      </div>
    </template>
  </aside>
</template>

<style scoped>
.inspector-pane {
  display: none;
  flex-direction: column;
  border-left: 1px solid var(--border-hairline);
  background: var(--bg-surface);
  min-height: 0;
}

.inspector-pane.mobile-open {
  display: flex;
  position: fixed;
  inset: auto 0 0 0;
  height: 68vh;
  z-index: 65;
  background: var(--bg-surface-solid);
  border-top: 2px solid var(--border-luminous);
  border-left: 0;
  border-radius: var(--radius-lg) var(--radius-lg) 0 0;
  box-shadow: var(--shadow-panel);
}

@media (min-width: 1024px) {
  .inspector-pane {
    display: flex;
    position: static;
    height: auto;
    width: 340px;
    transition: width var(--motion-base) var(--ease-telemetry);
  }

  .inspector-pane.is-collapsed {
    width: 44px;
  }
}

.collapsed-rail-btn {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: var(--space-3);
  width: 100%;
  height: 100%;
  padding: var(--space-3) var(--space-1);
  border: 0;
  background: transparent;
  color: var(--text-muted);
  cursor: pointer;
}

.collapsed-rail-btn:hover {
  color: var(--accent-live);
  background: var(--bg-row-alt);
}

.collapsed-rail-label {
  writing-mode: vertical-rl;
  transform: rotate(180deg);
  font-size: var(--text-2xs);
  font-weight: 700;
  letter-spacing: 0.08em;
  white-space: nowrap;
}

.head-actions {
  display: flex;
  align-items: center;
  gap: var(--space-1);
}

.inspector-collapse-btn {
  display: none;
  align-items: center;
  justify-content: center;
  width: 26px;
  height: 26px;
  border-radius: var(--radius-xs);
  border: 1px solid var(--border-strong);
  background: var(--bg-elevated);
  color: var(--text-secondary);
  cursor: pointer;
}

.inspector-collapse-btn:hover {
  color: var(--accent-live);
  border-color: var(--border-luminous);
}

@media (min-width: 1024px) {
  .inspector-collapse-btn {
    display: inline-flex;
  }
}

.inspector-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: var(--space-3) var(--space-4);
  border-bottom: 1px solid var(--border-hairline);
}

.transport-status {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  font-size: var(--text-2xs);
  font-weight: 700;
  color: var(--text-muted);
}

.tr-polling-2\.5s {
  color: var(--accent-live);
}

.tr-reconnecting {
  color: var(--sector-yellow);
}

.tr-offline {
  color: var(--sector-red);
}

.sync-time {
  color: var(--text-muted);
  font-weight: 400;
}

.inspector-close {
  border: 0;
  background: transparent;
  color: var(--text-secondary);
  font-size: 1.25rem;
  cursor: pointer;
}

@media (min-width: 1024px) {
  .inspector-close {
    display: none;
  }
}

.tab-bar {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  border-bottom: 1px solid var(--border-hairline);
}

.tab-btn {
  padding: var(--space-2);
  border: 0;
  border-bottom: 2px solid transparent;
  background: transparent;
  color: var(--text-muted);
  font-family: var(--font-display);
  font-size: var(--text-xs);
  font-weight: 600;
  cursor: pointer;
}

.tab-btn[aria-selected="true"] {
  color: var(--accent-live);
  border-bottom-color: var(--accent-live);
}

.inspector-body {
  padding: var(--space-3);
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
  overflow-y: auto;
}

.filter-row {
  display: grid;
  gap: var(--space-2);
}

.insp-input {
  width: 100%;
  padding: 0.38rem 0.6rem;
  border-radius: var(--radius-xs);
  border: 1px solid var(--border-strong);
  background: var(--bg-canvas);
  color: var(--text-primary);
  font-size: var(--text-xs);
}

.clear-chip {
  justify-self: start;
  padding: 0.2rem 0.5rem;
  border-radius: var(--radius-xs);
  border: 1px solid var(--border-strong);
  background: var(--bg-elevated);
  color: var(--text-secondary);
  font-size: var(--text-2xs);
  cursor: pointer;
}

.clear-chip.active {
  border-color: var(--accent-live);
  color: var(--accent-live);
}

.insp-empty {
  margin: 0;
  font-size: var(--text-xs);
  color: var(--text-muted);
}

.virtual-box {
  flex: 1;
  min-height: 260px;
  overflow-y: auto;
}

.virtual-inner {
  position: relative;
  width: 100%;
}

.ev-card {
  position: absolute;
  top: 0;
  left: 0;
  width: 100%;
  padding: var(--space-2);
  border-bottom: 1px solid var(--border-hairline);
  display: flex;
  flex-direction: column;
  justify-content: center;
  gap: 0.2rem;
}

.ev-card-top {
  display: flex;
  justify-content: space-between;
  font-size: var(--text-2xs);
}

.ev-ep {
  color: var(--accent-live);
  font-weight: 700;
}

.ev-conf {
  color: var(--sector-purple);
  font-weight: 700;
}

.ev-claim {
  margin: 0;
  font-size: var(--text-xs);
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.ev-ref {
  font-size: var(--text-2xs);
  color: var(--text-muted);
}

.tel-list {
  margin: 0;
  display: grid;
  gap: var(--space-2);
}

.tel-row {
  padding-bottom: var(--space-2);
  border-bottom: 1px solid var(--border-hairline);
}

.tel-row dt {
  font-size: var(--text-2xs);
  color: var(--text-muted);
  text-transform: uppercase;
}

.tel-row dd {
  margin: 0.15rem 0 0;
  font-size: var(--text-xs);
  word-break: break-all;
}

.raw-toggle {
  display: flex;
  gap: var(--space-2);
}

.raw-pre {
  margin: 0;
  flex: 1;
  overflow: auto;
  padding: var(--space-2);
  border-radius: var(--radius-xs);
  background: var(--bg-canvas);
  border: 1px solid var(--border-hairline);
  font-size: var(--text-2xs);
  white-space: pre-wrap;
  word-break: break-word;
}
</style>
