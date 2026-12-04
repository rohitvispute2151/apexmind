<script setup lang="ts">
import { computed } from "vue";
import type { JobStatus } from "@/api/schemas";

const props = defineProps<{
  status: JobStatus;
}>();

interface StatusMeta {
  label: string;
  toneClass: string;
  pulse: boolean;
  icon: "dot" | "play" | "diamond" | "check" | "cross" | "square";
}

const STATUS_MAP: Record<JobStatus, StatusMeta> = {
  queued: { label: "QUEUED", toneClass: "tone-neutral", pulse: false, icon: "dot" },
  running: { label: "RUNNING", toneClass: "tone-live", pulse: true, icon: "play" },
  waiting_for_approval: {
    label: "PIT WALL GATE",
    toneClass: "tone-yellow",
    pulse: true,
    icon: "diamond",
  },
  completed: { label: "SECTOR DONE", toneClass: "tone-green", pulse: false, icon: "check" },
  failed: { label: "RED FLAG", toneClass: "tone-red", pulse: false, icon: "cross" },
  cancelled: { label: "ABORTED", toneClass: "tone-red", pulse: false, icon: "square" },
};

const meta = computed(() => STATUS_MAP[props.status]);
</script>

<template>
  <span
    class="status-badge"
    :class="[meta.toneClass, { 'is-live': meta.pulse }]"
    :aria-label="`Job status: ${meta.label}`"
  >
    <svg class="badge-svg" viewBox="0 0 12 12" width="11" height="11" aria-hidden="true">
      <circle v-if="meta.icon === 'dot'" cx="6" cy="6" r="3.5" fill="currentColor" />
      <polygon v-else-if="meta.icon === 'play'" points="3,2 10,6 3,10" fill="currentColor" />
      <polygon v-else-if="meta.icon === 'diamond'" points="6,1 11,6 6,11 1,6" fill="currentColor" />
      <path
        v-else-if="meta.icon === 'check'"
        d="M2.2 6.2 L4.8 8.8 L9.8 3.2"
        fill="none"
        stroke="currentColor"
        stroke-width="1.8"
        stroke-linecap="round"
        stroke-linejoin="round"
      />
      <path
        v-else-if="meta.icon === 'cross'"
        d="M3 3 L9 9 M9 3 L3 9"
        fill="none"
        stroke="currentColor"
        stroke-width="1.8"
        stroke-linecap="round"
      />
      <rect v-else x="2.5" y="2.5" width="7" height="7" rx="1" fill="currentColor" />
    </svg>
    <span>{{ meta.label }}</span>
  </span>
</template>

<style scoped>
.status-badge {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  padding: 0.18rem 0.55rem;
  border-radius: var(--radius-xs);
  font-family: var(--font-mono);
  font-size: var(--text-2xs);
  font-weight: 700;
  letter-spacing: 0.06em;
  border: 1px solid currentColor;
  white-space: nowrap;
}

.tone-neutral {
  color: var(--sector-neutral);
  background: var(--sector-neutral-bg);
}

.tone-live {
  color: var(--accent-live);
  background: var(--accent-live-bg);
}

.tone-yellow {
  color: var(--sector-yellow);
  background: var(--sector-yellow-bg);
}

.tone-green {
  color: var(--sector-green);
  background: var(--sector-green-bg);
}

.tone-red {
  color: var(--sector-red);
  background: var(--sector-red-bg);
}

.is-live .badge-svg {
  animation: live-pulse 1.6s infinite var(--ease-telemetry);
}
</style>
