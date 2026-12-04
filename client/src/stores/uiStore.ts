import { defineStore } from "pinia";
import { ref, watch } from "vue";
import type { InterruptPayload, JobStatus } from "@/api/schemas";

export type ThemeMode = "dark" | "light";
export type InspectorTab = "evidence" | "telemetry" | "raw";

export interface TrackedJobEntry {
  jobId: string;
  threadId: string;
  query: string;
  status?: JobStatus;
  createdAt: string;
}

export const useUiStore = defineStore("ui", () => {
  const theme = ref<ThemeMode>("dark");
  const commandPaletteOpen = ref(false);
  const mobileRailOpen = ref(false);
  const mobileInspectorOpen = ref(false);
  const inspectorTab = ref<InspectorTab>("evidence");
  const highlightedEndpoint = ref<string | null>(null);
  const activeThreadId = ref<string | null>(null);
  const recentJobs = ref<TrackedJobEntry[]>([]);
  const interruptByJobId = ref<Record<string, InterruptPayload>>({});

  watch(
    theme,
    (next) => {
      if (typeof document !== "undefined") {
        document.documentElement.setAttribute("data-theme", next);
      }
    },
    { immediate: true }
  );

  function toggleTheme(): void {
    theme.value = theme.value === "dark" ? "light" : "dark";
  }

  function openCommandPalette(): void {
    commandPaletteOpen.value = true;
  }

  function closeCommandPalette(): void {
    commandPaletteOpen.value = false;
  }

  function focusEvidenceSource(endpoint: string): void {
    highlightedEndpoint.value = endpoint;
    inspectorTab.value = "evidence";
    mobileInspectorOpen.value = true;
  }

  function recordJob(entry: TrackedJobEntry): void {
    activeThreadId.value = entry.threadId;
    const filtered = recentJobs.value.filter((j) => j.jobId !== entry.jobId);
    recentJobs.value = [entry, ...filtered].slice(0, 15);
  }

  function setInterruptPayload(jobId: string, payload: InterruptPayload): void {
    interruptByJobId.value = {
      ...interruptByJobId.value,
      [jobId]: payload,
    };
  }

  function clearInterruptPayload(jobId: string): void {
    interruptByJobId.value = Object.fromEntries(
      Object.entries(interruptByJobId.value).filter(([key]) => key !== jobId)
    );
  }

  return {
    theme,
    commandPaletteOpen,
    mobileRailOpen,
    mobileInspectorOpen,
    inspectorTab,
    highlightedEndpoint,
    activeThreadId,
    recentJobs,
    interruptByJobId,
    toggleTheme,
    openCommandPalette,
    closeCommandPalette,
    focusEvidenceSource,
    recordJob,
    setInterruptPayload,
    clearInterruptPayload,
  };
});
