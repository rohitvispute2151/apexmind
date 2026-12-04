<script setup lang="ts">
import { computed } from "vue";

const props = defineProps<{
  compound: string;
}>();

interface CompoundMeta {
  code: string;
  label: string;
  cls: string;
}

const COMPOUNDS: Record<string, CompoundMeta> = {
  SOFT: { code: "S", label: "SOFT", cls: "tyre-soft" },
  MEDIUM: { code: "M", label: "MEDIUM", cls: "tyre-medium" },
  HARD: { code: "H", label: "HARD", cls: "tyre-hard" },
  INTERMEDIATE: { code: "I", label: "INTER", cls: "tyre-inter" },
  WET: { code: "W", label: "WET", cls: "tyre-wet" },
};

const meta = computed<CompoundMeta>(() => {
  const key = props.compound.trim().toUpperCase();
  return (
    COMPOUNDS[key] ?? {
      code: key.slice(0, 1) || "?",
      label: key || "UNKNOWN",
      cls: "tyre-unknown",
    }
  );
});
</script>

<template>
  <span class="tyre-pill" :class="meta.cls" :aria-label="`Tyre compound: ${meta.label}`">
    <svg class="tyre-svg" viewBox="0 0 18 18" width="16" height="16" aria-hidden="true">
      <circle cx="9" cy="9" r="7" fill="none" stroke="currentColor" stroke-width="2.2" />
      <text
        x="9"
        y="12"
        text-anchor="middle"
        fill="currentColor"
        font-size="8.5"
        font-weight="700"
        font-family="JetBrains Mono, monospace"
      >
        {{ meta.code }}
      </text>
    </svg>
    <span class="tyre-name">{{ meta.label }}</span>
  </span>
</template>

<style scoped>
.tyre-pill {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  padding: 0.14rem 0.5rem;
  border-radius: 999px;
  border: 1px solid var(--border-strong);
  background: var(--bg-elevated);
  font-family: var(--font-mono);
  font-size: var(--text-2xs);
  font-weight: 700;
  color: var(--tyre-color, var(--text-secondary));
}

.tyre-name {
  color: var(--text-primary);
}

.tyre-soft {
  --tyre-color: var(--tyre-soft);
}
.tyre-medium {
  --tyre-color: var(--tyre-medium);
}
.tyre-hard {
  --tyre-color: var(--tyre-hard);
}
.tyre-inter {
  --tyre-color: var(--tyre-inter);
}
.tyre-wet {
  --tyre-color: var(--tyre-wet);
}
.tyre-unknown {
  --tyre-color: var(--text-muted);
}
</style>
