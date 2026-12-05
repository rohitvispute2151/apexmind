<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from "vue";
import type { JobStatus } from "@/api/schemas";

const props = withDefaults(
  defineProps<{
    status: JobStatus;
    progress: number;
    retryCount?: number;
    startedAt?: string | null;
    completedAt?: string | null;
    createdAt: string;
  }>(),
  {
    retryCount: 0,
    startedAt: null,
    completedAt: null,
  }
);

const nowMs = ref(Date.now());
let timerId: ReturnType<typeof setInterval> | null = null;

onMounted(() => {
  timerId = setInterval(() => {
    nowMs.value = Date.now();
  }, 1000);
});

onUnmounted(() => {
  if (timerId !== null) clearInterval(timerId);
});

const elapsedText = computed(() => {
  const startIso = props.startedAt ?? props.createdAt;
  const start = Date.parse(startIso);
  const end = props.completedAt ? Date.parse(props.completedAt) : nowMs.value;
  if (Number.isNaN(start) || Number.isNaN(end)) return "00:00";
  const sec = Math.max(0, Math.floor((end - start) / 1000));
  const m = String(Math.floor(sec / 60)).padStart(2, "0");
  const s = String(sec % 60).padStart(2, "0");
  return `${m}:${s}`;
});

type StageState = "done" | "active" | "waiting" | "error" | "pending";

interface StageItem {
  id: string;
  label: string;
  sector: string;
  state: StageState;
}

const stages = computed<StageItem[]>(() => {
  const st = props.status;
  const p = props.progress;

  let activeIdx = 0;
  if (st === "queued") {
    if (p >= 65) activeIdx = 4;
    else if (p >= 25) activeIdx = 2;
    else if (props.retryCount > 0 && p >= 10) activeIdx = 1;
    else activeIdx = 0;
  } else if (st === "waiting_for_approval") activeIdx = 2;
  else if (st === "completed") activeIdx = 5;
  else if (st === "running") {
    if (p < 25) activeIdx = 1;
    else if (p < 65) activeIdx = 3;
    else activeIdx = 4;
  } else if (st === "failed" || st === "cancelled") {
    activeIdx = p >= 25 ? 3 : 2;
  }

  const defs = [
    { id: "queued", label: "Queued", sector: "S1" },
    { id: "planning", label: "Planning", sector: "S2" },
    { id: "approval", label: "Pit-Wall Gate", sector: "S3" },
    { id: "retrieving", label: "Retrieving", sector: "S4" },
    { id: "synthesising", label: "Synthesising", sector: "S5" },
    { id: "done", label: "Done", sector: "S6" },
  ];

  return defs.map((d, idx) => {
    let state: StageState = "pending";
    if (st === "completed") {
      state = "done";
    } else if ((st === "failed" || st === "cancelled") && idx === activeIdx) {
      state = "error";
    } else if (st === "waiting_for_approval" && idx === 2) {
      state = "waiting";
    } else if (idx < activeIdx) {
      state = "done";
    } else if (idx === activeIdx) {
      state = "active";
    }
    return { ...d, state };
  });
});
</script>

<template>
  <section class="stage-strip hud-panel" aria-label="Agent pipeline stage timeline">
    <div class="strip-head">
      <span class="strip-title tabular-nums">SECTOR TIMELINE // {{ progress }}%</span>
      <span class="elapsed-clock tabular-nums" aria-label="Elapsed job duration">
        ELAPSED {{ elapsedText }}
      </span>
    </div>

    <ol class="sector-track">
      <li
        v-for="(stage, idx) in stages"
        :key="stage.id"
        class="sector-node"
        :class="`is-${stage.state}`"
      >
        <div class="node-top">
          <span class="sector-code tabular-nums">{{ stage.sector }}</span>
          <span
            v-if="idx < stages.length - 1"
            class="trace-line"
            :class="{ filled: stage.state === 'done' }"
            aria-hidden="true"
          />
        </div>
        <div class="node-label">{{ stage.label }}</div>
      </li>
    </ol>
  </section>
</template>

<style scoped>
.stage-strip {
  padding: var(--space-4);
}

.strip-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: var(--space-3);
  font-size: var(--text-xs);
}

.strip-title {
  color: var(--text-secondary);
  font-weight: 700;
  letter-spacing: 0.06em;
}

.elapsed-clock {
  color: var(--accent-live);
  font-weight: 700;
}

.sector-track {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  gap: var(--space-2);
  grid-template-columns: minmax(0, 1fr);
  min-width: 0;
}

@media (min-width: 680px) {
  .sector-track {
    grid-template-columns: repeat(6, minmax(0, 1fr));
  }
}

.sector-node {
  padding: var(--space-2) var(--space-3);
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-hairline);
  background: var(--bg-row-alt);
  min-width: 0;
  transition:
    border-color var(--motion-base) var(--ease-telemetry),
    background-color var(--motion-base) var(--ease-telemetry),
    box-shadow var(--motion-base) var(--ease-telemetry);
}

.node-top {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  margin-bottom: 0.25rem;
}

.sector-code {
  font-size: var(--text-2xs);
  font-weight: 700;
  color: var(--text-muted);
}

.trace-line {
  flex: 1;
  height: 2px;
  background: var(--border-hairline);
  transform-origin: left center;
  transition: background-color var(--motion-base) var(--ease-telemetry);
}

.trace-line.filled {
  background: var(--sector-green);
}

.node-label {
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--text-secondary);
}

.is-done {
  border-color: var(--sector-green);
}
.is-done .sector-code {
  color: var(--sector-green);
}
.is-done .node-label {
  color: var(--text-primary);
}

.is-active {
  border-color: var(--accent-live);
  box-shadow: var(--accent-live-glow);
}
.is-active .sector-code,
.is-active .node-label {
  color: var(--accent-live);
}

.is-waiting {
  border-color: var(--sector-yellow);
  background: var(--sector-yellow-bg);
}
.is-waiting .sector-code,
.is-waiting .node-label {
  color: var(--sector-yellow);
}

.is-error {
  border-color: var(--sector-red);
  background: var(--sector-red-bg);
}
.is-error .sector-code,
.is-error .node-label {
  color: var(--sector-red);
}
</style>
