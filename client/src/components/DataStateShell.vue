<script setup lang="ts">
import { computed } from "vue";

const props = withDefaults(
  defineProps<{
    isLoading: boolean;
    isError: boolean;
    isEmpty?: boolean;
    isStale?: boolean;
    isFetching?: boolean;
    hideStripSkeleton?: boolean;
    errorMessage?: string;
    dataUpdatedAt?: number;
    emptyTitle?: string;
    emptyMessage?: string;
  }>(),
  {
    isEmpty: false,
    isStale: false,
    isFetching: false,
    hideStripSkeleton: false,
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
    <!-- 1. Shaped Skeletons (Stage strip + Dossier silhouette) -->
    <div v-if="isLoading" class="loading-state" role="status" aria-label="Loading telemetry">
      <div v-if="!hideStripSkeleton" class="hud-panel sk-strip">
        <div v-for="n in 6" :key="n" class="skeleton sk-sector" />
      </div>
      <div class="hud-panel sk-hero">
        <div class="skeleton sk-badge" />
        <div class="skeleton sk-title" />
        <div class="skeleton sk-line" />
        <div class="skeleton sk-line short" />
      </div>
    </div>

    <!-- 2. Error State (with Retry) -->
    <div v-else-if="isError" class="hud-panel error-state" role="alert">
      <div class="error-header">
        <span class="error-flag tabular-nums">RED FLAG // TELEMETRY FAULT</span>
        <span class="tabular-nums updated-label">Last synced: {{ formattedUpdatedAt }}</span>
      </div>
      <p class="error-text">{{ errorMessage }}</p>
      <button type="button" class="btn btn-live" @click="$emit('retry')">
        Retry Request
      </button>
    </div>

    <!-- 3. Empty State -->
    <div v-else-if="isEmpty" class="hud-panel empty-state" role="status">
      <h2 class="empty-title">{{ emptyTitle }}</h2>
      <p class="empty-message">{{ emptyMessage }}</p>
      <slot name="empty-action" />
    </div>

    <!-- 4 & 5. Stale Banner + Success Content -->
    <div v-else class="success-wrapper">
      <!-- <div
        v-if="isStale || isFetching"
        class="stale-bar"
        role="status"
        aria-live="polite"
      >
        <span class="tabular-nums">
          <strong v-if="isStale">CAUTION // STALE TELEMETRY</strong>
          <strong v-else>SYNCING TELEMETRY</strong>
          · Last updated {{ formattedUpdatedAt }}
        </span>
        <button type="button" class="btn btn-compact" @click="$emit('retry')">
          Refresh
        </button>
      </div> -->
      <slot />
    </div>
  </section>
</template>

<style scoped>
.data-shell,
.success-wrapper {
  min-width: 0;
  max-width: 100%;
}

.loading-state {
  display: grid;
  gap: var(--space-4);
  min-width: 0;
}

.sk-strip {
  padding: var(--space-4);
  display: grid;
  gap: var(--space-2);
  grid-template-columns: repeat(auto-fit, minmax(90px, 1fr));
}

.sk-sector {
  height: 44px;
}

.sk-hero {
  padding: var(--space-5);
  display: grid;
  gap: var(--space-3);
}

.sk-badge {
  height: 18px;
  width: 140px;
}

.sk-title {
  height: 28px;
  width: 60%;
}

.sk-line {
  height: 16px;
  width: 92%;
}

.sk-line.short {
  width: 68%;
}

.error-state {
  padding: var(--space-5);
  border-color: var(--sector-red);
  background: var(--sector-red-bg);
}

.error-header {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: var(--space-2);
  margin-bottom: var(--space-2);
}

.error-flag {
  font-size: var(--text-xs);
  font-weight: 700;
  color: var(--sector-red);
}

.error-text {
  margin: 0 0 var(--space-4);
  font-size: var(--text-sm);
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
  font-size: var(--text-sm);
}

.stale-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-2);
  padding: var(--space-2) var(--space-3);
  margin-bottom: var(--space-3);
  border-radius: var(--radius-sm);
  border: 1px solid var(--sector-yellow);
  background: var(--sector-yellow-bg);
  font-size: var(--text-xs);
}

.btn-compact {
  min-height: 28px;
  padding: 0.15rem 0.55rem;
}

.updated-label {
  font-size: var(--text-xs);
  color: var(--text-secondary);
}
</style>
