import { defineStore } from "pinia";
import { ref, watch } from "vue";
import type { InterruptPayload } from "@/api/schemas";

export type ThemeMode = "dark" | "light";

export interface TrackedJobEntry {
  jobId: string;
  threadId: string;
  query: string;
  createdAt: string;
}

export const useUiStore = defineStore("ui", () => {
  const theme = ref<ThemeMode>("dark");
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

  function recordJob(entry: TrackedJobEntry): void {
    const filtered = recentJobs.value.filter((j) => j.jobId !== entry.jobId);
    recentJobs.value = [entry, ...filtered].slice(0, 12);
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
    recentJobs,
    interruptByJobId,
    toggleTheme,
    recordJob,
    setInterruptPayload,
    clearInterruptPayload,
  };
});
