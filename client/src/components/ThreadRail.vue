<script setup lang="ts">
import { computed, ref } from "vue";
import { RouterLink, useRouter } from "vue-router";
import type { JobStatus } from "@/api/schemas";
import { useThreadHistoryQuery } from "@/queries/researchQueries";
import { useUiStore, type TrackedJobEntry } from "@/stores/uiStore";

const props = defineProps<{
  threadId?: string | null;
  activeJobId?: string | null;
}>();

const router = useRouter();
const uiStore = useUiStore();
const selectedStatus = ref<JobStatus | "">("");
const limit = ref(10);
const offset = ref(0);

const historyQuery = useThreadHistoryQuery(
  () => props.threadId ?? "",
  () => ({
    status: selectedStatus.value || null,
    limit: limit.value,
    offset: offset.value,
  })
);

const history = computed(() => historyQuery.data.value);
const jobs = computed(() => history.value?.jobs ?? []);
const total = computed(() => history.value?.total ?? 0);

interface RunGroupItem {
  jobId: string;
  query: string;
  status?: JobStatus;
  createdAt?: string | null;
  delta: string;
}

function formatDelta(startedAt?: string | null, completedAt?: string | null): string {
  if (!startedAt || !completedAt) return "";
  const ms = Date.parse(completedAt) - Date.parse(startedAt);
  if (Number.isNaN(ms) || ms < 0) return "";
  return `+${(ms / 1000).toFixed(1)}s`;
}

function isTodayDate(iso?: string | null): boolean {
  if (!iso) return true;
  const parsed = new Date(iso);
  if (Number.isNaN(parsed.getTime())) return true;
  const now = new Date();
  return (
    parsed.getFullYear() === now.getFullYear() &&
    parsed.getMonth() === now.getMonth() &&
    parsed.getDate() === now.getDate()
  );
}

function groupRuns(items: RunGroupItem[]): Array<{ label: "Today" | "Earlier"; items: RunGroupItem[] }> {
  const today: RunGroupItem[] = [];
  const earlier: RunGroupItem[] = [];
  for (const item of items) {
    if (isTodayDate(item.createdAt)) {
      today.push(item);
    } else {
      earlier.push(item);
    }
  }
  const groups: Array<{ label: "Today" | "Earlier"; items: RunGroupItem[] }> = [];
  if (today.length > 0) groups.push({ label: "Today", items: today });
  if (earlier.length > 0) groups.push({ label: "Earlier", items: earlier });
  return groups;
}

const groupedThreadRuns = computed(() =>
  groupRuns(
    jobs.value.map((j) => ({
      jobId: j.job_id,
      query: j.query,
      status: j.status,
      createdAt: j.created_at,
      delta: formatDelta(j.started_at, j.completed_at),
    }))
  )
);

const groupedRecentRuns = computed(() =>
  groupRuns(
    uiStore.recentJobs.map((entry: TrackedJobEntry) => ({
      jobId: entry.jobId,
      query: entry.query,
      status: entry.status,
      createdAt: entry.createdAt,
      delta: entry.jobId.slice(0, 6),
    }))
  )
);

function statusDotMeta(status?: JobStatus): { cls: string; label: string } {
  switch (status) {
    case "completed":
      return { cls: "dot-green", label: "Completed" };
    case "running":
      return { cls: "dot-live", label: "Running" };
    case "waiting_for_approval":
      return { cls: "dot-yellow", label: "Approval needed" };
    case "failed":
    case "cancelled":
      return { cls: "dot-red", label: status === "failed" ? "Failed" : "Cancelled" };
    default:
      return { cls: "dot-neutral", label: "Queued" };
  }
}

async function startNewResearch(): Promise<void> {
  uiStore.activeThreadId = null;
  uiStore.mobileRailOpen = false;
  await router.push({ name: "dispatch" });
  if (typeof document !== "undefined") {
    document.getElementById("composer-prompt")?.focus();
  }
}
</script>

