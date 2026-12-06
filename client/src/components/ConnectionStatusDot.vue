<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from "vue";
import { useHealthQuery } from "@/queries/researchQueries";

export type ConnectionState = "healthy" | "reconnecting" | "degraded" | "offline";

const browserOnline = ref(
  typeof navigator !== "undefined" ? navigator.onLine : true
);

const healthQuery = useHealthQuery();

function syncBrowserOnline(): void {
  browserOnline.value =
    typeof navigator !== "undefined" ? navigator.onLine : true;
}

onMounted(() => {
  if (typeof window !== "undefined") {
    window.addEventListener("online", syncBrowserOnline);
    window.addEventListener("offline", syncBrowserOnline);
  }
});

onUnmounted(() => {
  if (typeof window !== "undefined") {
    window.removeEventListener("online", syncBrowserOnline);
    window.removeEventListener("offline", syncBrowserOnline);
  }
});

const statusMeta = computed<{
  state: ConnectionState;
  label: string;
  tooltip: string;
  showLabel: boolean;
}>(() => {
  if (!browserOnline.value) {
    return {
      state: "offline",
      label: "Offline",
      tooltip: "Network offline — check your connection",
      showLabel: true,
    };
  }

  if (healthQuery.failureCount.value > 0 && healthQuery.isFetching.value) {
    return {
      state: "reconnecting",
      label: "Reconnecting...",
      tooltip: "Reconnecting to ApexMind API...",
      showLabel: true,
    };
  }

  if (healthQuery.isError.value) {
    return {
      state: "offline",
      label: "Offline",
      tooltip: "ApexMind API unreachable",
      showLabel: true,
    };
  }

  if (healthQuery.data.value && healthQuery.data.value.database !== "connected") {
    return {
      state: "degraded",
      label: "Degraded",
      tooltip: `System degraded — database status: ${healthQuery.data.value.database}`,
      showLabel: true,
    };
  }

  return {
    state: "healthy",
    label: "Connected",
    tooltip: "Connected — telemetry and database ready",
    showLabel: false,
  };
});
</script>

<template>
  <span
    class="conn-indicator"
    :class="`is-${statusMeta.state}`"
    role="status"
    aria-live="polite"
    :title="statusMeta.tooltip"
    :aria-label="`Connection status: ${statusMeta.label}`"
  >
    <span class="conn-dot" aria-hidden="true" />
    <svg
      v-if="statusMeta.state === 'reconnecting'"
      class="conn-icon"
      viewBox="0 0 16 16"
      width="12"
      height="12"
      aria-hidden="true"
    >
      <path
        d="M13 8a5 5 0 0 1-8.5 3.5M3 8a5 5 0 0 1 8.5-3.5M11.8 2.2v2.6H9.2M4.2 13.8v-2.6h2.6"
        fill="none"
        stroke="currentColor"
        stroke-width="1.5"
        stroke-linecap="round"
        stroke-linejoin="round"
      />
    </svg>
    <svg
      v-else-if="statusMeta.state === 'degraded'"
      class="conn-icon"
      viewBox="0 0 16 16"
      width="12"
      height="12"
      aria-hidden="true"
    >
      <path
        d="M8 2.2 14.2 13.2H1.8Z"
        fill="none"
        stroke="currentColor"
        stroke-width="1.4"
        stroke-linejoin="round"
      />
      <path d="M8 6.3v3.3M8 11.4v.2" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" />
    </svg>
    <svg
      v-else-if="statusMeta.state === 'offline'"
      class="conn-icon"
      viewBox="0 0 16 16"
      width="12"
      height="12"
      aria-hidden="true"
    >
      <circle cx="8" cy="8" r="5.5" fill="none" stroke="currentColor" stroke-width="1.4" />
      <path d="m4.2 11.8 7.6-7.6" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" />
    </svg>
    <span v-if="statusMeta.showLabel" class="conn-label">{{ statusMeta.label }}</span>
    <span v-else class="sr-only">{{ statusMeta.label }}</span>
  </span>
</template>

<style scoped>
.conn-indicator {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  font-size: var(--text-xs);
  font-weight: 600;
  line-height: 1;
  color: var(--text-muted);
  user-select: none;
}

.conn-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  flex-shrink: 0;
  background: var(--sector-green);
}

.is-healthy .conn-dot {
  animation: dot-breathe 3.2s ease-in-out infinite;
}

.is-reconnecting {
  color: var(--sector-yellow);
  padding: 0.2rem 0.5rem;
  border-radius: var(--radius-xs);
  background: var(--sector-yellow-bg);
}

.is-reconnecting .conn-dot {
  background: var(--sector-yellow);
  animation: live-pulse 1.3s ease-in-out infinite;
}

.is-degraded {
  color: var(--sector-yellow);
  padding: 0.2rem 0.5rem;
  border-radius: var(--radius-xs);
  background: var(--sector-yellow-bg);
}

.is-degraded .conn-dot {
  background: var(--sector-yellow);
}

.is-offline {
  color: var(--sector-red);
  padding: 0.2rem 0.5rem;
  border-radius: var(--radius-xs);
  background: var(--sector-red-bg);
}

.is-offline .conn-dot {
  background: var(--sector-red);
}

.conn-icon {
  flex-shrink: 0;
}

.conn-label {
  white-space: nowrap;
}

@keyframes dot-breathe {
  0%,
  100% {
    opacity: 0.92;
    transform: scale(1);
  }
  50% {
    opacity: 0.52;
    transform: scale(0.9);
  }
}

@media (prefers-reduced-motion: reduce) {
  .is-healthy .conn-dot,
  .is-reconnecting .conn-dot {
    animation: none;
  }
}
</style>
