<script setup lang="ts">
import { computed, ref } from "vue";
import { RouterLink } from "vue-router";
import type { JobStatus } from "@/api/schemas";
import StatusBadge from "@/components/StatusBadge.vue";
import { useThreadHistoryQuery } from "@/queries/researchQueries";
import { useUiStore } from "@/stores/uiStore";

const props = defineProps<{
  threadId?: string | null;
  activeJobId?: string | null;
}>();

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

function formatDelta(startedAt?: string | null, completedAt?: string | null): string {
  if (!startedAt || !completedAt) return "—";
  const ms = Date.parse(completedAt) - Date.parse(startedAt);
  if (Number.isNaN(ms) || ms < 0) return "—";
  const s = (ms / 1000).toFixed(1);
  return `+${s}s`;
}
</script>

<template>
  <aside
    class="thread-rail"
    :class="{ 'mobile-open': uiStore.mobileRailOpen }"
    aria-label="Thread history timing tower"
  >
    <div class="rail-header">
      <span class="rail-title tabular-nums">
        {{ threadId ? "THREAD TOWER" : "RECENT RUNS" }}
      </span>
      <button
        type="button"
        class="rail-close"
        aria-label="Close thread rail"
        @click="uiStore.mobileRailOpen = false"
      >
        ×
      </button>
    </div>

    <div v-if="threadId" class="rail-thread-body">
      <div class="thread-id-row">
        <RouterLink
          :to="{ name: 'thread-history', params: { threadId } }"
          class="thread-link tabular-nums"
          @click="uiStore.mobileRailOpen = false"
        >
          {{ threadId.slice(0, 18) }}…
        </RouterLink>
        <label class="sr-only" for="rail-status-filter">Filter thread jobs</label>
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

      <p v-if="history?.summary" class="rail-summary">
        {{ history.summary }}
      </p>

      <div v-if="historyQuery.isLoading.value" class="rail-skeletons">
        <div class="skeleton rail-sk" />
        <div class="skeleton rail-sk" />
      </div>

      <p v-else-if="historyQuery.isError.value" class="rail-muted">
        Thread history unavailable.
      </p>

      <p v-else-if="jobs.length === 0" class="rail-muted">
        No jobs match this filter.
      </p>

      <ul v-else class="tower-list">
        <li
          v-for="(j, idx) in jobs"
          :key="j.job_id"
          class="tower-item"
          :class="{ active: j.job_id === activeJobId }"
        >
          <RouterLink
            :to="{ name: 'job-telemetry', params: { jobId: j.job_id } }"
            class="tower-link"
            @click="uiStore.mobileRailOpen = false"
          >
            <div class="tower-top">
              <span class="tower-pos tabular-nums">P{{ offset + idx + 1 }}</span>
              <StatusBadge :status="j.status" />
              <span class="tower-delta tabular-nums">
                {{ formatDelta(j.started_at, j.completed_at) }}
              </span>
            </div>
            <div class="tower-query">{{ j.query }}</div>
          </RouterLink>
        </li>
      </ul>

      <div v-if="total > limit" class="rail-pager">
        <button
          type="button"
          class="pager-btn"
          :disabled="offset === 0"
          @click="offset = Math.max(0, offset - limit)"
        >
          Prev
        </button>
        <span class="tabular-nums pager-count">{{ offset + 1 }}–{{ Math.min(offset + jobs.length, total) }}/{{ total }}</span>
        <button
          type="button"
          class="pager-btn"
          :disabled="offset + limit >= total"
          @click="offset += limit"
        >
          Next
        </button>
      </div>
    </div>

    <div v-else class="rail-thread-body">
      <p v-if="uiStore.recentJobs.length === 0" class="rail-muted">
        Dispatch a research brief or press <kbd class="tabular-nums">⌘K</kbd> to jump to a job or thread.
      </p>
      <ul v-else class="tower-list">
        <li
          v-for="(entry, idx) in uiStore.recentJobs"
          :key="entry.jobId"
          class="tower-item"
          :class="{ active: entry.jobId === activeJobId }"
        >
          <RouterLink
            :to="{ name: 'job-telemetry', params: { jobId: entry.jobId } }"
            class="tower-link"
            @click="uiStore.mobileRailOpen = false"
          >
            <div class="tower-top">
              <span class="tower-pos tabular-nums">R{{ idx + 1 }}</span>
              <span class="tower-delta tabular-nums">{{ entry.jobId.slice(0, 8) }}</span>
            </div>
            <div class="tower-query">{{ entry.query }}</div>
          </RouterLink>
        </li>
      </ul>
    </div>
  </aside>
</template>

<style scoped>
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
  inset: 56px auto 0 0;
  width: min(300px, 86vw);
  z-index: 60;
  background: var(--bg-surface-solid);
  box-shadow: var(--shadow-panel);
}

@media (min-width: 1024px) {
  .thread-rail {
    display: flex;
    position: static;
    width: auto;
  }
}

.rail-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: var(--space-3) var(--space-4);
  border-bottom: 1px solid var(--border-hairline);
}

.rail-title {
  font-size: var(--text-2xs);
  font-weight: 700;
  letter-spacing: 0.08em;
  color: var(--text-muted);
}

.rail-close {
  border: 0;
  background: transparent;
  color: var(--text-secondary);
  font-size: 1.25rem;
  cursor: pointer;
}

@media (min-width: 1024px) {
  .rail-close {
    display: none;
  }
}

.rail-thread-body {
  padding: var(--space-3);
  overflow-y: auto;
  display: grid;
  gap: var(--space-3);
  align-content: start;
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

.rail-summary {
  margin: 0;
  padding: var(--space-2);
  border-radius: var(--radius-sm);
  background: var(--bg-row-alt);
  border: 1px solid var(--border-hairline);
  font-size: var(--text-xs);
  color: var(--text-secondary);
  max-height: 110px;
  overflow-y: auto;
}

.rail-skeletons {
  display: grid;
  gap: var(--space-2);
}

.rail-sk {
  height: 52px;
}

.tower-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  gap: var(--space-2);
}

.tower-item {
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-hairline);
  background: var(--bg-row-alt);
  transition: border-color var(--motion-fast) var(--ease-telemetry);
}

.tower-item.active {
  border-color: var(--border-luminous);
  background: var(--accent-live-bg);
}

.tower-link {
  display: block;
  padding: var(--space-2);
  color: var(--text-primary);
  text-decoration: none;
}

.tower-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-1);
  margin-bottom: 0.25rem;
}

.tower-pos {
  font-size: var(--text-2xs);
  font-weight: 700;
  color: var(--text-muted);
}

.tower-delta {
  font-size: var(--text-2xs);
  color: var(--text-muted);
}

.tower-query {
  font-size: var(--text-xs);
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.rail-muted {
  margin: 0;
  font-size: var(--text-xs);
  color: var(--text-muted);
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
