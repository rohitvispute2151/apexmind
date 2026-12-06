<script setup lang="ts">
import { onMounted, onUnmounted, ref } from "vue";
import { useRouter } from "vue-router";
import { ApiClientError } from "@/api/client";
import type { InterruptPayload, ResearchStatusResponse } from "@/api/schemas";
import {
  useCreateResearchMutation,
  useResumeResearchMutation,
} from "@/queries/researchQueries";
import { useUiStore } from "@/stores/uiStore";

const props = defineProps<{
  job: ResearchStatusResponse;
  interrupt?: InterruptPayload;
}>();

const router = useRouter();
const uiStore = useUiStore();
const resumeMutation = useResumeResearchMutation(() => props.job.job_id);
const createMutation = useCreateResearchMutation();

const headingRef = ref<HTMLElement | null>(null);
const editMode = ref(false);
const scopeNote = ref("");
const scopedQuery = ref(props.job.query);
const gateError = ref<string | null>(null);
const waitSeconds = ref(0);
let waitTimer: ReturnType<typeof setInterval> | null = null;

onMounted(() => {
  headingRef.value?.focus({ preventScroll: true });
  waitTimer = setInterval(() => {
    waitSeconds.value += 1;
  }, 1000);
});

onUnmounted(() => {
  if (waitTimer !== null) clearInterval(waitTimer);
});

async function handleResume(approved: boolean): Promise<void> {
  gateError.value = null;
  try {
    await resumeMutation.mutateAsync({
      approved,
      comment: scopeNote.value.trim() || null,
      run_sync: false,
    });
    uiStore.clearInterruptPayload(props.job.job_id);
  } catch (err) {
    if (err instanceof ApiClientError && err.status === 401 && router.hasRoute("login")) {
      await router.push({
        name: "login",
        query: { redirect: router.currentRoute.value.fullPath },
      });
      return;
    }
    gateError.value =
      err instanceof Error ? err.message : "Failed to submit Pit Wall decision.";
  }
}

async function handleScopedDispatch(): Promise<void> {
  gateError.value = null;
  const trimmed = scopedQuery.value.trim();
  if (trimmed.length < 3) {
    gateError.value = "Scoped query must be at least 3 characters.";
    return;
  }
  try {
    // Reject the broad paused pass and dispatch a narrowed job on the same thread.
    await resumeMutation.mutateAsync({
      approved: false,
      comment: `Superseded by narrowed scope: ${trimmed}`,
      run_sync: false,
    });
    uiStore.clearInterruptPayload(props.job.job_id);
    const created = await createMutation.mutateAsync({
      query: trimmed,
      season: props.job.season ?? null,
      grand_prix: props.job.grand_prix ?? null,
      thread_id: props.job.thread_id,
      require_approval: false,
      run_sync: false,
    });
    uiStore.recordJob({
      jobId: created.job_id,
      threadId: created.thread_id,
      query: trimmed,
      status: created.status,
      createdAt: new Date().toISOString(),
    });
    await router.push({
      name: "job-telemetry",
      params: { jobId: created.job_id },
    });
  } catch (err) {
    gateError.value =
      err instanceof Error ? err.message : "Failed to dispatch narrowed scope.";
  }
}
</script>

