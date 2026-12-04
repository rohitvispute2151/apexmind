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
    <span class="tyre-ring" aria-hidden="true">{{ meta.code }}</span>
    <span class="tyre-name">{{ meta.label }}</span>
  </span>
</template>

<style scoped>
.tyre-pill {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  padding: 0.15rem 0.5rem;
  border-radius: 999px;
  border: 1px solid var(--border-strong);
  background: var(--bg-elevated);
  font-family: var(--font-mono);
  font-size: var(--text-xs);
  font-weight: 700;
}

.tyre-ring {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 1.25rem;
  height: 1.25rem;
  border-radius: 50%;
  border: 2px solid var(--tyre-color, var(--text-secondary));
  color: var(--tyre-color, var(--text-secondary));
  font-size: 0.6875rem;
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
