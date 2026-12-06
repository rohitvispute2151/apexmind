<script setup lang="ts">
import { computed } from "vue";
import ResearchComposer from "@/components/ResearchComposer.vue";
import ThreadRail from "@/components/ThreadRail.vue";
import { useAuthStore } from "@/stores/authStore";
import { useUiStore } from "@/stores/uiStore";

const uiStore = useUiStore();
const authStore = useAuthStore();

const showSidebar = computed(() => authStore.isAuthenticated);
</script>

<template>
  <div class="mission-grid" :class="{ 'has-sidebar': showSidebar }">
    <ThreadRail v-if="showSidebar" :thread-id="uiStore.activeThreadId" />

    <section class="mission-stage" aria-label="Research command stage">
      <div class="stage-inner">
        <div class="stage-intro">
          <span class="intro-kicker tabular-nums">APEXMIND // F1 RESEARCH AGENT</span>
          <h1 class="intro-title">Ask a Grand Prix Strategy Question</h1>
          <p class="intro-sub">
            Breaks down complex race telemetry, pauses for your scope sign-off, and compiles a verified evidence dossier.
          </p>
        </div>

        <ResearchComposer :thread-id="uiStore.activeThreadId" />

        <ol class="pipeline-strip hud-panel" aria-label="How ApexMind works">
          <li class="pipeline-step">
            <div class="step-head">
              <span class="step-num tabular-nums">01</span>
              <svg class="step-icon" viewBox="0 0 16 16" width="15" height="15" aria-hidden="true">
                <path
                  d="M3 4h10M3 8h7M3 12h5"
                  stroke="currentColor"
                  stroke-width="1.5"
                  stroke-linecap="round"
                />
              </svg>
              <span class="step-title">Plan</span>
            </div>
            <p class="step-copy">
              Maps your question into schema-validated OpenF1 tasks.
            </p>
          </li>

          <li class="pipeline-step">
            <div class="step-head">
              <span class="step-num tabular-nums">02</span>
              <svg class="step-icon" viewBox="0 0 16 16" width="15" height="15" aria-hidden="true">
                <path
                  d="M8 2.2 13 4.4v3.8c0 3.1-2.1 5.1-5 5.9-2.9-.8-5-2.8-5-5.9V4.4L8 2.2Z"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="1.4"
                  stroke-linejoin="round"
                />
                <path
                  d="M5.8 8.2 7.3 9.7l3-3"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="1.4"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                />
              </svg>
              <span class="step-title">Pit-Wall Gate</span>
            </div>
            <p class="step-copy">
              You approve scope before external data is fetched.
            </p>
          </li>

          <li class="pipeline-step">
            <div class="step-head">
              <span class="step-num tabular-nums">03</span>
              <svg class="step-icon" viewBox="0 0 16 16" width="15" height="15" aria-hidden="true">
                <path
                  d="M2 9.5h2.4l1.7-4.5 2.4 6.5 1.8-3.8 1.3 1.8H14"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="1.5"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                />
              </svg>
              <span class="step-title">Analyse &amp; Verify</span>
            </div>
            <p class="step-copy">
              Parallel analysts verify every claim against race telemetry.
            </p>
          </li>
        </ol>
      </div>
    </section>
  </div>
</template>

<style scoped>
.mission-grid {
  flex: 1;
  width: 100%;
  min-width: 0;
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  min-height: calc(100vh - var(--header-height));
}

@media (min-width: 1024px) {
  .mission-grid.has-sidebar {
    grid-template-columns: auto minmax(0, 1fr);
  }
}

.mission-stage {
  padding: var(--space-8) var(--space-4);
  min-width: 0;
  display: flex;
  justify-content: center;
  align-items: center;
}

@media (max-width: 767px) {
  .mission-stage {
    padding: var(--space-5) var(--space-3);
    align-items: flex-start;
  }
}

.stage-inner {
  width: 100%;
  max-width: 760px;
  min-width: 0;
  display: grid;
  gap: var(--space-6);
}

.stage-intro {
  display: grid;
  gap: var(--space-2);
}

.intro-kicker {
  font-size: var(--text-2xs);
  font-weight: 700;
  letter-spacing: 0.08em;
  color: var(--accent-live);
}

.intro-title {
  margin: 0;
  font-size: clamp(1.5rem, 2.6vw, 2rem);
  line-height: 1.15;
  letter-spacing: -0.01em;
}

.intro-sub {
  margin: 0;
  color: var(--text-secondary);
  font-size: var(--text-base);
  max-width: 62ch;
}

.pipeline-strip {
  list-style: none;
  margin: 0;
  padding: var(--space-4);
  display: grid;
  gap: var(--space-4);
  grid-template-columns: 1fr;
}

@media (min-width: 720px) {
  .pipeline-strip {
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: var(--space-5);
  }
}

.pipeline-step {
  position: relative;
  display: grid;
  gap: var(--space-1);
  align-content: start;
}

@media (min-width: 720px) {
  .pipeline-step:not(:last-child)::after {
    content: "";
    position: absolute;
    top: 11px;
    left: calc(100% - var(--space-3));
    width: var(--space-4);
    height: 1px;
    background: var(--border-strong);
  }
}

.step-head {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}

.step-num {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 0.12rem 0.4rem;
  border-radius: var(--radius-xs);
  background: var(--accent-live-bg);
  color: var(--accent-live);
  font-size: var(--text-2xs);
  font-weight: 700;
}

.step-icon {
  color: var(--accent-live);
  flex-shrink: 0;
}

.step-title {
  font-size: var(--text-sm);
  font-weight: 700;
  color: var(--text-primary);
}

.step-copy {
  margin: 0;
  font-size: var(--text-xs);
  line-height: 1.45;
  color: var(--text-secondary);
}
</style>
