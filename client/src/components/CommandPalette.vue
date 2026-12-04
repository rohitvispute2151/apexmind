<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from "vue";
import { useRouter } from "vue-router";
import { useUiStore } from "@/stores/uiStore";

const router = useRouter();
const uiStore = useUiStore();
const inputRef = ref<HTMLInputElement | null>(null);
const queryText = ref("");

const UUID_REGEX =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

interface PaletteAction {
  id: string;
  label: string;
  hint: string;
  run: () => void;
}

const actions = computed<PaletteAction[]>(() => {
  const q = queryText.value.trim();
  const list: PaletteAction[] = [];

  if (UUID_REGEX.test(q)) {
    list.push({
      id: "jump-uuid",
      label: `Open Job ${q.slice(0, 8)}…`,
      hint: "Job UUID",
      run: () => {
        uiStore.closeCommandPalette();
        void router.push({ name: "job-telemetry", params: { jobId: q } });
      },
    });
  }

  if (q.length >= 2 && !UUID_REGEX.test(q)) {
    list.push({
      id: "open-thread",
      label: `Open Thread "${q}"`,
      hint: "Thread History",
      run: () => {
        uiStore.closeCommandPalette();
        void router.push({ name: "thread-history", params: { threadId: q } });
      },
    });
  }

  list.push({
    id: "new-question",
    label: "New Research Question",
    hint: "Dispatch",
    run: () => {
      uiStore.closeCommandPalette();
      void router.push({ name: "dispatch" }).then(() => {
        const el = document.getElementById("composer-prompt");
        el?.focus();
      });
    },
  });

  list.push({
    id: "toggle-theme",
    label: `Switch to ${uiStore.theme === "dark" ? "Light" : "Dark"} Theme`,
    hint: "Appearance",
    run: () => {
      uiStore.toggleTheme();
      uiStore.closeCommandPalette();
    },
  });

  for (const job of uiStore.recentJobs.slice(0, 5)) {
    if (
      !q ||
      job.query.toLowerCase().includes(q.toLowerCase()) ||
      job.jobId.includes(q) ||
      job.threadId.includes(q)
    ) {
      list.push({
        id: `job-${job.jobId}`,
        label: job.query,
        hint: `Job ${job.jobId.slice(0, 8)}`,
        run: () => {
          uiStore.closeCommandPalette();
          void router.push({
            name: "job-telemetry",
            params: { jobId: job.jobId },
          });
        },
      });
    }
  }

  return list;
});

function handleKeydown(e: KeyboardEvent): void {
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
    e.preventDefault();
    if (uiStore.commandPaletteOpen) {
      uiStore.closeCommandPalette();
    } else {
      uiStore.openCommandPalette();
    }
  } else if (e.key === "Escape" && uiStore.commandPaletteOpen) {
    e.preventDefault();
    uiStore.closeCommandPalette();
  }
}

function executeFirst(): void {
  const first = actions.value[0];
  if (first) {
    first.run();
  }
}

watch(
  () => uiStore.commandPaletteOpen,
  async (open) => {
    if (open) {
      queryText.value = "";
      await nextTick();
      inputRef.value?.focus();
    }
  }
);

onMounted(() => window.addEventListener("keydown", handleKeydown));
onUnmounted(() => window.removeEventListener("keydown", handleKeydown));
</script>

<template>
  <Teleport to="body">
    <div
      v-if="uiStore.commandPaletteOpen"
      class="palette-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label="Global Command Palette"
      @click.self="uiStore.closeCommandPalette()"
    >
      <div class="palette-box">
        <div class="palette-input-row">
          <svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true">
            <circle cx="7" cy="7" r="5" fill="none" stroke="currentColor" stroke-width="1.6" />
            <path d="M11 11 L14.5 14.5" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" />
          </svg>
          <label for="cmd-palette-input" class="sr-only">
            Command, Job UUID, or Thread ID
          </label>
          <input
            id="cmd-palette-input"
            ref="inputRef"
            v-model="queryText"
            type="text"
            class="palette-input"
            placeholder="Paste a Job UUID, Thread ID, or choose a command..."
            @keydown.enter.prevent="executeFirst"
          />
          <button
            type="button"
            class="esc-chip tabular-nums"
            @click="uiStore.closeCommandPalette()"
          >
            ESC
          </button>
        </div>

        <ul class="palette-list" role="listbox">
          <li v-for="action in actions" :key="action.id">
            <button
              type="button"
              class="palette-item"
              @click="action.run()"
            >
              <span class="item-label">{{ action.label }}</span>
              <span class="item-hint tabular-nums">{{ action.hint }}</span>
            </button>
          </li>
        </ul>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.palette-backdrop {
  position: fixed;
  inset: 0;
  z-index: 90;
  background: var(--bg-overlay);
  backdrop-filter: blur(8px);
  display: flex;
  justify-content: center;
  align-items: flex-start;
  padding: 12vh var(--space-4) var(--space-4);
}

.palette-box {
  width: 100%;
  max-width: 600px;
  background: var(--bg-surface-solid);
  border: 1px solid var(--border-luminous);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-panel), var(--accent-live-glow);
  overflow: hidden;
}

.palette-input-row {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  padding: var(--space-3) var(--space-4);
  border-bottom: 1px solid var(--border-hairline);
  color: var(--accent-live);
}

.palette-input {
  flex: 1;
  border: 0;
  background: transparent;
  color: var(--text-primary);
  font-family: var(--font-display);
  font-size: var(--text-base);
  outline: none;
}

.esc-chip {
  padding: 0.15rem 0.45rem;
  border-radius: var(--radius-xs);
  border: 1px solid var(--border-strong);
  background: var(--bg-elevated);
  color: var(--text-muted);
  font-size: var(--text-2xs);
  cursor: pointer;
}

.palette-list {
  list-style: none;
  margin: 0;
  padding: var(--space-2);
  max-height: 340px;
  overflow-y: auto;
}

.palette-item {
  width: 100%;
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: var(--space-3);
  padding: var(--space-2) var(--space-3);
  border: 0;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--text-primary);
  text-align: left;
  cursor: pointer;
  font-family: var(--font-display);
  font-size: var(--text-sm);
}

.palette-item:hover,
.palette-item:focus-visible {
  background: var(--accent-live-bg);
}

.item-label {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.item-hint {
  font-size: var(--text-2xs);
  color: var(--text-muted);
  flex-shrink: 0;
}
</style>
