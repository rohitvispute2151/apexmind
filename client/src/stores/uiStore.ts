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

const COMPOSER_STORAGE_KEY = "apexmind.composer.v1";

interface StoredComposerState {
  season: number;
  grandPrix: string;
  requireApproval: boolean;
}

function readStoredComposer(): StoredComposerState {
  const defaults: StoredComposerState = {
    season: 2024,
    grandPrix: "",
    requireApproval: true,
  };
  try {
    if (
      typeof window === "undefined" ||
      typeof window.localStorage?.getItem !== "function"
    ) {
      return defaults;
    }
    const raw = window.localStorage.getItem(COMPOSER_STORAGE_KEY);
    if (!raw) return defaults;
    const parsed = JSON.parse(raw) as Partial<StoredComposerState>;
    const yr =
      typeof parsed.season === "number" &&
      Number.isInteger(parsed.season) &&
      parsed.season >= 2023 &&
      parsed.season <= 2026
        ? parsed.season
        : defaults.season;
    const gp = typeof parsed.grandPrix === "string" ? parsed.grandPrix : defaults.grandPrix;
    const req =
      typeof parsed.requireApproval === "boolean"
        ? parsed.requireApproval
        : defaults.requireApproval;
    return { season: yr, grandPrix: gp, requireApproval: req };
  } catch {
    return defaults;
  }
}

function writeStoredComposer(state: StoredComposerState): void {
  try {
    if (
      typeof window === "undefined" ||
      typeof window.localStorage?.setItem !== "function"
    ) {
      return;
    }
    window.localStorage.setItem(COMPOSER_STORAGE_KEY, JSON.stringify(state));
  } catch {
    // Ignore storage quota or sandbox errors
  }
}

export const useUiStore = defineStore("ui", () => {
  const theme = ref<ThemeMode>("dark");
  const mobileRailOpen = ref(false);
  const mobileInspectorOpen = ref(false);
  const railCollapsed = ref(false);
  const inspectorCollapsed = ref(false);
  const inspectorTab = ref<InspectorTab>("evidence");

  try {
    if (
      typeof window !== "undefined" &&
      typeof window.localStorage?.getItem === "function"
    ) {
      railCollapsed.value =
        window.localStorage.getItem("apexmind.rail.collapsed.v1") === "true";
      inspectorCollapsed.value =
        window.localStorage.getItem("apexmind.inspector.collapsed.v1") === "true";
    }
  } catch {
    // Ignore storage errors
  }

  watch(railCollapsed, (next) => {
    try {
      if (
        typeof window !== "undefined" &&
        typeof window.localStorage?.setItem === "function"
      ) {
        window.localStorage.setItem("apexmind.rail.collapsed.v1", String(next));
      }
    } catch {
      // Ignore storage errors
    }
  });

  watch(inspectorCollapsed, (next) => {
    try {
      if (
        typeof window !== "undefined" &&
        typeof window.localStorage?.setItem === "function"
      ) {
        window.localStorage.setItem(
          "apexmind.inspector.collapsed.v1",
          String(next)
        );
      }
    } catch {
      // Ignore storage errors
    }
  });

  function toggleRailCollapsed(): void {
    railCollapsed.value = !railCollapsed.value;
  }

  function toggleInspectorCollapsed(): void {
    inspectorCollapsed.value = !inspectorCollapsed.value;
  }
  const highlightedEndpoint = ref<string | null>(null);
  const activeThreadId = ref<string | null>(null);
  const recentJobs = ref<TrackedJobEntry[]>([]);
  const interruptByJobId = ref<Record<string, InterruptPayload>>({});
  const initialComposer = readStoredComposer();
  const composerSeason = ref<number>(initialComposer.season);
  const composerGrandPrix = ref<string>(initialComposer.grandPrix);
  const composerRequireApproval = ref<boolean>(initialComposer.requireApproval);
  const composerDraft = ref<string>("");

  watch([composerSeason, composerGrandPrix, composerRequireApproval], ([s, gp, ra]) => {
    writeStoredComposer({ season: s, grandPrix: gp, requireApproval: ra });
  });

  function setComposerContext(next: {
    season?: number;
    grandPrix?: string;
    requireApproval?: boolean;
  }): void {
    if (next.season !== undefined) composerSeason.value = next.season;
    if (next.grandPrix !== undefined) composerGrandPrix.value = next.grandPrix;
    if (next.requireApproval !== undefined) {
      composerRequireApproval.value = next.requireApproval;
    }
  }

  function prefillComposerQuery(text: string): void {
    composerDraft.value = text;
  }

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

  function focusEvidenceSource(endpoint: string): void {
    highlightedEndpoint.value = endpoint;
    inspectorTab.value = "evidence";
    inspectorCollapsed.value = false;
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
    mobileRailOpen,
    mobileInspectorOpen,
    railCollapsed,
    inspectorCollapsed,
    inspectorTab,
    toggleRailCollapsed,
    toggleInspectorCollapsed,
    highlightedEndpoint,
    activeThreadId,
    recentJobs,
    interruptByJobId,
    composerSeason,
    composerGrandPrix,
    composerRequireApproval,
    composerDraft,
    setComposerContext,
    prefillComposerQuery,
    toggleTheme,
    focusEvidenceSource,
    recordJob,
    setInterruptPayload,
    clearInterruptPayload,
  };
});
