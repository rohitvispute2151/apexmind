<script setup lang="ts">
import { computed } from "vue";

const props = withDefaults(
  defineProps<{
    isLoading: boolean;
    isError: boolean;
    isEmpty?: boolean;
    isStale?: boolean;
    isFetching?: boolean;
    errorMessage?: string;
    dataUpdatedAt?: number;
    emptyTitle?: string;
    emptyMessage?: string;
  }>(),
  {
    isEmpty: false,
    isStale: false,
    isFetching: false,
    errorMessage: "Unable to load telemetry data.",
    dataUpdatedAt: 0,
    emptyTitle: "No telemetry records found",
    emptyMessage: "No matching records were returned for this query.",
  }
);

defineEmits<{
  retry: [];
}>();

const formattedUpdatedAt = computed(() => {
  if (!props.dataUpdatedAt) return "Never";
  return new Date(props.dataUpdatedAt).toLocaleTimeString([], {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
});
</script>

<template>
  <section class="state-shell" :aria-busy="isLoading">
    <!-- 1. Loading State (Skeletons) -->
    <div v-if="isLoading" class="card loading-state" role="status" aria-label="Loading">
      <div class="skeleton sk-title" />
      <div class="skeleton sk-line" />
      <div class="skeleton sk-line short" />
      <div class="skeleton sk-block" />
    </div>

    <!-- 2. Error State (with Retry) -->
    <div v-else-if="isError" class="card error-state" role="alert">
      <div class="error-header">
        <span class="error-flag" aria-hidden="true">✕ TELEMETRY FAULT</span>
        <span class="tabular-nums updated-label">Last synced: {{ formattedUpdatedAt }}</span>
      </div>
      <p class="error-text">{{ errorMessage }}</p>
      <button type="button" class="btn btn-primary" @click="$emit('retry')">
        Retry Request
      </button>
    </div>

    <!-- 3. Empty State -->
    <div v-else-if="isEmpty" class="card empty-state" role="status">
      <h2 class="empty-title">{{ emptyTitle }}</h2>
      <p class="empty-message">{{ emptyMessage }}</p>
      <slot name="empty-action" />
    </div>

    <!-- 4 & 5. Stale Banner + Success Content -->
    <div v-else class="success-wrapper">
      <div
        v-if="isStale || isFetching"
        class="stale-bar"
        role="status"
        aria-live="polite"
      >
        <span>
          <strong v-if="isStale">◆ STALE DATA</strong>
          <strong v-else>▲ SYNCING</strong>
          · Last updated <span class="tabular-nums">{{ formattedUpdatedAt }}</span>
        </span>
        <button type="button" class="btn btn-compact" @click="$emit('retry')">
          Refresh
        </button>
      </div>
      <slot />
    </div>
  </section>
</template>

<style scoped>
.loading-state {
  display: grid;
  gap: var(--space-3);
}

.sk-title {
  height: 1.5rem;
  width: 45%;
}

.sk-line {
  height: 1rem;
  width: 90%;
}

.sk-line.short {
  width: 65%;
}

.sk-block {
  height: 6rem;
  width: 100%;
}

.error-state {
  border-color: var(--status-red);
  background: var(--status-red-bg);
}

.error-header {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: var(--space-2);
  margin-bottom: var(--space-2);
}

.error-flag {
  font-family: var(--font-mono);
  font-size: var(--text-xs);
  font-weight: 700;
  color: var(--status-red);
}

.error-text {
  margin: 0 0 var(--space-4);
  color: var(--text-primary);
}

.empty-state {
  text-align: center;
  padding: var(--space-8) var(--space-4);
}

.empty-title {
  margin: 0 0 var(--space-2);
  font-size: var(--text-lg);
}

.empty-message {
  margin: 0 0 var(--space-4);
  color: var(--text-secondary);
}

.stale-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-2);
  padding: var(--space-2) var(--space-3);
  margin-bottom: var(--space-3);
  border-radius: var(--radius-md);
  border: 1px solid var(--status-yellow);
  background: var(--status-yellow-bg);
  font-size: var(--text-xs);
  color: var(--text-primary);
}

.btn-compact {
  min-height: 30px;
  padding: 0.2rem 0.6rem;
  font-size: var(--text-xs);
}

.updated-label {
  font-size: var(--text-xs);
  color: var(--text-secondary);
}
</style>
