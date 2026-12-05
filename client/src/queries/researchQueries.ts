import { computed, toValue, type MaybeRefOrGetter } from "vue";
import {
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/vue-query";
import {
  createResearchJob,
  fetchHealth,
  fetchJobReport,
  fetchJobReportMarkdown,
  fetchJobStatus,
  fetchSeasonRaces,
  fetchThreadHistory,
  resumeResearchJob,
  type ThreadHistoryParams,
} from "@/api/researchApi";
import type {
  ResearchRequest,
  ResearchResumeRequest,
  ResearchStatusResponse,
} from "@/api/schemas";
import { ApiClientError } from "@/api/client";

export function retryDelayWithJitter(attemptIndex: number): number {
  const baseMs = Math.min(1000 * 2 ** attemptIndex, 16000);
  const jitterMs = Math.floor(Math.random() * 400);
  return baseMs + jitterMs;
}

export function shouldRetryApiError(failureCount: number, error: unknown): boolean {
  if (failureCount >= 3) return false;
  if (error instanceof ApiClientError) {
    // Do not retry deterministic 4xx client errors (404, 409, 422)
    if (error.status >= 400 && error.status < 500 && error.status !== 429) {
      return false;
    }
  }
  return true;
}

export const queryKeys = {
  health: ["health"] as const,
  jobStatus: (jobId: string) => ["research", "job", jobId] as const,
  jobReport: (jobId: string) => ["research", "report", jobId] as const,
  jobReportMarkdown: (jobId: string) =>
    ["research", "report", jobId, "markdown"] as const,
  threadHistory: (threadId: string, params: ThreadHistoryParams) =>
    ["research", "thread", threadId, params] as const,
  seasonRaces: (year: number) => ["research", "seasons", year, "races"] as const,
};

export function useHealthQuery() {
  return useQuery({
    queryKey: queryKeys.health,
    queryFn: ({ signal }) => fetchHealth(signal),
    refetchInterval: 30_000,
    staleTime: 15_000,
    retry: shouldRetryApiError,
    retryDelay: retryDelayWithJitter,
  });
}

export function useJobStatusQuery(jobId: MaybeRefOrGetter<string>) {
  return useQuery({
    queryKey: computed(() => queryKeys.jobStatus(toValue(jobId))),
    queryFn: ({ signal }) => fetchJobStatus(toValue(jobId), signal),
    enabled: computed(() => toValue(jobId).trim().length > 0),
    staleTime: 2_000,
    retry: shouldRetryApiError,
    retryDelay: retryDelayWithJitter,
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      if (status === "queued" || status === "running") {
        return 2_500;
      }
      return false;
    },
  });
}

export function useJobReportQuery(
  jobId: MaybeRefOrGetter<string>,
  enabled: MaybeRefOrGetter<boolean> = true
) {
  return useQuery({
    queryKey: computed(() => queryKeys.jobReport(toValue(jobId))),
    queryFn: ({ signal }) => fetchJobReport(toValue(jobId), signal),
    enabled: computed(
      () => toValue(enabled) && toValue(jobId).trim().length > 0
    ),
    staleTime: 60_000 * 10,
    retry: shouldRetryApiError,
    retryDelay: retryDelayWithJitter,
  });
}

export function useJobReportMarkdownQuery(
  jobId: MaybeRefOrGetter<string>,
  enabled: MaybeRefOrGetter<boolean> = false
) {
  return useQuery({
    queryKey: computed(() => queryKeys.jobReportMarkdown(toValue(jobId))),
    queryFn: ({ signal }) => fetchJobReportMarkdown(toValue(jobId), signal),
    enabled: computed(
      () => toValue(enabled) && toValue(jobId).trim().length > 0
    ),
    staleTime: 60_000 * 10,
    retry: shouldRetryApiError,
    retryDelay: retryDelayWithJitter,
  });
}

export function useThreadHistoryQuery(
  threadId: MaybeRefOrGetter<string>,
  params: MaybeRefOrGetter<ThreadHistoryParams>
) {
  return useQuery({
    queryKey: computed(() =>
      queryKeys.threadHistory(toValue(threadId), toValue(params))
    ),
    queryFn: ({ signal }) =>
      fetchThreadHistory(toValue(threadId), toValue(params), signal),
    enabled: computed(() => toValue(threadId).trim().length > 0),
    staleTime: 10_000,
    retry: shouldRetryApiError,
    retryDelay: retryDelayWithJitter,
  });
}

export function useSeasonRacesQuery(year: MaybeRefOrGetter<number>) {
  return useQuery({
    queryKey: computed(() => queryKeys.seasonRaces(toValue(year))),
    queryFn: ({ signal }) => fetchSeasonRaces(toValue(year), signal),
    enabled: computed(() => {
      const y = toValue(year);
      return Number.isInteger(y) && y >= 2023 && y <= 2026;
    }),
    staleTime: 60_000 * 60,
    retry: shouldRetryApiError,
    retryDelay: retryDelayWithJitter,
  });
}

export function useCreateResearchMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: ResearchRequest) => createResearchJob(payload),
    onSuccess: (data) => {
      void qc.invalidateQueries({
        queryKey: ["research", "thread", data.thread_id],
      });
    },
  });
}

export function useResumeResearchMutation(jobId: MaybeRefOrGetter<string>) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: ResearchResumeRequest) =>
      resumeResearchJob(toValue(jobId), payload),
    onSuccess: (data, variables) => {
      qc.setQueryData<ResearchStatusResponse | undefined>(
        queryKeys.jobStatus(data.job_id),
        (prev) => {
          if (!prev) return prev;
          return {
            ...prev,
            status: data.status as ResearchStatusResponse["status"],
            retry_count: data.retry_count,
            progress: variables.approved ? Math.max(prev.progress, 25) : prev.progress,
            error_message: null,
          };
        }
      );
      void qc.invalidateQueries({
        queryKey: queryKeys.jobStatus(data.job_id),
      });
      void qc.invalidateQueries({
        queryKey: ["research", "thread", data.thread_id],
      });
    },
  });
}
