<script setup lang="ts">
import { computed } from "vue";
import { RouterLink } from "vue-router";
import { toDisplayError } from "@/api/client";
import AnswerDossier from "@/components/AnswerDossier.vue";
import DataStateShell from "@/components/DataStateShell.vue";
import TelemetryInspector from "@/components/TelemetryInspector.vue";
import ThreadRail from "@/components/ThreadRail.vue";
import {
  useJobReportMarkdownQuery,
  useJobReportQuery,
  useJobStatusQuery,
} from "@/queries/researchQueries";
import { useUiStore } from "@/stores/uiStore";

const props = defineProps<{
  jobId: string;
}>();

const uiStore = useUiStore();
const statusQuery = useJobStatusQuery(() => props.jobId);
const reportQuery = useJobReportQuery(() => props.jobId);
const markdownQuery = useJobReportMarkdownQuery(
  () => props.jobId,
  () => uiStore.inspectorTab === "raw"
);

const job = computed(() => statusQuery.data.value);
const report = computed(() => reportQuery.data.value);
</script>

<template>
  <div class="mission-grid">
    <ThreadRail :thread-id="job?.thread_id ?? uiStore.activeThreadId" :active-job-id="jobId" />

    <section class="mission-stage" aria-label="Research report dossier">
      <div class="stage-inner">
        <div class="nav-strip">
          <RouterLink :to="{ name: 'job-telemetry', params: { jobId } }" class="back-link">
            ← Live Stage
          </RouterLink>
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
          <AnswerDossier v-if="report" :report="report" />
        </DataStateShell>
      </div>
    </section>

    <TelemetryInspector
      :job="job"
      :report="report"
      :raw-markdown="markdownQuery.data.value"
      :last-updated-at="reportQuery.dataUpdatedAt.value"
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
  display: grid;
  gap: var(--space-3);
}

.nav-strip {
  font-size: var(--text-xs);
}
</style>
