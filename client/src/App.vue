<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from "vue";
import { RouterLink, RouterView, useRoute, useRouter } from "vue-router";
import { useQueryClient } from "@tanstack/vue-query";
import ConnectionStatusDot from "@/components/ConnectionStatusDot.vue";
import { useAuthStore } from "@/stores/authStore";
import { useUiStore } from "@/stores/uiStore";

const route = useRoute();
const router = useRouter();
const queryClient = useQueryClient();
const uiStore = useUiStore();
const authStore = useAuthStore();

const userMenuOpen = ref(false);
const userMenuRef = ref<HTMLElement | null>(null);

const isAuthRoute = computed(
  () => route.name === "login" || route.name === "signup"
);

const showSidebarToggle = computed(
  () => !isAuthRoute.value && Boolean(authStore.user || route.meta.requiresAuth)
);

const showInspectorToggle = computed(
  () =>
    !isAuthRoute.value &&
    (route.name === "job-telemetry" ||
      route.name === "job-report" ||
      route.name === "thread-history")
);

const userInitials = computed(() => {
  const displayName = authStore.user?.name?.trim() || authStore.user?.username || "U";
  const parts = displayName.split(/\s+/).filter(Boolean);
  if (parts.length >= 2) {
    const first = parts[0]?.[0] ?? "";
    const last = parts[parts.length - 1]?.[0] ?? "";
    return `${first}${last}`.toUpperCase();
  }
  return displayName.slice(0, 2).toUpperCase();
});

const themeTooltip = computed(() =>
  uiStore.theme === "dark" ? "Switch to light theme" : "Switch to dark theme"
);

function handleDocumentClick(e: Event): void {
  if (!userMenuOpen.value) return;
  const target = e.target as globalThis.Node | null;
  if (userMenuRef.value && target && !userMenuRef.value.contains(target)) {
    userMenuOpen.value = false;
  }
}

function handleDocumentKeydown(e: KeyboardEvent): void {
  if (e.key === "Escape" && userMenuOpen.value) {
    userMenuOpen.value = false;
  }
}

onMounted(() => {
  authStore.registerSessionExpiredRedirect(() => {
    userMenuOpen.value = false;
    uiStore.recentJobs = [];
    uiStore.activeThreadId = null;
    queryClient.clear();
    if (router.currentRoute.value.meta.requiresAuth) {
      void router.push({
        name: "login",
        query: { redirect: router.currentRoute.value.fullPath },
      });
    }
  });
  void authStore.initialize();
  if (typeof document !== "undefined") {
    document.addEventListener("click", handleDocumentClick);
    document.addEventListener("keydown", handleDocumentKeydown);
  }
});

onUnmounted(() => {
  if (typeof document !== "undefined") {
    document.removeEventListener("click", handleDocumentClick);
    document.removeEventListener("keydown", handleDocumentKeydown);
  }
});

async function handleLogout(): Promise<void> {
  userMenuOpen.value = false;
  await authStore.logout();
  uiStore.recentJobs = [];
  uiStore.activeThreadId = null;
  queryClient.clear();
  if (router.currentRoute.value.meta.requiresAuth) {
    await router.push({ name: "login" });
  }
}
</script>

