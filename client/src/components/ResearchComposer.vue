<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import { useRouter } from "vue-router";
import { ApiClientError } from "@/api/client";
import {
  useCreateResearchMutation,
  useSeasonRacesQuery,
} from "@/queries/researchQueries";
import { useAuthStore } from "@/stores/authStore";
import { useUiStore } from "@/stores/uiStore";

const props = withDefaults(
  defineProps<{
    threadId?: string | null;
    compact?: boolean;
  }>(),
  {
    threadId: null,
    compact: false,
  }
);

const router = useRouter();
const uiStore = useUiStore();
const authStore = useAuthStore();
const createMutation = useCreateResearchMutation();

const query = ref(uiStore.composerDraft || "");
const promptInputRef = ref<HTMLElement | null>(null);
const redirectingToLogin = ref(false);

onMounted(() => {
  if (uiStore.composerDraft) {
    query.value = uiStore.composerDraft;
    uiStore.composerDraft = "";
  }
});

watch(
  () => uiStore.composerDraft,
  (nextDraft) => {
    if (!nextDraft || redirectingToLogin.value) return;
    query.value = nextDraft;
    uiStore.composerDraft = "";
    promptInputRef.value?.focus();
  }
);
const season = computed<number>({
  get: () => uiStore.composerSeason,
  set: (val) => uiStore.setComposerContext({ season: val }),
});
const grandPrix = computed<string>({
  get: () => uiStore.composerGrandPrix,
  set: (val) => uiStore.setComposerContext({ grandPrix: val }),
});
const requireApproval = computed<boolean>({
  get: () => uiStore.composerRequireApproval,
  set: (val) => uiStore.setComposerContext({ requireApproval: val }),
});
const composerError = ref<string | null>(null);

const SEASONS = [2023, 2024, 2025, 2026];

const EXAMPLE_PROMPTS = [
  "How did Verstappen's Lap 14 undercut reshape McLaren's strategy in Bahrain?",
  "Compare soft vs medium tyre degradation for Ferrari and Mercedes at Silverstone.",
  "Did the Lap 32 safety car hand Norris the net lead window in Miami?",
  "Break down Russell's two-stop pace delta against Leclerc over the final 20 laps.",
];

function applyExamplePrompt(promptText: string): void {
  query.value = promptText;
  composerError.value = null;
  promptInputRef.value?.focus();
}

const seasonRacesQuery = useSeasonRacesQuery(season);
const races = computed(() => seasonRacesQuery.data.value?.races ?? []);
const pendingSeasonSwitch = ref(false);

watch(season, () => {
  pendingSeasonSwitch.value = true;
});

watch(races, (nextRaces) => {
  if (
    !pendingSeasonSwitch.value ||
    !grandPrix.value ||
    !seasonRacesQuery.isSuccess.value ||
    seasonRacesQuery.data.value?.year !== season.value ||
    nextRaces.length === 0
  ) {
    return;
  }
  const stillExists = nextRaces.some((r) => r.value === grandPrix.value);
  pendingSeasonSwitch.value = false;
  if (!stillExists) {
    grandPrix.value = "";
  }
});

async function redirectToLoginWithDraft(trimmed: string): Promise<void> {
  redirectingToLogin.value = true;
  uiStore.prefillComposerQuery(trimmed);
  if (router.hasRoute("login")) {
    await router.push({
      name: "login",
      query: { redirect: router.currentRoute.value.fullPath || "/" },
    });
    return;
  }
  redirectingToLogin.value = false;
  composerError.value = "Please sign in to dispatch a research job.";
}

async function submitPrompt(): Promise<void> {
  composerError.value = null;
  const trimmed = query.value.trim();
  if (trimmed.length < 3) {
    composerError.value = "Enter at least 3 characters to brief the race engineer.";
    return;
  }

  if (authStore.initialized && !authStore.isAuthenticated) {
    await redirectToLoginWithDraft(trimmed);
    return;
  }

  try {
    const res = await createMutation.mutateAsync({
      query: trimmed,
      season: season.value,
      grand_prix: grandPrix.value.trim() || null,
      thread_id: props.threadId || null,
      require_approval: requireApproval.value,
      run_sync: false,
    });
    uiStore.recordJob({
      jobId: res.job_id,
      threadId: res.thread_id,
      query: trimmed,
      status: res.status,
      createdAt: new Date().toISOString(),
    });
    if (res.interrupt) {
      uiStore.setInterruptPayload(res.job_id, res.interrupt);
    }
    query.value = "";
    await router.push({ name: "job-telemetry", params: { jobId: res.job_id } });
  } catch (err) {
    if (err instanceof ApiClientError && err.status === 401) {
      await redirectToLoginWithDraft(trimmed);
      return;
    }
    composerError.value =
      err instanceof Error ? err.message : "Failed to dispatch research job.";
  }
}
</script>