<template>
  <section
    class="pitwall-gate"
    role="region"
    aria-labelledby="pitwall-decision-heading"
  >
    <div class="gate-header">
      <span class="gate-kicker tabular-nums">
        ◆ PIT WALL DECISION // INTERRUPT ACTIVE
      </span>
      <span class="wait-timer tabular-nums">
        WAITING {{ String(Math.floor(waitSeconds / 60)).padStart(2, "0") }}:{{
          String(waitSeconds % 60).padStart(2, "0")
        }}
      </span>
    </div>

    <h2
      id="pitwall-decision-heading"
      ref="headingRef"
      tabindex="-1"
      class="gate-title"
    >
      {{ interrupt?.message ?? "Approve broad external OpenF1 retrieval before execution?" }}
    </h2>

    <p class="gate-reason">
      The planner paused before invoking external OpenF1 MCP endpoints to prevent unnecessary
      telemetry calls on thread <code class="tabular-nums">{{ job.thread_id }}</code>.
    </p>

    <div v-if="interrupt?.planned_tools?.length" class="tool-manifest">
      <div class="manifest-label">External Tools Requested ({{ interrupt.planned_tools.length }})</div>
      <ul class="tool-chips">
        <li v-for="tool in interrupt.planned_tools" :key="tool" class="tool-chip tabular-nums">
          {{ tool }}
        </li>
      </ul>
    </div>

    <div v-if="!editMode" class="scope-note-row">
      <label for="gate-comment" class="sr-only">Decision note</label>
      <input
        id="gate-comment"
        v-model="scopeNote"
        type="text"
        class="gate-input"
        placeholder="Optional pit-wall note (e.g. focus on Norris vs Leclerc pit window)"
      />
    </div>

    <div v-else class="edit-scope-box">
      <label for="scoped-query-input" class="manifest-label">
        Narrow Research Scope (cancels broad pass &amp; dispatches scoped run on same thread)
      </label>
      <textarea
        id="scoped-query-input"
        v-model="scopedQuery"
        rows="2"
        class="gate-input"
      />
    </div>

    <p v-if="gateError" class="gate-error" role="alert">{{ gateError }}</p>

    <div class="gate-actions">
      <button
        type="button"
        class="btn btn-approve"
        :disabled="resumeMutation.isPending.value || createMutation.isPending.value"
        @click="editMode ? handleScopedDispatch() : handleResume(true)"
      >
        {{ editMode ? "Run Narrowed Scope" : "Approve & Retrieve" }}
      </button>
      <button
        type="button"
        class="btn"
        :disabled="resumeMutation.isPending.value || createMutation.isPending.value"
        @click="editMode = !editMode"
      >
        {{ editMode ? "Cancel Edit" : "Edit Scope" }}
      </button>
      <button
        type="button"
        class="btn btn-reject"
        :disabled="resumeMutation.isPending.value || createMutation.isPending.value"
        @click="handleResume(false)"
      >
        Reject
      </button>
    </div>
  </section>
</template>

<style scoped>
.pitwall-gate {
  padding: var(--space-5);
  border-radius: var(--radius-lg);
  border: 1px solid var(--sector-yellow);
  background: linear-gradient(
    180deg,
    var(--sector-yellow-bg),
    var(--bg-surface-solid) 65%
  );
  box-shadow: var(--shadow-panel);
}

.gate-header {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: var(--space-2);
  margin-bottom: var(--space-2);
}

.gate-kicker {
  font-size: var(--text-xs);
  font-weight: 700;
  color: var(--sector-yellow);
  letter-spacing: 0.06em;
}

.wait-timer {
  font-size: var(--text-xs);
  color: var(--sector-yellow);
  font-weight: 700;
}

.gate-title:focus {
  outline: none;
  box-shadow: none;
}

.gate-title {
  margin: 0 0 var(--space-2);
  font-size: var(--text-xl);
  outline: none;
}

.gate-reason {
  margin: 0 0 var(--space-4);
  font-size: var(--text-sm);
  color: var(--text-secondary);
}

.tool-manifest {
  margin-bottom: var(--space-4);
}

.manifest-label {
  display: block;
  font-size: var(--text-2xs);
  text-transform: uppercase;
  letter-spacing: 0.06em;
  color: var(--text-muted);
  margin-bottom: var(--space-2);
}

.tool-chips {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}

.tool-chip {
  padding: 0.2rem 0.55rem;
  border-radius: var(--radius-xs);
  background: var(--bg-elevated);
  border: 1px solid var(--border-strong);
  font-size: var(--text-xs);
}

.scope-note-row,
.edit-scope-box {
  margin-bottom: var(--space-4);
}

.gate-input {
  width: 100%;
  padding: var(--space-2) var(--space-3);
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-strong);
  background: var(--bg-canvas);
  color: var(--text-primary);
  font-family: var(--font-display);
  font-size: var(--text-sm);
}

.gate-error {
  margin: 0 0 var(--space-3);
  color: var(--sector-red);
  font-size: var(--text-xs);
  font-weight: 600;
}

.gate-actions {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}
</style>