<template>
  <div
    v-if="uiStore.mobileRailOpen"
    class="rail-backdrop"
    aria-hidden="true"
    @click="uiStore.mobileRailOpen = false"
  />

  <aside
    class="thread-rail"
    :class="{
      'mobile-open': uiStore.mobileRailOpen,
      'is-collapsed': uiStore.railCollapsed && !uiStore.mobileRailOpen,
    }"
    aria-label="Recent runs sidebar"
  >
    <template v-if="uiStore.railCollapsed && !uiStore.mobileRailOpen">
      <div class="rail-collapsed-stack">
        <button
          type="button"
          class="rail-icon-btn"
          aria-label="Expand recent runs sidebar"
          :aria-expanded="false"
          title="Expand sidebar"
          @click="uiStore.toggleRailCollapsed()"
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
          class="rail-icon-btn rail-new-icon"
          aria-label="New research"
          title="New research"
          @click="startNewResearch"
        >
          <svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true">
            <path
              d="M8 3v10M3 8h10"
              stroke="currentColor"
              stroke-width="1.7"
              stroke-linecap="round"
            />
          </svg>
        </button>
      </div>
    </template>

    <template v-else>
      <div class="rail-header">
        <span class="rail-title tabular-nums">
          {{ threadId ? "THREAD RUNS" : "RECENT RUNS" }}
        </span>
        <div class="rail-head-actions">
          <button
            type="button"
            class="rail-collapse-btn"
            aria-label="Collapse recent runs sidebar"
            :aria-expanded="true"
            title="Collapse sidebar"
            @click="uiStore.toggleRailCollapsed()"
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
          </button>
          <button
            type="button"
            class="rail-close"
            aria-label="Close recent runs sidebar"
            @click="uiStore.mobileRailOpen = false"
          >
            ×
          </button>
        </div>
      </div>

      <div class="rail-body">
        <button
          type="button"
          class="btn new-research-btn"
          @click="startNewResearch"
        >
          <svg viewBox="0 0 16 16" width="13" height="13" aria-hidden="true">
            <path
              d="M8 3v10M3 8h10"
              stroke="currentColor"
              stroke-width="1.7"
              stroke-linecap="round"
            />
          </svg>
          <span>New research</span>
        </button>

        <template v-if="threadId">
          <div class="thread-id-row">
            <RouterLink
              :to="{ name: 'thread-history', params: { threadId } }"
              class="thread-link tabular-nums"
              @click="uiStore.mobileRailOpen = false"
            >
              {{ threadId.slice(0, 14) }}…
            </RouterLink>
            <label class="sr-only" for="rail-status-filter">Filter thread runs</label>
            <select
              id="rail-status-filter"
              v-model="selectedStatus"
              class="rail-select"
              @change="offset = 0"
            >
              <option value="">All</option>
              <option value="queued">Queued</option>
              <option value="running">Running</option>
              <option value="waiting_for_approval">Approval</option>
              <option value="completed">Done</option>
              <option value="failed">Failed</option>
              <option value="cancelled">Aborted</option>
            </select>
          </div>

          <div v-if="historyQuery.isLoading.value" class="rail-skeletons">
            <div class="skeleton rail-sk" />
            <div class="skeleton rail-sk" />
          </div>

          <p v-else-if="historyQuery.isError.value" class="rail-muted">
            Thread history unavailable.
          </p>

          <p v-else-if="jobs.length === 0" class="rail-muted">
            No runs match this filter.
          </p>

          <div v-else class="group-stack">
            <section v-for="group in groupedThreadRuns" :key="group.label" class="run-group">
              <h2 class="group-label">{{ group.label }}</h2>
              <ul class="tower-list">
                <li
                  v-for="item in group.items"
                  :key="item.jobId"
                  class="tower-item"
                  :class="{ active: item.jobId === activeJobId }"
                >
                  <RouterLink
                    :to="{ name: 'job-telemetry', params: { jobId: item.jobId } }"
                    class="tower-link"
                    @click="uiStore.mobileRailOpen = false"
                  >
                    <span
                      class="run-dot"
                      :class="statusDotMeta(item.status).cls"
                      :title="statusDotMeta(item.status).label"
                      aria-hidden="true"
                    />
                    <span class="sr-only">{{ statusDotMeta(item.status).label }}:</span>
                    <span class="tower-query">{{ item.query }}</span>
                  </RouterLink>
                </li>
              </ul>
            </section>
          </div>

          <div v-if="total > limit" class="rail-pager">
            <button
              type="button"
              class="pager-btn"
              :disabled="offset === 0"
              @click="offset = Math.max(0, offset - limit)"
            >
              Prev
            </button>
            <span class="tabular-nums pager-count">
              {{ offset + 1 }}–{{ Math.min(offset + jobs.length, total) }}/{{ total }}
            </span>
            <button
              type="button"
              class="pager-btn"
              :disabled="offset + limit >= total"
              @click="offset += limit"
            >
              Next
            </button>
          </div>
        </template>

        <template v-else>
          <p v-if="uiStore.recentJobs.length === 0" class="rail-muted">
            Your research runs will appear here.
          </p>
          <div v-else class="group-stack">
            <section v-for="group in groupedRecentRuns" :key="group.label" class="run-group">
              <h2 class="group-label">{{ group.label }}</h2>
              <ul class="tower-list">
                <li
                  v-for="item in group.items"
                  :key="item.jobId"
                  class="tower-item"
                  :class="{ active: item.jobId === activeJobId }"
                >
                  <RouterLink
                    :to="{ name: 'job-telemetry', params: { jobId: item.jobId } }"
                    class="tower-link"
                    @click="uiStore.mobileRailOpen = false"
                  >
                    <span
                      class="run-dot"
                      :class="statusDotMeta(item.status).cls"
                      :title="statusDotMeta(item.status).label"
                      aria-hidden="true"
                    />
                    <span class="sr-only">{{ statusDotMeta(item.status).label }}:</span>
                    <span class="tower-query">{{ item.query }}</span>
                  </RouterLink>
                </li>
              </ul>
            </section>
          </div>
        </template>
      </div>
    </template>
  </aside>