<template>
  <div class="composer-wrap">
    <form
      class="composer-shell"
      :class="{ 'is-compact': compact }"
      @submit.prevent="submitPrompt"
    >
      <div v-if="threadId" class="composer-top">
        <span class="composer-kicker tabular-nums">
          FOLLOW-UP // {{ threadId.slice(0, 14) }}
        </span>
        <span class="shortcut-hint tabular-nums">⌘/Ctrl+Enter to run</span>
      </div>

      <label for="composer-prompt" class="sr-only">F1 research question</label>
      <textarea
        id="composer-prompt"
        ref="promptInputRef"
        v-model="query"
        :rows="compact ? 2 : 3"
        class="composer-input"
        placeholder="Ask about race strategy, undercut windows, tyre degradation, or safety-car impact..."
        @keydown.meta.enter.prevent="submitPrompt"
        @keydown.ctrl.enter.prevent="submitPrompt"
      />

      <div class="composer-footer">
        <div class="chip-row">
          <!-- Inline Season Dropdown -->
          <div class="inline-chip inline-select-chip">
            <label for="season-select" class="chip-key">SEASON</label>
            <select
              id="season-select"
              v-model.number="season"
              class="chip-select tabular-nums"
            >
              <option v-for="yr in SEASONS" :key="yr" :value="yr">
                {{ yr }}
              </option>
            </select>
          </div>

          <!-- Inline Grand Prix Dropdown (populated from backend OpenF1 endpoint) -->
          <div class="inline-chip inline-select-chip">
            <label for="gp-select" class="chip-key">GP</label>
            <select
              id="gp-select"
              v-model="grandPrix"
              class="chip-select gp-select"
              :disabled="seasonRacesQuery.isLoading.value"
            >
              <template v-if="seasonRacesQuery.isLoading.value">
                <option value="">
                  Loading races…
                </option>
                <option v-if="grandPrix" :value="grandPrix">
                  {{ grandPrix }}
                </option>
              </template>
              <template v-else-if="seasonRacesQuery.isError.value">
                <option value="">
                  Any Grand Prix (offline)
                </option>
                <option v-if="grandPrix" :value="grandPrix">
                  {{ grandPrix }}
                </option>
              </template>
              <template v-else>
                <option value="">
                  {{ races.length > 0 ? "Any Grand Prix" : "No races found" }}
                </option>
                <option
                  v-if="grandPrix && !races.some((r) => r.value === grandPrix)"
                  :value="grandPrix"
                >
                  {{ grandPrix }}
                </option>
                <option
                  v-for="race in races"
                  :key="race.session_key"
                  :value="race.value"
                >
                  {{ race.label }}
                </option>
              </template>
            </select>
            <button
              v-if="seasonRacesQuery.isError.value"
              type="button"
              class="chip-retry"
              title="Retry loading Grand Prix list"
              @click="seasonRacesQuery.refetch()"
            >
              Retry
            </button>
          </div>
        </div>

        <div class="submit-cluster">
          <span v-if="!threadId" class="shortcut-hint tabular-nums">⌘/Ctrl+Enter</span>
          <button
            type="submit"
            class="btn btn-live"
            :disabled="createMutation.isPending.value"
          >
            {{
              createMutation.isPending.value
                ? "Dispatching…"
                : authStore.initialized && !authStore.isAuthenticated
                  ? "Sign in to Run"
                  : "Run Research"
            }}
          </button>
        </div>
      </div>

      <p v-if="composerError" class="composer-error" role="alert">
        {{ composerError }}
      </p>
    </form>

    <div
      v-if="!compact && !threadId"
      class="example-prompts"
      aria-label="Example strategy questions"
    >
      <span class="examples-label">Try an example</span>
      <div class="example-grid">
        <button
          v-for="example in EXAMPLE_PROMPTS"
          :key="example"
          type="button"
          class="example-chip"
          @click="applyExamplePrompt(example)"
        >
          {{ example }}
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.composer-shell {
  background: var(--bg-surface);
  border: 1px solid var(--border-strong);
  border-radius: var(--radius-lg);
  padding: var(--space-4);
  box-shadow: var(--shadow-panel);
  transition: border-color var(--motion-fast) var(--ease-telemetry);
  min-width: 0;
  max-width: 100%;
}

