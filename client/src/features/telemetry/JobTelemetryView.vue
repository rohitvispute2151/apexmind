<script setup lang="ts">
import { computed, ref } from "vue";
import { RouterLink } from "vue-router";
import DataStateShell from "@/components/DataStateShell.vue";
import StatusBadge from "@/components/StatusBadge.vue";
import { toDisplayError } from "@/api/client";
import {
  useJobStatusQuery,
  useResumeResearchMutation,
} from "@/queries/researchQueries";
import { useUiStore } from "@/stores/uiStore";

const props = defineProps<{
  jobId: string;
}>();

const uiStore = useUiStore();
const statusQuery = useJobStatusQuery(() => props.jobId);
const resumeMutation = useResumeResearchMutation(() => props.jobId);

const reviewerComment = ref("");
const actionError = ref<string | null>(null);

const job = computed(() => statusQuery.data.value);
const interruptInfo = computed(() => uiStore.interruptByJobId[props.jobId]);

const isLivePolling = computed(
  () => job.value?.status === "queued" || job.value?.status === "running"
);

async function submitDecision(approved: boolean): Promise<void> {
  actionError.value = null;
  try {
    await resumeMutation.mutateAsync({
      approved,
      comment: reviewerComment.value.trim() || null,
      run_sync: false,
    });
    uiStore.clearInterruptPayload(props.jobId);
  } catch (err) {
    actionError.value =
      err instanceof Error ? err.message : "Failed to submit approval decision.";
  }
}
</script>

<template>
  <div class="telemetry-page">
    <div class="breadcrumb-row">
      <RouterLink to="/">← Race Control</RouterLink>
      <RouterLink
        v-if="job"
        :to="{ name: 'thread-history', params: { threadId: job.thread_id } }"
      >
        Thread History ({{ job.thread_id }}) →
      </RouterLink>
    </div>

    <DataStateShell
      :is-loading="statusQuery.isLoading.value"
      :is-error="statusQuery.isError.value"
      :is-empty="!statusQuery.isLoading.value && !statusQuery.isError.value && !job"
      :is-stale="statusQuery.isStale.value && !isLivePolling"
      :is-fetching="statusQuery.isFetching.value"
      :error-message="toDisplayError(statusQuery.error.value)"
      :data-updated-at="statusQuery.dataUpdatedAt.value"
      empty-title="Job not found"
      empty-message="No research job telemetry exists for this ID."
      @retry="() => statusQuery.refetch()"
    >
      <div v-if="job" class="telemetry-stack">
        <section class="card" aria-labelledby="job-heading">
          <div class="top-bar">
            <div>
              <span class="kicker tabular-nums">JOB // {{ job.job_id }}</span>
              <h1 id="job-heading" class="job-query">{{ job.query }}</h1>
            </div>
            <StatusBadge :status="job.status" />
          </div>

          <div class="progress-wrap" aria-label="Job completion progress">
            <div class="progress-meta">
              <span>Pipeline Progress</span>
              <span class="tabular-nums">{{ job.progress }}%</span>
            </div>
            <div
              class="progress-track"
              role="progressbar"
              :aria-valuenow="job.progress"
              aria-valuemin="0"
              aria-valuemax="100"
            >
              <div class="progress-fill" :style="{ width: `${job.progress}%` }" />
            </div>
          </div>

          <dl class="meta-grid">
            <div class="meta-item">
              <dt>Season</dt>
              <dd class="tabular-nums">{{ job.season ?? "Unspecified" }}</dd>
            </div>
            <div class="meta-item">
              <dt>Grand Prix</dt>
              <dd>{{ job.grand_prix ?? "Unspecified" }}</dd>
            </div>
            <div class="meta-item">
              <dt>Retry Count</dt>
              <dd class="tabular-nums">{{ job.retry_count }}</dd>
            </div>
            <div class="meta-item">
              <dt>Updated</dt>
              <dd class="tabular-nums">
                {{ new Date(job.updated_at).toLocaleString() }}
              </dd>
            </div>
          </dl>

          <p v-if="isLivePolling" class="polling-note" role="status" aria-live="polite">
            ▲ Polling backend every 2.5s for worker telemetry updates...
          </p>

          <div v-if="job.error_message" class="error-banner" role="alert">
            <strong>Worker Notice:</strong> {{ job.error_message }}
          </div>

          <div class="cta-row">
            <RouterLink
              v-if="job.status === 'completed'"
              :to="{ name: 'job-report', params: { jobId: job.job_id } }"
              class="btn btn-primary"
            >
              Open Strategy &amp; Evidence Dossier
            </RouterLink>
            <button
              v-if="job.status === 'failed' || job.status === 'cancelled'"
              type="button"
              class="btn"
              :disabled="resumeMutation.isPending.value"
              @click="submitDecision(true)"
            >
              Re-queue Research Job
            </button>
          </div>
        </section>

        <!-- Human-in-the-Loop Approval Gate -->
        <section
          v-if="job.status === 'waiting_for_approval'"
          class="card approval-card"
          aria-labelledby="approval-heading"
        >
          <span class="kicker-yellow">◆ RACE CONTROL INTERRUPT // HUMAN APPROVAL REQUIRED</span>
          <h2 id="approval-heading" class="approval-title">
            {{ interruptInfo?.message ?? "Approve broad external OpenF1 research pass?" }}
          </h2>
          <p class="approval-desc">
            The planner paused execution before fetching external OpenF1 telemetry on thread
            <code class="tabular-nums">{{ job.thread_id }}</code>.
          </p>

          <div v-if="interruptInfo?.planned_tools?.length" class="tools-box">
            <span class="tools-label">Planned Allowlisted MCP Tools:</span>
            <ul class="tools-list">
              <li
                v-for="tool in interruptInfo.planned_tools"
                :key="tool"
                class="tool-chip tabular-nums"
              >
                {{ tool }}
              </li>
            </ul>
          </div>

          <div class="field">
            <label for="approval-comment" class="field-label">Reviewer Note (optional)</label>
            <input
              id="approval-comment"
              v-model="reviewerComment"
              type="text"
              maxlength="1000"
              class="input-control"
              placeholder="Proceed with McLaren vs Ferrari telemetry"
            />
          </div>

          <p v-if="actionError" class="error-banner" role="alert">{{ actionError }}</p>

          <div class="approval-actions">
            <button
              type="button"
              class="btn btn-approve"
              :disabled="resumeMutation.isPending.value"
              @click="submitDecision(true)"
            >
              ✓ Approve &amp; Resume
            </button>
            <button
              type="button"
              class="btn btn-reject"
              :disabled="resumeMutation.isPending.value"
              @click="submitDecision(false)"
            >
              ✕ Reject Pass
            </button>
          </div>
        </section>
      </div>
    </DataStateShell>
  </div>
