<script setup lang="ts">
import { computed } from "vue";
import { RouterLink, RouterView } from "vue-router";
import CommandPalette from "@/components/CommandPalette.vue";
import { useHealthQuery } from "@/queries/researchQueries";
import { useUiStore } from "@/stores/uiStore";

const uiStore = useUiStore();
const healthQuery = useHealthQuery();

const healthMeta = computed(() => {
  if (healthQuery.isLoading.value) {
    return { label: "SYNCING", cls: "hl-neutral" };
  }
  if (healthQuery.isError.value) {
    return { label: "API OFFLINE", cls: "hl-red" };
  }
  if (healthQuery.data.value?.database === "connected") {
    return { label: "ONLINE", cls: "hl-green" };
  }
  return { label: "DEGRADED", cls: "hl-yellow" };
});
</script>

<template>
  <div class="console-shell">
    <a class="skip-link" href="#main-content">Skip to mission stage</a>

    <header class="top-bar">
      <div class="bar-left">
        <button
          type="button"
          class="mobile-toggle btn"
          aria-label="Toggle thread rail"
          @click="uiStore.mobileRailOpen = !uiStore.mobileRailOpen"
        >
          Threads
        </button>

        <RouterLink to="/" class="brand-mark">
          <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true">
            <path
              d="M3 18 L10 5 L14 5 L9 14 L21 14 L18 18 Z"
              fill="var(--accent-live)"
            />
          </svg>
          <span class="brand-name">APEXMIND</span>
          <span class="brand-tag tabular-nums">CONSOLE</span>
        </RouterLink>
      </div>

      <div class="bar-center">
        <button
          type="button"
          class="cmd-trigger"
          aria-label="Open command palette"
          @click="uiStore.openCommandPalette()"
        >
          <svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true">
            <circle cx="7" cy="7" r="5" fill="none" stroke="currentColor" stroke-width="1.5" />
            <path d="M11 11 L14.5 14.5" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" />
          </svg>
          <span class="cmd-placeholder">Jump to job, thread, or command…</span>
          <kbd class="cmd-kbd tabular-nums">⌘K</kbd>
        </button>
      </div>

      <div class="bar-right">
        <span
          class="health-pill tabular-nums"
          :class="healthMeta.cls"
          role="status"
          :aria-label="`System status: ${healthMeta.label}`"
        >
          <span class="hl-dot" aria-hidden="true" />
          <span>{{ healthMeta.label }}</span>
        </span>

        <button
          type="button"
          class="mobile-toggle btn"
          aria-label="Toggle inspector"
          @click="uiStore.mobileInspectorOpen = !uiStore.mobileInspectorOpen"
        >
          Inspector
        </button>

        <button
          type="button"
          class="btn theme-toggle"
          :aria-label="`Switch to ${uiStore.theme === 'dark' ? 'light' : 'dark'} theme`"
          :aria-pressed="uiStore.theme === 'light'"
          @click="uiStore.toggleTheme()"
        >
          <svg v-if="uiStore.theme === 'dark'" viewBox="0 0 16 16" width="14" height="14" aria-hidden="true">
            <circle cx="8" cy="8" r="3.5" fill="none" stroke="currentColor" stroke-width="1.5" />
            <path
              d="M8 1.5V3M8 13v1.5M1.5 8H3M13 8h1.5M3.4 3.4l1.1 1.1M11.5 11.5l1.1 1.1M12.6 3.4l-1.1 1.1M4.5 11.5l-1.1 1.1"
              stroke="currentColor"
              stroke-width="1.4"
              stroke-linecap="round"
            />
          </svg>
          <svg v-else viewBox="0 0 16 16" width="14" height="14" aria-hidden="true">
            <path
              d="M13.2 10.4A5.5 5.5 0 0 1 5.6 2.8a5.8 5.8 0 1 0 7.6 7.6Z"
              fill="none"
              stroke="currentColor"
              stroke-width="1.5"
              stroke-linejoin="round"
            />
          </svg>
          <span class="theme-text">{{ uiStore.theme === "dark" ? "Light" : "Dark" }}</span>
        </button>
      </div>
    </header>

    <main id="main-content" class="console-main">
      <RouterView />
    </main>

    <CommandPalette />
  </div>
</template>

<style scoped>
.console-shell {
  min-height: 100vh;
  width: 100%;
  min-width: 0;
  display: flex;
  flex-direction: column;
}

.skip-link {
  position: absolute;
  left: -9999px;
  top: 0;
  background: var(--accent-live);
  color: var(--text-inverse);
  padding: var(--space-2) var(--space-4);
  z-index: 120;
  font-weight: 700;
}

.skip-link:focus {
  left: var(--space-3);
  top: var(--space-3);
}

.top-bar {
  position: sticky;
  top: 0;
  z-index: 50;
  min-height: 56px;
  padding: var(--space-2) var(--space-4);
  background: var(--bg-surface-solid);
  border-bottom: 1px solid var(--border-hairline);
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
}

.bar-left,
.bar-right {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}

.brand-mark {
  display: inline-flex;
  align-items: center;
  gap: var(--space-2);
  color: var(--text-primary);
  text-decoration: none;
}

.brand-name {
  font-weight: 700;
  letter-spacing: 0.08em;
  font-size: var(--text-base);
}

.brand-tag {
  font-size: var(--text-2xs);
  color: var(--text-muted);
  letter-spacing: 0.1em;
}

.bar-center {
  flex: 1;
  min-width: 180px;
  max-width: 440px;
}

.cmd-trigger {
  width: 100%;
  display: flex;
  align-items: center;
  gap: var(--space-2);
  padding: 0.35rem 0.65rem;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-strong);
  background: var(--bg-canvas);
  color: var(--text-muted);
  font-family: var(--font-display);
  font-size: var(--text-xs);
  cursor: pointer;
}

.cmd-trigger:hover {
  border-color: var(--border-luminous);
}

.cmd-placeholder {
  flex: 1;
  text-align: left;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.cmd-kbd {
  padding: 0.1rem 0.35rem;
  border-radius: var(--radius-xs);
  background: var(--bg-elevated);
  border: 1px solid var(--border-hairline);
  font-size: var(--text-2xs);
}

.health-pill {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  padding: 0.22rem 0.55rem;
  border-radius: var(--radius-xs);
  font-size: var(--text-2xs);
  font-weight: 700;
  border: 1px solid currentColor;
}

.hl-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: currentColor;
}

.hl-green {
  color: var(--sector-green);
  background: var(--sector-green-bg);
}

.hl-red {
  color: var(--sector-red);
  background: var(--sector-red-bg);
}

.hl-yellow {
  color: var(--sector-yellow);
  background: var(--sector-yellow-bg);
}

.hl-neutral {
  color: var(--sector-neutral);
  background: var(--sector-neutral-bg);
}

.mobile-toggle {
  min-height: 32px;
  padding: 0.2rem 0.55rem;
}

@media (min-width: 1024px) {
  .mobile-toggle {
    display: none;
  }
}

.theme-toggle {
  min-height: 32px;
  padding: 0.2rem 0.55rem;
}

.console-main {
  flex: 1;
  width: 100%;
  min-width: 0;
  display: flex;
  flex-direction: column;
  min-height: 0;
}
</style>