</template>

<style scoped>
.rail-backdrop {
  position: fixed;
  inset: var(--header-height) 0 0 0;
  background: var(--bg-overlay);
  z-index: 55;
}

@media (min-width: 1024px) {
  .rail-backdrop {
    display: none;
  }
}

.thread-rail {
  display: none;
  flex-direction: column;
  border-right: 1px solid var(--border-hairline);
  background: var(--bg-surface);
  min-height: 0;
}

.thread-rail.mobile-open {
  display: flex;
  position: fixed;
  inset: var(--header-height) auto 0 0;
  width: min(280px, 84vw);
  z-index: 60;
  background: var(--bg-surface-solid);
  box-shadow: var(--shadow-panel);
}

@media (min-width: 1024px) {
  .thread-rail {
    display: flex;
    position: static;
    width: var(--rail-width);
    transition: width var(--motion-base) var(--ease-telemetry);
  }

  .thread-rail.is-collapsed {
    width: var(--rail-collapsed-width);
  }
}

.rail-collapsed-stack {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: var(--space-2);
  padding: var(--space-3) var(--space-1);
}

.rail-icon-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 30px;
  height: 30px;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-hairline);
  background: transparent;
  color: var(--text-secondary);
  cursor: pointer;
}

.rail-icon-btn:hover {
  border-color: var(--border-luminous);
  color: var(--accent-live);
}

.rail-new-icon {
  background: var(--accent-live-bg);
  color: var(--accent-live);
  border-color: var(--border-luminous);
}

.rail-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: var(--space-3);
  border-bottom: 1px solid var(--border-hairline);
}

.rail-title {
  font-size: var(--text-2xs);
  font-weight: 700;
  letter-spacing: 0.08em;
  color: var(--text-muted);
}

