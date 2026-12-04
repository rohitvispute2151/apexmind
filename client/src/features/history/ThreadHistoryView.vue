<script setup lang="ts">
import { computed, ref } from "vue";
import { RouterLink } from "vue-router";
import type { JobStatus } from "@/api/schemas";
import DataStateShell from "@/components/DataStateShell.vue";
import StatusBadge from "@/components/StatusBadge.vue";
import { toDisplayError } from "@/api/client";
import { useThreadHistoryQuery } from "@/queries/researchQueries";

const props = defineProps<{
  threadId: string;
}>();

const selectedStatus = ref<JobStatus | "">("");
const limit = ref(10);
const offset = ref(0);

const historyQuery = useThreadHistoryQuery(
  () => props.threadId,
  () => ({
    status: selectedStatus.value || null,
    limit: limit.value,
    offset: offset.value,
  })
);

const history = computed(() => historyQuery.data.value);
const jobs = computed(() => history.value?.jobs ?? []);
const total = computed(() => history.value?.total ?? 0);

function onFilterChange(): void {
  offset.value = 0;
}

function prevPage(): void {
  offset.value = Math.max(0, offset.value - limit.value);
}

function nextPage(): void {
  if (offset.value + limit.value < total.value) {
    offset.value += limit.value;
  }
}
</script>

<template>
  <div class="history-page">
    <div class="breadcrumb-row">
      <RouterLink to="/">← Race Control</RouterLink>
    </div>

    <DataStateShell
      :is-loading="historyQuery.isLoading.value"
      :is-error="historyQuery.isError.value"
      :is-empty="false"
      :is-stale="historyQuery.isStale.value"
      :is-fetching="historyQuery.isFetching.value"
      :error-message="toDisplayError(historyQuery.error.value)"
      :data-updated-at="historyQuery.dataUpdatedAt.value"
      @retry="() => historyQuery.refetch()"
    >
      <div v-if="history" class="history-stack">
        <section class="card" aria-labelledby="thread-heading">
          <span class="kicker tabular-nums">THREAD // {{ history.thread_id }}</span>
          <h1 id="thread-heading" class="page-title">Conversation Continuity</h1>
          <div class="summary-box">
            <h2 class="summary-label">Compact Rolling Summary</h2>
            <p class="summary-text">
              {{ history.summary ?? "No completed reports summarized on this thread yet." }}
            </p>
          </div>
        </section>

        <section class="card" aria-labelledby="jobs-list-h">
          <div class="list-header">
            <h2 id="jobs-list-h" class="section-title">
              Research History ({{ total }})
            </h2>
            <div class="filter-group">
              <label for="status-filter" class="field-label">Status</label>
              <select
                id="status-filter"
                v-model="selectedStatus"
                class="input-compact"
                @change="onFilterChange"
              >
                <option value="">All Statuses</option>
                <option value="queued">Queued</option>
                <option value="running">Running</option>
                <option value="waiting_for_approval">Waiting for Approval</option>
                <option value="completed">Completed</option>
                <option value="failed">Failed</option>
                <option value="cancelled">Cancelled</option>
              </select>
            </div>
          </div>

          <p v-if="jobs.length === 0" class="muted">
            No research jobs match the selected filter on this thread.
          </p>

          <ul v-else class="job-list">
            <li v-for="job in jobs" :key="job.job_id" class="job-row">
              <div class="job-main">
                <StatusBadge :status="job.status" />
                <div>
                  <div class="job-query">{{ job.query }}</div>
                  <div class="job-meta tabular-nums">
                    ID {{ job.job_id.slice(0, 8) }} ·
                    {{ job.season ?? "—" }} {{ job.grand_prix ?? "" }} ·
                    Progress {{ job.progress }}%
                  </div>
                </div>
              </div>
              <div class="job-actions">
                <RouterLink
                  :to="{ name: 'job-telemetry', params: { jobId: job.job_id } }"
                  class="btn btn-compact"
                >
                  Telemetry
                </RouterLink>
                <RouterLink
                  v-if="job.status === 'completed'"
                  :to="{ name: 'job-report', params: { jobId: job.job_id } }"
                  class="btn btn-primary btn-compact"
                >
                  Report
                </RouterLink>
              </div>
            </li>
          </ul>

          <div v-if="total > 0" class="pagination-bar">
            <span class="tabular-nums page-info">
              Showing {{ offset + 1 }}–{{ Math.min(offset + jobs.length, total) }} of {{ total }}
            </span>
            <div class="page-buttons">
              <button
                type="button"
                class="btn btn-compact"
                :disabled="offset === 0"
                @click="prevPage"
              >
                Previous
              </button>
              <button
                type="button"
                class="btn btn-compact"
                :disabled="offset + limit >= total"
                @click="nextPage"
              >
                Next
              </button>
            </div>
          </div>
        </section>
      </div>
    </DataStateShell>
  </div>
</template>

<style scoped>
.history-page {
  display: grid;
  gap: var(--space-4);
}

.history-stack {
  display: grid;
  gap: var(--space-4);
}

.kicker {
  display: block;
  font-family: var(--font-mono);
  font-size: var(--text-xs);
  color: var(--accent-secondary);
  margin-bottom: var(--space-1);
}

.page-title {
  margin: 0 0 var(--space-3);
  font-size: var(--text-2xl);
}

.summary-box {
  padding: var(--space-3);
  border-radius: var(--radius-md);
  background: var(--bg-row-alt);
  border: 1px solid var(--border-subtle);
}

.summary-label {
  margin: 0 0 var(--space-1);
  font-size: var(--text-xs);
  text-transform: uppercase;
  color: var(--text-muted);
}

.summary-text {
  margin: 0;
  white-space: pre-line;
  font-size: var(--text-sm);
}

.list-header {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: var(--space-3);
  margin-bottom: var(--space-3);
}

.section-title {
  margin: 0;
  font-size: var(--text-lg);
}

.filter-group {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}

.field-label {
  font-size: var(--text-xs);
  color: var(--text-secondary);
}

.input-compact {
  padding: 0.35rem 0.6rem;
  border-radius: var(--radius-md);
  border: 1px solid var(--border-strong);
  background: var(--bg-canvas);
  color: var(--text-primary);
  font-size: var(--text-xs);
}

.job-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  gap: var(--space-2);
}

.job-row {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: var(--space-3);
  padding: var(--space-3);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-md);
  background: var(--bg-row-alt);
}

.job-main {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-3);
}

.job-query {
  font-weight: 600;
  font-size: var(--text-sm);
}

.job-meta {
  font-size: var(--text-xs);
  color: var(--text-muted);
}

.job-actions {
  display: flex;
  gap: var(--space-2);
}

.btn-compact {
  min-height: 32px;
  padding: 0.25rem 0.65rem;
  font-size: var(--text-xs);
}

.pagination-bar {
  margin-top: var(--space-4);
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: var(--space-2);
}

.page-info {
  font-size: var(--text-xs);
  color: var(--text-secondary);
}

.page-buttons {
  display: flex;
  gap: var(--space-2);
}

.muted {
  margin: 0;
  color: var(--text-muted);
  font-size: var(--text-sm);
}
</style>
