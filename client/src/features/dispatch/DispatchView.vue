<script setup lang="ts">
import { ref } from "vue";
import { useRouter } from "vue-router";
import StatusBadge from "@/components/StatusBadge.vue";
import { useCreateResearchMutation } from "@/queries/researchQueries";
import { useUiStore } from "@/stores/uiStore";

const router = useRouter();
const uiStore = useUiStore();
const createMutation = useCreateResearchMutation();

const query = ref("");
const season = ref<number | undefined>(2024);
const grandPrix = ref("Abu Dhabi");
const threadId = ref("");
const requireApproval = ref(true);
const formError = ref<string | null>(null);

const lookupJobId = ref("");
const lookupThreadId = ref("");

async function handleSubmit(): Promise<void> {
  formError.value = null;
  const trimmedQuery = query.value.trim();
  if (trimmedQuery.length < 3) {
    formError.value = "Research question must be at least 3 characters.";
    return;
  }
  if (season.value !== undefined && (season.value < 2023 || season.value > 2026)) {
    formError.value = "Supported OpenF1 telemetry seasons are 2023 through 2026.";
    return;
  }

  try {
    const res = await createMutation.mutateAsync({
      query: trimmedQuery,
      season: season.value ?? null,
      grand_prix: grandPrix.value.trim() || null,
      thread_id: threadId.value.trim() || null,
      require_approval: requireApproval.value,
      run_sync: false,
    });
    uiStore.recordJob({
      jobId: res.job_id,
      threadId: res.thread_id,
      query: trimmedQuery,
      createdAt: new Date().toISOString(),
    });
    if (res.interrupt) {
      uiStore.setInterruptPayload(res.job_id, res.interrupt);
    }
    await router.push({ name: "job-telemetry", params: { jobId: res.job_id } });
  } catch (err) {
    formError.value =
      err instanceof Error ? err.message : "Failed to dispatch research job.";
  }
}

function goToJob(): void {
  const id = lookupJobId.value.trim();
  if (id) {
    void router.push({ name: "job-telemetry", params: { jobId: id } });
  }
}

function goToThread(): void {
  const id = lookupThreadId.value.trim();
  if (id) {
    void router.push({ name: "thread-history", params: { threadId: id } });
  }
}
</script>

<template>
  <div class="dispatch-grid">
    <section class="card dispatch-panel" aria-labelledby="dispatch-heading">
      <div class="panel-header">
        <span class="kicker">RACE CONTROL // NEW TELEMETRY BRIEF</span>
        <h1 id="dispatch-heading" class="panel-title">Dispatch Research Job</h1>
      </div>

      <form class="dispatch-form" @submit.prevent="handleSubmit">
        <div class="field">
          <label for="query-input" class="field-label">Research Question *</label>
          <textarea
            id="query-input"
            v-model="query"
            rows="3"
            class="input-control"
            placeholder="Compare McLaren and Ferrari pit strategies at the 2024 Abu Dhabi GP"
            required
          />
        </div>

        <div class="field-row">
          <div class="field">
            <label for="season-input" class="field-label">Season (2023–2026)</label>
            <input
              id="season-input"
              v-model.number="season"
              type="number"
              min="2023"
              max="2026"
              class="input-control tabular-nums"
            />
          </div>

          <div class="field">
            <label for="gp-input" class="field-label">Grand Prix</label>
            <input
              id="gp-input"
              v-model="grandPrix"
              type="text"
              maxlength="150"
              class="input-control"
              placeholder="Abu Dhabi"
            />
          </div>
        </div>

        <div class="field">
          <label for="thread-input" class="field-label">
            Conversation Thread ID (optional — links follow-up research)
          </label>
          <input
            id="thread-input"
            v-model="threadId"
            type="text"
            maxlength="255"
            class="input-control tabular-nums"
            placeholder="Leave blank to generate a stable thread ID"
          />
        </div>

        <label class="checkbox-row">
          <input v-model="requireApproval" type="checkbox" />
          <span>Require pit-wall approval before external OpenF1 retrieval</span>
        </label>

        <p v-if="formError" class="form-error" role="alert">
          ✕ {{ formError }}
        </p>

        <div class="form-actions">
          <button
            type="submit"
            class="btn btn-primary"
            :disabled="createMutation.isPending.value"
          >
            {{ createMutation.isPending.value ? "Dispatching..." : "Dispatch to Queue" }}
          </button>
        </div>
      </form>
    </section>

    <aside class="side-stack">
      <section class="card" aria-labelledby="lookup-heading">
        <h2 id="lookup-heading" class="side-title">Direct Telemetry Lookup</h2>

        <form class="lookup-form" @submit.prevent="goToJob">
          <label for="lookup-job" class="field-label">Job UUID</label>
          <div class="lookup-row">
            <input
              id="lookup-job"
              v-model="lookupJobId"
              type="text"
              class="input-control tabular-nums"
              placeholder="bf1763a8-0a57-4e9e-b4f4-2f5596e5a815"
            />
            <button type="submit" class="btn">Track</button>
          </div>
        </form>

        <form class="lookup-form" @submit.prevent="goToThread">
          <label for="lookup-thread" class="field-label">Thread ID</label>
          <div class="lookup-row">
            <input
              id="lookup-thread"
              v-model="lookupThreadId"
              type="text"
              class="input-control tabular-nums"
              placeholder="thread-..."
            />
            <button type="submit" class="btn">History</button>
          </div>
        </form>
      </section>

      <section class="card" aria-labelledby="recent-heading">
        <h2 id="recent-heading" class="side-title">Session Timing Tower</h2>
        <p v-if="uiStore.recentJobs.length === 0" class="muted-note">
          Jobs dispatched during this browser session will appear here for quick access.
        </p>
        <ul v-else class="recent-list">
          <li v-for="entry in uiStore.recentJobs" :key="entry.jobId" class="recent-item">
            <RouterLink
              :to="{ name: 'job-telemetry', params: { jobId: entry.jobId } }"
              class="recent-link"
            >
              <span class="recent-query">{{ entry.query }}</span>
              <span class="recent-meta tabular-nums">
                <StatusBadge status="queued" />
                <span>{{ entry.jobId.slice(0, 8) }}</span>
              </span>
            </RouterLink>
          </li>
        </ul>
      </section>
    </aside>
  </div>
