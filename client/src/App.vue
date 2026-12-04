<script setup lang="ts">
import { computed } from "vue";
import { RouterLink, RouterView } from "vue-router";
import { useHealthQuery } from "@/queries/researchQueries";
import { useUiStore } from "@/stores/uiStore";

const uiStore = useUiStore();
const healthQuery = useHealthQuery();

const healthStatus = computed(() => {
  if (healthQuery.isLoading.value) {
    return { label: "CHECKING", glyph: "●", cls: "health-neutral" };
  }
  if (healthQuery.isError.value) {
    return { label: "API OFFLINE", glyph: "✕", cls: "health-red" };
  }
  if (healthQuery.data.value?.database === "connected") {
    return { label: "DB CONNECTED", glyph: "✓", cls: "health-green" };
  }
  return { label: "DEGRADED", glyph: "◆", cls: "health-yellow" };
});
</script>

<template>
  <div class="app-shell">
    <a class="skip-link" href="#main-content">Skip to main content</a>
    <header class="pit-header">
      <div class="header-inner">
        <div class="brand-group">
          <RouterLink to="/" class="brand-link">
            <span class="brand-stripe" aria-hidden="true" />
            <span class="brand-title">APEXMIND</span>
            <span class="brand-sub">PIT WALL</span>
          </RouterLink>
        </div>

        <nav class="header-actions" aria-label="Primary controls">
          <RouterLink to="/" class="nav-link">Race Control</RouterLink>
          <span
            class="health-pill"
            :class="healthStatus.cls"
            role="status"
            :aria-label="`System health: ${healthStatus.label}`"
          >
            <span aria-hidden="true">{{ healthStatus.glyph }}</span>
            <span>{{ healthStatus.label }}</span>
          </span>
          <button
            type="button"
            class="btn theme-btn"
            :aria-pressed="uiStore.theme === 'light'"
            @click="uiStore.toggleTheme()"
          >
            {{ uiStore.theme === "dark" ? "☀ Light" : "☾ Dark" }}
          </button>
        </nav>
      </div>
    </header>

    <main id="main-content" class="main-container">
      <RouterView />
    </main>
  </div>
</template>

<style scoped>
.app-shell {
  min-height: 100vh;
  display: flex;
  flex-direction: column;
}

.skip-link {
  position: absolute;
  left: -9999px;
  top: 0;
  background: var(--accent-primary);
  color: #ffffff;
  padding: var(--space-2) var(--space-4);
  z-index: 100;
}

.skip-link:focus {
  left: var(--space-3);
  top: var(--space-3);
}

.pit-header {
  position: sticky;
  top: 0;
  z-index: 40;
  background: var(--bg-surface);
  border-bottom: 2px solid var(--accent-primary);
}

.header-inner {
  max-width: 1280px;
  margin: 0 auto;
  padding: var(--space-3) var(--space-4);
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
}

.brand-link {
  display: inline-flex;
  align-items: center;
  gap: var(--space-2);
  color: var(--text-primary);
  text-decoration: none;
}

.brand-stripe {
  width: 6px;
  height: 24px;
  background: var(--accent-primary);
  border-radius: 2px;
}

.brand-title {
  font-weight: 800;
  letter-spacing: 0.08em;
  font-size: var(--text-lg);
}

.brand-sub {
  font-family: var(--font-mono);
  font-size: var(--text-xs);
  color: var(--text-muted);
  letter-spacing: 0.1em;
}

.header-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-3);
}

.nav-link {
  font-weight: 600;
  font-size: var(--text-sm);
  color: var(--text-secondary);
}

.nav-link.router-link-active {
  color: var(--text-primary);
}

.health-pill {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  padding: 0.25rem 0.6rem;
  border-radius: var(--radius-sm);
  font-family: var(--font-mono);
  font-size: var(--text-xs);
  font-weight: 700;
  border: 1px solid currentColor;
}

.health-green {
  color: var(--status-green);
  background: var(--status-green-bg);
}

.health-red {
  color: var(--status-red);
  background: var(--status-red-bg);
}

.health-yellow {
  color: var(--status-yellow);
  background: var(--status-yellow-bg);
}

.health-neutral {
  color: var(--status-neutral);
  background: var(--status-neutral-bg);
}

.theme-btn {
  min-height: 34px;
  padding: 0.25rem 0.65rem;
  font-size: var(--text-xs);
}

.main-container {
  width: 100%;
  max-width: 1280px;
  margin: 0 auto;
  padding: var(--space-5) var(--space-4) var(--space-8);
  flex: 1;
}
</style>