<template>
  <div class="console-shell">
    <a class="skip-link" href="#main-content">Skip to main content</a>

    <header class="top-bar" :class="{ 'is-auth-header': isAuthRoute }">
      <div class="bar-left">
        <button
          v-if="showSidebarToggle"
          type="button"
          class="mobile-toggle btn btn-ghost btn-icon"
          aria-label="Open recent runs menu"
          :aria-expanded="uiStore.mobileRailOpen"
          title="Recent runs"
          @click="uiStore.mobileRailOpen = !uiStore.mobileRailOpen"
        >
          <svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true">
            <path
              d="M2.5 4h11M2.5 8h11M2.5 12h7"
              stroke="currentColor"
              stroke-width="1.5"
              stroke-linecap="round"
            />
          </svg>
        </button>

        <RouterLink to="/" class="brand-mark" aria-label="ApexMind Console home">
          <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true">
            <path
              d="M3 18 L10 5 L14 5 L9 14 L21 14 L18 18 Z"
              fill="var(--accent-live)"
            />
          </svg>
          <span class="brand-name">APEXMIND</span>
          <span class="brand-tag tabular-nums">CONSOLE</span>
        </RouterLink>

        <ConnectionStatusDot v-if="!isAuthRoute && authStore.user" />
      </div>

      <div class="bar-right">
        <!-- Auth routes: minimal header with optional Back to home + theme toggle only -->
        <template v-if="isAuthRoute">
          <RouterLink to="/" class="btn btn-ghost auth-back-link">
            Back to home
          </RouterLink>
        </template>

        <!-- Main/app routes while logged in -->
        <template v-else-if="authStore.user">
          <button
            v-if="showInspectorToggle"
            type="button"
            class="mobile-toggle btn btn-ghost"
            aria-label="Toggle telemetry inspector"
            :aria-expanded="uiStore.mobileInspectorOpen"
            @click="uiStore.mobileInspectorOpen = !uiStore.mobileInspectorOpen"
          >
            Sources
          </button>

          <div ref="userMenuRef" class="user-menu-wrap">
            <button
              type="button"
              class="btn btn-ghost user-menu-trigger"
              aria-haspopup="menu"
              :aria-expanded="userMenuOpen"
              @click="userMenuOpen = !userMenuOpen"
            >
              <span class="user-avatar tabular-nums" aria-hidden="true">
                {{ userInitials }}
              </span>
              <span class="user-display-name">{{ authStore.user.name }}</span>
              <svg viewBox="0 0 16 16" width="12" height="12" aria-hidden="true">
                <path
                  d="M4 6l4 4 4-4"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="1.5"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                />
              </svg>
            </button>

            <div
              v-if="userMenuOpen"
              class="user-menu-popover hud-panel"
              role="menu"
              aria-label="Account menu"
            >
              <div class="user-menu-meta">
                <span class="menu-name">{{ authStore.user.name }}</span>
                <span class="menu-handle tabular-nums">@{{ authStore.user.username }}</span>
                <span class="menu-email">{{ authStore.user.email }}</span>
              </div>
              <button
                type="button"
                role="menuitem"
                class="btn btn-ghost menu-logout-btn"
                @click="handleLogout"
              >
                Sign out
              </button>
            </div>
          </div>
        </template>

        <!-- Logged-out main page: Sign in (ghost), Sign up (primary), Theme toggle -->
        <template v-else>
          <RouterLink :to="{ name: 'login' }" class="btn btn-ghost auth-btn">
            Sign in
          </RouterLink>
          <RouterLink :to="{ name: 'signup' }" class="btn btn-live auth-btn">
            Sign up
          </RouterLink>
        </template>

        <button
          type="button"
          class="btn btn-ghost btn-icon theme-toggle"
          :title="themeTooltip"
          :aria-label="themeTooltip"
          :aria-pressed="uiStore.theme === 'light'"
          @click="uiStore.toggleTheme()"
        >
          <svg v-if="uiStore.theme === 'dark'" viewBox="0 0 16 16" width="15" height="15" aria-hidden="true">
            <circle cx="8" cy="8" r="3.5" fill="none" stroke="currentColor" stroke-width="1.5" />
            <path
              d="M8 1.5V3M8 13v1.5M1.5 8H3M13 8h1.5M3.4 3.4l1.1 1.1M11.5 11.5l1.1 1.1M12.6 3.4l-1.1 1.1M4.5 11.5l-1.1 1.1"
              stroke="currentColor"
              stroke-width="1.4"
              stroke-linecap="round"
            />
          </svg>
          <svg v-else viewBox="0 0 16 16" width="15" height="15" aria-hidden="true">
            <path
              d="M13.2 10.4A5.5 5.5 0 0 1 5.6 2.8a5.8 5.8 0 1 0 7.6 7.6Z"
              fill="none"
              stroke="currentColor"
              stroke-width="1.5"
              stroke-linejoin="round"
            />
          </svg>
        </button>
      </div>
    </header>

    <main id="main-content" class="console-main">
      <RouterView />
    </main>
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
  height: var(--header-height);
  padding: var(--header-padding-y) var(--header-padding-x);
  background: var(--bg-surface-solid);
  border-bottom: 1px solid var(--border-hairline);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
}

.bar-left,
.bar-right {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  min-width: 0;
}

.brand-mark {
  display: inline-flex;
  align-items: center;
  gap: var(--space-2);
  color: var(--text-primary);
  text-decoration: none;
  border-radius: var(--radius-xs);
  padding: 0.15rem 0.25rem;
}

.brand-mark:hover {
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

@media (max-width: 479px) {
  .brand-tag {
    display: none;
  }
}

.mobile-toggle {
  min-height: 34px;
}

@media (min-width: 1024px) {
  .mobile-toggle {
    display: none;
  }
}

.auth-btn,
.auth-back-link {
  min-height: 34px;
  padding: 0.3rem 0.7rem;
  white-space: nowrap;
}

.user-menu-wrap {
  position: relative;
}

.user-menu-trigger {
  min-height: 34px;
  padding: 0.2rem 0.5rem;
  gap: 0.45rem;
}

.user-avatar {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 24px;
  height: 24px;
  border-radius: 999px;
  background: var(--accent-live-bg);
  color: var(--accent-live);
  border: 1px solid var(--border-luminous);
  font-size: var(--text-2xs);
  font-weight: 700;
  flex-shrink: 0;
}

.user-display-name {
  max-width: 132px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--text-primary);
}

@media (max-width: 520px) {
  .user-display-name {
    display: none;
  }
}

.user-menu-popover {
  position: absolute;
  right: 0;
  top: calc(100% + var(--space-2));
  min-width: 210px;
  padding: var(--space-3);
  background: var(--bg-surface-solid);
  border: 1px solid var(--border-strong);
  box-shadow: var(--shadow-panel);
  z-index: 80;
  display: grid;
  gap: var(--space-2);
}

.user-menu-meta {
  display: grid;
  gap: 0.15rem;
  padding-bottom: var(--space-2);
  border-bottom: 1px solid var(--border-hairline);
}

.menu-name {
  font-size: var(--text-sm);
  font-weight: 700;
  color: var(--text-primary);
}

.menu-handle {
  font-size: var(--text-xs);
  color: var(--accent-live);
}

.menu-email {
  font-size: var(--text-xs);
  color: var(--text-muted);
  word-break: break-all;
}

.menu-logout-btn {
  width: 100%;
  justify-content: flex-start;
  color: var(--text-primary);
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