.rail-head-actions {
  display: flex;
  align-items: center;
  gap: var(--space-1);
}

.rail-collapse-btn {
  display: none;
  align-items: center;
  justify-content: center;
  width: 26px;
  height: 26px;
  border-radius: var(--radius-xs);
  border: 1px solid var(--border-hairline);
  background: transparent;
  color: var(--text-secondary);
  cursor: pointer;
}

.rail-collapse-btn:hover {
  border-color: var(--border-luminous);
  color: var(--accent-live);
}

.rail-close {
  border: 0;
  background: transparent;
  color: var(--text-secondary);
  font-size: 1.25rem;
  line-height: 1;
  cursor: pointer;
}

@media (min-width: 1024px) {
  .rail-collapse-btn {
    display: inline-flex;
  }

  .rail-close {
    display: none;
  }
}

.rail-body {
  padding: var(--space-3);
  overflow-y: auto;
  display: grid;
  gap: var(--space-3);
  align-content: start;
}

.new-research-btn {
  width: 100%;
  justify-content: flex-start;
  border-color: var(--border-strong);
  background: var(--bg-elevated);
  color: var(--text-primary);
}

.new-research-btn:hover {
  border-color: var(--border-luminous);
  color: var(--accent-live);
}

.thread-id-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: var(--space-2);
}

.thread-link {
  font-size: var(--text-xs);
  font-weight: 600;
}

.rail-select {
  padding: 0.2rem 0.4rem;
  border-radius: var(--radius-xs);
  border: 1px solid var(--border-strong);
  background: var(--bg-canvas);
  color: var(--text-primary);
  font-size: var(--text-2xs);
}

.rail-skeletons {
  display: grid;
  gap: var(--space-2);
}

.rail-sk {
  height: 40px;
}

.group-stack {
  display: grid;
  gap: var(--space-3);
}

.run-group {
  display: grid;
  gap: var(--space-1);
}

.group-label {
  margin: 0;
  padding: 0 var(--space-1);
  font-size: var(--text-2xs);
  font-weight: 700;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  color: var(--text-muted);
}

.tower-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  gap: var(--space-1);
}

.tower-item {
  border-radius: var(--radius-sm);
  border: 1px solid transparent;
  transition:
    background-color var(--motion-fast) var(--ease-telemetry),
    border-color var(--motion-fast) var(--ease-telemetry);
}

.tower-item:hover {
  background: var(--bg-row-alt);
  border-color: var(--border-hairline);
}

.tower-item.active {
  border-color: var(--border-luminous);
  background: var(--accent-live-bg);
}

.tower-link {
  display: flex;
  align-items: flex-start;
  gap: var(--space-2);
  padding: 0.45rem 0.55rem;
  color: var(--text-primary);
  text-decoration: none;
}

.tower-link:hover {
  text-decoration: none;
}

.run-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  margin-top: 0.35rem;
  flex-shrink: 0;
}

.dot-green {
  background: var(--sector-green);
}

.dot-live {
  background: var(--accent-live);
}

.dot-yellow {
  background: var(--sector-yellow);
}

.dot-red {
  background: var(--sector-red);
}

.dot-neutral {
  background: var(--sector-neutral);
}

.tower-query {
  font-size: var(--text-xs);
  line-height: 1.35;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.rail-muted {
  margin: 0;
  padding: var(--space-2) var(--space-1);
  font-size: var(--text-xs);
  color: var(--text-muted);
  line-height: 1.45;
}

.rail-pager {
  display: flex;
  justify-content: space-between;
  align-items: center;
  font-size: var(--text-2xs);
}

.pager-btn {
  padding: 0.2rem 0.5rem;
  border-radius: var(--radius-xs);
  border: 1px solid var(--border-strong);
  background: var(--bg-elevated);
  color: var(--text-primary);
  cursor: pointer;
}

.pager-btn:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}
</style>