</template>

<style scoped>
.telemetry-page {
  display: grid;
  gap: var(--space-4);
}

.breadcrumb-row {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: var(--space-2);
  font-size: var(--text-sm);
}

.telemetry-stack {
  display: grid;
  gap: var(--space-5);
}

.top-bar {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: flex-start;
  gap: var(--space-3);
  margin-bottom: var(--space-4);
}

.kicker {
  display: block;
  font-family: var(--font-mono);
  font-size: var(--text-xs);
  color: var(--text-muted);
  margin-bottom: var(--space-1);
}

.job-query {
  margin: 0;
  font-size: var(--text-xl);
}

.progress-wrap {
  margin-bottom: var(--space-5);
}

.progress-meta {
  display: flex;
  justify-content: space-between;
  font-size: var(--text-xs);
  color: var(--text-secondary);
  margin-bottom: var(--space-1);
}

.progress-track {
  height: 10px;
  border-radius: 999px;
  background: var(--bg-elevated);
  overflow: hidden;
  border: 1px solid var(--border-subtle);
}

.progress-fill {
  height: 100%;
  background: linear-gradient(90deg, var(--accent-primary), var(--accent-secondary));
  transition: width var(--motion-base) var(--ease-telemetry);
}

.meta-grid {
  display: grid;
  gap: var(--space-3);
  grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
  margin: 0 0 var(--space-4);
}

.meta-item {
  padding: var(--space-2) var(--space-3);
  border-radius: var(--radius-md);
  background: var(--bg-row-alt);
  border: 1px solid var(--border-subtle);
}

.meta-item dt {
  font-size: var(--text-xs);
  color: var(--text-muted);
  text-transform: uppercase;
}

.meta-item dd {
  margin: 0.2rem 0 0;
  font-weight: 600;
  font-size: var(--text-sm);
}

.polling-note {
  margin: 0 0 var(--space-3);
  font-family: var(--font-mono);
  font-size: var(--text-xs);
  color: var(--status-amber);
}

.error-banner {
  margin: 0 0 var(--space-4);
  padding: var(--space-2) var(--space-3);
  border-radius: var(--radius-md);
  border: 1px solid var(--status-red);
  background: var(--status-red-bg);
  color: var(--text-primary);
  font-size: var(--text-sm);
}

.cta-row {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-3);
}

.approval-card {
  border-color: var(--status-yellow);
}

.kicker-yellow {
  display: block;
  font-family: var(--font-mono);
  font-size: var(--text-xs);
  font-weight: 700;
  color: var(--status-yellow);
  margin-bottom: var(--space-1);
}

.approval-title {
  margin: 0 0 var(--space-2);
  font-size: var(--text-lg);
}

.approval-desc {
  margin: 0 0 var(--space-4);
  color: var(--text-secondary);
  font-size: var(--text-sm);
}

.tools-box {
  margin-bottom: var(--space-4);
}

.tools-label {
  display: block;
  font-size: var(--text-xs);
  color: var(--text-muted);
  margin-bottom: var(--space-2);
}

.tools-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}

.tool-chip {
  padding: 0.2rem 0.5rem;
  border-radius: var(--radius-sm);
  background: var(--bg-elevated);
  border: 1px solid var(--border-strong);
  font-size: var(--text-xs);
}

.field {
  display: grid;
  gap: var(--space-1);
  margin-bottom: var(--space-4);
}

.field-label {
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--text-secondary);
}

.input-control {
  width: 100%;
  padding: var(--space-2) var(--space-3);
  border-radius: var(--radius-md);
  border: 1px solid var(--border-strong);
  background: var(--bg-canvas);
  color: var(--text-primary);
}

.approval-actions {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-3);
}
</style>
