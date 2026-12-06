<script setup lang="ts">
import { computed, ref } from "vue";
import { RouterLink } from "vue-router";
import { toDisplayError } from "@/api/client";
import type { JobStatus } from "@/api/schemas";
import DataStateShell from "@/components/DataStateShell.vue";
import ResearchComposer from "@/components/ResearchComposer.vue";
import StatusBadge from "@/components/StatusBadge.vue";
import TelemetryInspector from "@/components/TelemetryInspector.vue";
import ThreadRail from "@/components/ThreadRail.vue";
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
</script>

<template>
  <div class="mission-grid">
    <ThreadRail :thread-id="threadId" />

    <section class="mission-stage" aria-label="Conversation thread history">
      <div class="stage-inner">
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
          <div v-if="history" class="thread-stack">
            <header class="thread-head">
              <span class="kicker tabular-nums">THREAD // {{ history.thread_id }}</span>
              <h1 class="thread-title">Conversation Continuity</h1>
              <p class="summary-banner">
                {{ history.summary ?? "No completed reports summarized on this thread yet." }}
              </p>
            </header>

            <ResearchComposer :thread-id="threadId" compact />

            <section class="hud-panel list-panel" aria-labelledby="thread-jobs-h">
              <div class="list-top">
                <h2 id="thread-jobs-h" class="list-title">
                  Timing Tower ({{ total }})
                </h2>
                <div class="filter-wrap">
                  <label for="status-filter" class="sr-only">Filter by status</label>
                  <select
                    id="status-filter"
                    v-model="selectedStatus"
                    class="filter-select"
                    @change="offset = 0"
                  >
                    <option value="">All Statuses</option>
                    <option value="queued">Queued</option>
                    <option value="running">Running</option>
                    <option value="waiting_for_approval">Pit-Wall Gate</option>
                    <option value="completed">Completed</option>
                    <option value="failed">Failed</option>
                    <option value="cancelled">Aborted</option>
                  </select>
                </div>
              </div>

              <p v-if="jobs.length === 0" class="empty-note">
                No jobs match the selected filter.
              </p>

              <ul v-else class="job-rows">
                <li v-for="job in jobs" :key="job.job_id" class="job-row">
                  <div class="job-left">
                    <StatusBadge :status="job.status" />
                    <div>
                      <div class="job-q">{{ job.query }}</div>
                      <div class="job-m tabular-nums">
                        {{ job.job_id.slice(0, 8) }} · {{ job.season ?? "—" }}
                        {{ job.grand_prix ?? "" }} · {{ job.progress }}%
                      </div>
                    </div>
                  </div>
                  <div class="job-links">
                    <RouterLink
                      :to="{ name: 'job-telemetry', params: { jobId: job.job_id } }"
                      class="btn"
                    >
                      Stage
                    </RouterLink>
                    <RouterLink
                      v-if="job.status === 'completed'"
                      :to="{ name: 'job-report', params: { jobId: job.job_id } }"
                      class="btn btn-live"
                    >
                      Dossier
                    </RouterLink>
                  </div>
                </li>
              </ul>

              <div v-if="total > 0" class="pager-bar">
                <span class="tabular-nums pager-meta">
                  Showing {{ offset + 1 }}–{{ Math.min(offset + jobs.length, total) }} of {{ total }}
                </span>
                <div class="pager-btns">
                  <button
                    type="button"
                    class="btn"
                    :disabled="offset === 0"
                    @click="offset = Math.max(0, offset - limit)"
                  >
                    Previous
                  </button>
                  <button
                    type="button"
                    class="btn"
                    :disabled="offset + limit >= total"
                    @click="offset += limit"
                  >
                    Next
                  </button>
                </div>
              </div>
            </section>
          </div>
        </DataStateShell>
      </div>
    </section>

    <TelemetryInspector :job="jobs[0]" :last-updated-at="historyQuery.dataUpdatedAt.value" />
  </div>
</template>

<style scoped>
.mission-grid {
  flex: 1;
  width: 100%;
  min-width: 0;
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  min-height: calc(100vh - var(--header-height));
}

@media (min-width: 1024px) {
  .mission-grid {
    grid-template-columns: auto minmax(0, 1fr) auto;
  }
}

.mission-stage {
  padding: var(--space-5) var(--space-4);
  min-width: 0;
}

.stage-inner {
  width: 100%;
  max-width: 820px;
  min-width: 0;
  margin: 0 auto;
}

.thread-stack {
  display: grid;
  gap: var(--space-4);
  min-width: 0;
}

.kicker {
  display: block;
  font-size: var(--text-2xs);
  color: var(--accent-live);
  margin-bottom: var(--space-1);
}

.thread-title {
  margin: 0 0 var(--space-2);
  font-size: var(--text-2xl);
}

.summary-banner {
  margin: 0;
  padding: var(--space-3);
  border-radius: var(--radius-sm);
  background: var(--bg-surface);
  border: 1px solid var(--border-hairline);
  font-size: var(--text-xs);
  color: var(--text-secondary);
  white-space: pre-line;
}

.list-panel {
  padding: var(--space-4);
  display: grid;
  gap: var(--space-3);
}

.list-top {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: var(--space-2);
}

.list-title {
  margin: 0;
  font-size: var(--text-sm);
  text-transform: uppercase;
  letter-spacing: 0.06em;
  color: var(--text-muted);
}

.filter-select {
  padding: 0.3rem 0.55rem;
  border-radius: var(--radius-xs);
  border: 1px solid var(--border-strong);
  background: var(--bg-canvas);
  color: var(--text-primary);
  font-size: var(--text-xs);
}

.job-rows {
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
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-hairline);
  background: var(--bg-row-alt);
}

.job-left {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-3);
}

.job-q {
  font-size: var(--text-sm);
  font-weight: 600;
}

.job-m {
  font-size: var(--text-2xs);
  color: var(--text-muted);
}

.job-links {
  display: flex;
  gap: var(--space-2);
}

.pager-bar {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: var(--space-2);
}

.pager-meta {
  font-size: var(--text-xs);
  color: var(--text-muted);
}

.pager-btns {
  display: flex;
  gap: var(--space-2);
}

.empty-note {
  margin: 0;
  font-size: var(--text-xs);
  color: var(--text-muted);
}
</style>
