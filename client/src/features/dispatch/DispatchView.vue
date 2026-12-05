<script setup lang="ts">
import ResearchComposer from "@/components/ResearchComposer.vue";
import TelemetryInspector from "@/components/TelemetryInspector.vue";
import ThreadRail from "@/components/ThreadRail.vue";
import { useUiStore } from "@/stores/uiStore";

const uiStore = useUiStore();
</script>

<template>
  <div class="mission-grid">
    <ThreadRail :thread-id="uiStore.activeThreadId" />

    <section class="mission-stage" aria-label="Research command stage">
      <div class="stage-inner">
        <div class="stage-intro">
          <span class="intro-kicker tabular-nums">APEXMIND // F1 RESEARCH AGENT</span>
          <h1 class="intro-title">Ask a Grand Prix Strategy Question</h1>
          <p class="intro-sub">
            The agent plans queries, pauses at the Pit-Wall Gate before broad external OpenF1
            retrieval, and verifies every claim against session telemetry.
          </p>
        </div>

        <ResearchComposer :thread-id="uiStore.activeThreadId" />

        <div class="workflow-guide hud-panel">
          <div class="guide-step">
            <span class="step-num tabular-nums">01</span>
            <span>Planner generates schema-validated OpenF1 tasks</span>
          </div>
          <div class="guide-step">
            <span class="step-num tabular-nums">02</span>
            <span>Pit-Wall Gate interrupts for human scope approval</span>
          </div>
          <div class="guide-step">
            <span class="step-num tabular-nums">03</span>
            <span>Parallel analysts &amp; deterministic verifier build evidence dossier</span>
          </div>
        </div>
      </div>
    </section>

    <TelemetryInspector />
  </div>
</template>

<style scoped>
.mission-grid {
  flex: 1;
  width: 100%;
  min-width: 0;
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  min-height: calc(100vh - 57px);
}

@media (min-width: 1024px) {
  .mission-grid {
    grid-template-columns: 268px minmax(0, 1fr) auto;
  }
}

.mission-stage {
  padding: var(--space-6) var(--space-4);
  min-width: 0;
  display: flex;
  justify-content: center;
  align-items: flex-start;
}

.stage-inner {
  width: 100%;
  max-width: 780px;
  min-width: 0;
  display: grid;
  gap: var(--space-5);
}

.intro-kicker {
  display: block;
  font-size: var(--text-2xs);
  font-weight: 700;
  letter-spacing: 0.08em;
  color: var(--accent-live);
  margin-bottom: var(--space-1);
}

.intro-title {
  margin: 0 0 var(--space-2);
  font-size: var(--text-2xl);
  line-height: 1.15;
}

.intro-sub {
  margin: 0;
  color: var(--text-secondary);
  font-size: var(--text-sm);
}

.workflow-guide {
  padding: var(--space-4);
  display: grid;
  gap: var(--space-3);
  grid-template-columns: 1fr;
}

@media (min-width: 720px) {
  .workflow-guide {
    grid-template-columns: repeat(3, 1fr);
  }
}

.guide-step {
  display: flex;
  align-items: flex-start;
  gap: var(--space-2);
  font-size: var(--text-xs);
  color: var(--text-secondary);
}

.step-num {
  color: var(--accent-live);
  font-weight: 700;
}
</style>