.composer-shell:focus-within {
  border-color: var(--border-luminous);
  box-shadow: var(--shadow-panel), var(--accent-live-glow);
}

.composer-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: var(--space-2);
}

.composer-kicker {
  font-size: var(--text-2xs);
  color: var(--accent-live);
  letter-spacing: 0.08em;
  font-weight: 700;
}

.shortcut-hint {
  font-size: var(--text-2xs);
  color: var(--text-muted);
}

.composer-input {
  width: 100%;
  border: 0;
  background: transparent;
  color: var(--text-primary);
  font-family: var(--font-display);
  font-size: var(--text-lg);
  line-height: 1.45;
  resize: vertical;
  outline: none;
  padding: 0;
  margin-bottom: var(--space-3);
}

.composer-input:focus,
.composer-input:focus-visible {
  outline: none;
  box-shadow: none;
}

.composer-input::placeholder {
  color: var(--text-muted);
}

.composer-footer {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: var(--space-3);
  padding-top: var(--space-3);
  border-top: 1px solid var(--border-hairline);
}

.chip-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-2);
}

.chip-wrap {
  position: relative;
}

.inline-chip {
  display: inline-flex;
  align-items: center;
  gap: 0.4rem;
  padding: 0.25rem 0.6rem;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-strong);
  background: var(--bg-elevated);
  color: var(--text-primary);
  font-family: var(--font-display);
  font-size: var(--text-xs);
  cursor: pointer;
}

.chip-key {
  font-family: var(--font-mono);
  font-size: var(--text-2xs);
  color: var(--text-muted);
}

.chip-val {
  font-weight: 700;
}

.chip-armed {
  border-color: var(--sector-yellow);
}

.chip-armed .chip-val {
  color: var(--sector-yellow);
}

.inline-select-chip {
  cursor: default;
  padding-right: 0.45rem;
}

.chip-select {
  border: 0;
  background: transparent;
  color: var(--text-primary);
  font-family: var(--font-display);
  font-size: var(--text-xs);
  font-weight: 700;
  cursor: pointer;
  outline: none;
  padding-right: 0.2rem;
}

.chip-select option {
  background: var(--bg-surface-solid);
  color: var(--text-primary);
}

.gp-select {
  max-width: min(220px, 52vw);
}

.chip-retry {
  border: 1px solid var(--border-strong);
  border-radius: var(--radius-xs);
  background: var(--bg-canvas);
  color: var(--accent-live);
  font-family: var(--font-mono);
  font-size: var(--text-2xs);
  font-weight: 700;
  padding: 0.1rem 0.35rem;
  cursor: pointer;
}

.composer-wrap {
  display: grid;
  gap: var(--space-3);
  min-width: 0;
}

.submit-cluster {
  display: inline-flex;
  align-items: center;
  gap: var(--space-3);
  margin-left: auto;
}

.example-prompts {
  display: grid;
  gap: var(--space-2);
}

.examples-label {
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--text-muted);
}

.example-grid {
  display: grid;
  gap: var(--space-2);
  grid-template-columns: 1fr;
}

@media (min-width: 640px) {
  .example-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

.example-chip {
  text-align: left;
  padding: 0.55rem 0.75rem;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-hairline);
  background: var(--bg-surface);
  color: var(--text-secondary);
  font-family: var(--font-display);
  font-size: var(--text-xs);
  line-height: 1.4;
  cursor: pointer;
  transition:
    border-color var(--motion-fast) var(--ease-telemetry),
    color var(--motion-fast) var(--ease-telemetry),
    background-color var(--motion-fast) var(--ease-telemetry);
}

.example-chip:hover {
  border-color: var(--border-luminous);
  background: var(--bg-elevated);
  color: var(--text-primary);
}

.composer-error {
  margin: var(--space-2) 0 0;
  color: var(--sector-red);
  font-size: var(--text-xs);
  font-weight: 600;
}
</style>
