<script setup lang="ts">
import { computed } from "vue";
import type { JobStatus } from "@/api/schemas";

const props = defineProps<{
  status: JobStatus;
}>();

interface StatusVisual {
  label: string;
  glyph: string;
  toneClass: string;
  pulse: boolean;
}

const STATUS_MAP: Record<JobStatus, StatusVisual> = {
  queued: {
    label: "QUEUED",
    glyph: "●",
    toneClass: "tone-neutral",
    pulse: false,
  },
  running: {
    label: "RUNNING",
    glyph: "▲",
    toneClass: "tone-amber",
    pulse: true,
  },
  waiting_for_approval: {
    label: "APPROVAL",
    glyph: "◆",
    toneClass: "tone-yellow",
    pulse: false,
  },
  completed: {
    label: "COMPLETED",
    glyph: "✓",
    toneClass: "tone-green",
    pulse: false,
  },
  failed: {
    label: "FAILED",
    glyph: "✕",
    toneClass: "tone-red",
    pulse: false,
  },
  cancelled: {
    label: "CANCELLED",
    glyph: "■",
    toneClass: "tone-red",
    pulse: false,
  },
};

const visual = computed(() => STATUS_MAP[props.status]);
</script>

<template>
  <span
    class="status-badge"
    :class="[visual.toneClass, { 'is-live': visual.pulse }]"
    :aria-label="`Job status: ${visual.label}`"
  >
    <span class="badge-glyph" aria-hidden="true">{{ visual.glyph }}</span>
    <span class="badge-label">{{ visual.label }}</span>
  </span>
</template>

<style scoped>
.status-badge {
  display: inline-flex;
  align-items: center;
  gap: 0.375rem;
  padding: 0.2rem 0.6rem;
  border-radius: var(--radius-sm);
  font-family: var(--font-mono);
  font-size: var(--text-xs);
  font-weight: 700;
  letter-spacing: 0.05em;
  border: 1px solid currentColor;
  white-space: nowrap;
}

.tone-neutral {
  color: var(--status-neutral);
  background: var(--status-neutral-bg);
}

.tone-amber {
  color: var(--status-amber);
  background: var(--status-amber-bg);
}

.tone-yellow {
  color: var(--status-yellow);
  background: var(--status-yellow-bg);
}

.tone-green {
  color: var(--status-green);
  background: var(--status-green-bg);
}

.tone-red {
  color: var(--status-red);
  background: var(--status-red-bg);
}

.is-live .badge-glyph {
  animation: live-pulse 1.8s infinite ease-in-out;
}
</style>
