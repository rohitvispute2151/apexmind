<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { formatUserError, toDisplayError } from "@/api/client";
import AnswerDossier from "@/components/AnswerDossier.vue";
import DataStateShell from "@/components/DataStateShell.vue";
import PitWallApprovalGate from "@/components/PitWallApprovalGate.vue";
import ResearchComposer from "@/components/ResearchComposer.vue";
import StageStrip from "@/components/StageStrip.vue";
import StatusBadge from "@/components/StatusBadge.vue";
import TelemetryInspector from "@/components/TelemetryInspector.vue";
import ThreadRail from "@/components/ThreadRail.vue";
import {
  useJobReportMarkdownQuery,
  useJobReportQuery,
  useJobStatusQuery,
  useResumeResearchMutation,
} from "@/queries/researchQueries";
import { useUiStore } from "@/stores/uiStore";

const props = defineProps<{
  jobId: string;
}>();

const uiStore = useUiStore();
const statusQuery = useJobStatusQuery(() => props.jobId);
const job = computed(() => statusQuery.data.value);
const isCompleted = computed(() => job.value?.status === "completed");

const reportQuery = useJobReportQuery(() => props.jobId, isCompleted);
const markdownQuery = useJobReportMarkdownQuery(
  () => props.jobId,
  () => isCompleted.value && uiStore.inspectorTab === "raw"
);

const resumeMutation = useResumeResearchMutation(() => props.jobId);
const interruptInfo = computed(() => uiStore.interruptByJobId[props.jobId]);

const isLivePolling = computed(
  () => job.value?.status === "queued" || job.value?.status === "running"
);

const lastRecordedKey = ref("");
const lastSyncedComposerJobId = ref("");

watch(
  job,
  (next) => {
    if (!next) return;
    const recordKey = `${next.job_id}|${next.thread_id}|${next.status}|${next.query}`;
    if (recordKey !== lastRecordedKey.value) {
      lastRecordedKey.value = recordKey;
      uiStore.recordJob({
        jobId: next.job_id,
        threadId: next.thread_id,
        query: next.query,
        status: next.status,
        createdAt: next.created_at,
      });
    }
    if (next.job_id !== lastSyncedComposerJobId.value) {
      lastSyncedComposerJobId.value = next.job_id;
      if (next.season !== null && next.season !== undefined) {
        uiStore.setComposerContext({
          season: next.season,
          grandPrix: next.grand_prix ?? "",
        });
      } else if (next.grand_prix) {
        uiStore.setComposerContext({ grandPrix: next.grand_prix });
      }
    }
  },
  { immediate: true }
);
</script>

<template>
  <div class="mission-grid">
    <ThreadRail :thread-id="job?.thread_id ?? uiStore.activeThreadId" :active-job-id="jobId" />

    <section class="mission-stage" aria-label="Live job telemetry stage">
      <div class="stage-inner">
        <DataStateShell
          :is-loading="statusQuery.isLoading.value"
          :is-error="statusQuery.isError.value"
          :is-empty="!statusQuery.isLoading.value && !statusQuery.isError.value && !job"
          :is-stale="statusQuery.isStale.value && !isLivePolling"
          :is-fetching="statusQuery.isFetching.value"
          :error-message="toDisplayError(statusQuery.error.value)"
          :data-updated-at="statusQuery.dataUpdatedAt.value"
          empty-title="Job not found"
          empty-message="No telemetry exists for this job ID."
          @retry="() => statusQuery.refetch()"
        >
          <div v-if="job" class="live-stack">
            <header class="job-header">
              <div class="header-top">
                <span class="kicker tabular-nums">
                  JOB // {{ job.job_id.slice(0, 8) }} · {{ job.season ?? "—" }} {{ job.grand_prix ?? "" }}
                </span>
                <StatusBadge :status="job.status" />
              </div>
              <h1 class="job-title">{{ job.query }}</h1>
            </header>

            <StageStrip
              :status="job.status"
              :progress="job.progress"
              :retry-count="job.retry_count"
              :started-at="job.started_at"
              :completed-at="job.completed_at"
              :created-at="job.created_at"
            />

            <!-- Hero 3: Pit Wall Decision Interrupt -->
            <PitWallApprovalGate
              v-if="job.status === 'waiting_for_approval'"
              :job="job"
              :interrupt="interruptInfo"
            />

            <!-- Failure / Aborted Recovery -->
            <div
              v-if="job.status === 'failed' || job.status === 'cancelled'"
              class="hud-panel fault-box"
              role="alert"
            >
              <p class="fault-msg">
                {{ formatUserError(job.error_message, `Job ended with status '${job.status}'.`) }}
              </p>
              <button
                type="button"
                class="btn btn-live"
                :disabled="resumeMutation.isPending.value"
                @click="resumeMutation.mutate({ approved: true, run_sync: false })"
              >
                Re-queue Run
              </button>
            </div>

            <!-- Hero 4: Structured Answer Dossier (auto-loaded when completed) -->
            <DataStateShell
              v-if="job.status === 'completed'"
              :is-loading="reportQuery.isLoading.value"
              :is-error="reportQuery.isError.value"
              :is-empty="!reportQuery.isLoading.value && !reportQuery.isError.value && !reportQuery.data.value"
              :is-stale="reportQuery.isStale.value"
              hide-strip-skeleton
              :error-message="toDisplayError(reportQuery.error.value)"
              :data-updated-at="reportQuery.dataUpdatedAt.value"
              @retry="() => reportQuery.refetch()"
            >
              <AnswerDossier
                v-if="reportQuery.data.value"
                :report="reportQuery.data.value"
              />
            </DataStateShell>

            <!-- Follow-up in same thread -->
            <ResearchComposer :thread-id="job.thread_id" compact />
          </div>
        </DataStateShell>
      </div>
    </section>

    <TelemetryInspector
      :job="job"
      :report="reportQuery.data.value"
      :raw-markdown="markdownQuery.data.value"
      :is-polling="isLivePolling"
      :is-reconnecting="statusQuery.isFetching.value && statusQuery.isError.value"
      :last-updated-at="statusQuery.dataUpdatedAt.value"
    />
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

.live-stack {
  display: grid;
  gap: var(--space-4);
  min-width: 0;
}

.job-header {
  display: grid;
  gap: var(--space-2);
}

.header-top {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: var(--space-2);
}

.kicker {
  font-size: var(--text-2xs);
  color: var(--text-muted);
  letter-spacing: 0.06em;
}

.job-title {
  margin: 0;
  font-size: var(--text-xl);
  line-height: 1.25;
}

.fault-box {
  padding: var(--space-4);
  border-color: var(--sector-red);
  background: var(--sector-red-bg);
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: var(--space-3);
}

.fault-msg {
  margin: 0;
  font-size: var(--text-sm);
}
</style>