</template>

<style scoped>
.dispatch-grid {
  display: grid;
  gap: var(--space-5);
  grid-template-columns: 1fr;
}

@media (min-width: 960px) {
  .dispatch-grid {
    grid-template-columns: 1.45fr 1fr;
    align-items: start;
  }
}

.kicker {
  display: block;
  font-family: var(--font-mono);
  font-size: var(--text-xs);
  color: var(--accent-secondary);
  letter-spacing: 0.08em;
  margin-bottom: var(--space-1);
}

.panel-title {
  margin: 0 0 var(--space-4);
  font-size: var(--text-2xl);
}

.dispatch-form {
  display: grid;
  gap: var(--space-4);
}

.field {
  display: grid;
  gap: var(--space-1);
}

.field-row {
  display: grid;
  gap: var(--space-3);
  grid-template-columns: 1fr;
}

@media (min-width: 560px) {
  .field-row {
    grid-template-columns: 140px 1fr;
  }
}

.field-label {
  font-size: var(--text-xs);
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  color: var(--text-secondary);
}

.input-control {
  width: 100%;
  padding: var(--space-2) var(--space-3);
  border-radius: var(--radius-md);
  border: 1px solid var(--border-strong);
  background: var(--bg-canvas);
  color: var(--text-primary);
  font-family: inherit;
  font-size: var(--text-sm);
}

.checkbox-row {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  font-size: var(--text-sm);
  color: var(--text-secondary);
  cursor: pointer;
}

.form-error {
  margin: 0;
  padding: var(--space-2) var(--space-3);
  border-radius: var(--radius-md);
  border: 1px solid var(--status-red);
  background: var(--status-red-bg);
  color: var(--status-red);
  font-size: var(--text-sm);
  font-weight: 600;
}

.side-stack {
  display: grid;
  gap: var(--space-4);
}

.side-title {
  margin: 0 0 var(--space-3);
  font-size: var(--text-lg);
}

.lookup-form {
  display: grid;
  gap: var(--space-1);
  margin-bottom: var(--space-3);
}

.lookup-row {
  display: flex;
  gap: var(--space-2);
}

.muted-note {
  margin: 0;
  color: var(--text-muted);
  font-size: var(--text-sm);
}

.recent-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  gap: var(--space-2);
}

.recent-link {
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
  padding: var(--space-2) var(--space-3);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-md);
  background: var(--bg-row-alt);
  color: var(--text-primary);
}

.recent-link:hover {
  border-color: var(--border-strong);
  text-decoration: none;
}

.recent-query {
  font-size: var(--text-sm);
  font-weight: 500;
}

.recent-meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: var(--text-xs);
  color: var(--text-muted);
}
</style>
