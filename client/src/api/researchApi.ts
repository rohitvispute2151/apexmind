import {
  apiFetchClient,
  ApiClientError,
  authenticatedFetch,
  extractErrorMessage,
  resolveApiBaseUrl,
  safeSignal,
  validateWithZod,
} from "@/api/client";
import {
  HealthResponseSchema,
  ResearchCreateResponseSchema,
  ResearchReportResponseSchema,
  ResearchRequestSchema,
  ResearchResumeRequestSchema,
  ResearchResumeResponseSchema,
  ResearchStatusResponseSchema,
  SeasonRacesResponseSchema,
  ThreadHistoryResponseSchema,
  type HealthResponse,
  type JobStatus,
  type ResearchCreateResponse,
  type ResearchReportResponse,
  type ResearchRequest,
  type ResearchResumeRequest,
  type ResearchResumeResponse,
  type ResearchStatusResponse,
  type SeasonRacesResponse,
  type ThreadHistoryResponse,
} from "@/api/schemas";

export async function fetchHealth(signal?: AbortSignal): Promise<HealthResponse> {
  const { data, error, response } = await apiFetchClient.GET("/health", {
    signal: safeSignal(signal),
  });
  if (error || !response.ok) {
    throw new ApiClientError(
      response.status,
      extractErrorMessage(error, response.status),
      error
    );
  }
  return validateWithZod(HealthResponseSchema, data, "GET /health");
}

export async function createResearchJob(
  payload: ResearchRequest,
  signal?: AbortSignal
): Promise<ResearchCreateResponse> {
  const validatedReq = ResearchRequestSchema.parse(payload);
  const { data, error, response } = await apiFetchClient.POST("/api/v1/research", {
    body: validatedReq,
    signal: safeSignal(signal),
  });
  if (error || !response.ok) {
    throw new ApiClientError(
      response.status,
      extractErrorMessage(error, response.status),
      error
    );
  }
  return validateWithZod(
    ResearchCreateResponseSchema,
    data,
    "POST /api/v1/research"
  );
}

export async function fetchJobStatus(
  jobId: string,
  signal?: AbortSignal
): Promise<ResearchStatusResponse> {
  const { data, error, response } = await apiFetchClient.GET(
    "/api/v1/research/{job_id}",
    {
      params: { path: { job_id: jobId } },
      signal: safeSignal(signal),
    }
  );
  if (error || !response.ok) {
    throw new ApiClientError(
      response.status,
      extractErrorMessage(error, response.status),
      error
    );
  }
  return validateWithZod(
    ResearchStatusResponseSchema,
    data,
    "GET /api/v1/research/{job_id}"
  );
}

export async function fetchJobReport(
  jobId: string,
  signal?: AbortSignal
): Promise<ResearchReportResponse> {
  const { data, error, response } = await apiFetchClient.GET(
    "/api/v1/research/{job_id}/report",
    {
      params: { path: { job_id: jobId } },
      signal: safeSignal(signal),
    }
  );
  if (error || !response.ok) {
    throw new ApiClientError(
      response.status,
      extractErrorMessage(error, response.status),
      error
    );
  }
  return validateWithZod(
    ResearchReportResponseSchema,
    data,
    "GET /api/v1/research/{job_id}/report"
  );
}

export async function fetchJobReportMarkdown(
  jobId: string,
  signal?: AbortSignal
): Promise<string> {
  const res = await authenticatedFetch(
    `${resolveApiBaseUrl()}/api/v1/research/${encodeURIComponent(jobId)}/report/markdown`,
    { signal: safeSignal(signal) }
  );
  if (!res.ok) {
    let errorBody: unknown = null;
    try {
      errorBody = await res.json();
    } catch {
      // plain text fallback
    }
    throw new ApiClientError(
      res.status,
      extractErrorMessage(errorBody, res.status),
      errorBody
    );
  }
  return res.text();
}

export async function resumeResearchJob(
  jobId: string,
  payload: ResearchResumeRequest,
  signal?: AbortSignal
): Promise<ResearchResumeResponse> {
  const validatedReq = ResearchResumeRequestSchema.parse(payload);
  const { data, error, response } = await apiFetchClient.POST(
    "/api/v1/research/{job_id}/resume",
    {
      params: { path: { job_id: jobId } },
      body: validatedReq,
      signal: safeSignal(signal),
    }
  );
  if (error || !response.ok) {
    throw new ApiClientError(
      response.status,
      extractErrorMessage(error, response.status),
      error
    );
  }
  return validateWithZod(
    ResearchResumeResponseSchema,
    data,
    "POST /api/v1/research/{job_id}/resume"
  );
}

export interface ThreadHistoryParams {
  status?: JobStatus | null;
  limit?: number;
  offset?: number;
}

export async function fetchThreadHistory(
  threadId: string,
  params: ThreadHistoryParams = {},
  signal?: AbortSignal
): Promise<ThreadHistoryResponse> {
  const { data, error, response } = await apiFetchClient.GET(
    "/api/v1/research/threads/{thread_id}/history",
    {
      params: {
        path: { thread_id: threadId },
        query: {
          status: params.status ?? undefined,
          limit: params.limit ?? 20,
          offset: params.offset ?? 0,
        },
      },
      signal: safeSignal(signal),
    }
  );
  if (error || !response.ok) {
    throw new ApiClientError(
      response.status,
      extractErrorMessage(error, response.status),
      error
    );
  }
  return validateWithZod(
    ThreadHistoryResponseSchema,
    data,
    "GET /api/v1/research/threads/{thread_id}/history"
  );
}

export async function fetchSeasonRaces(
  year: number,
  signal?: AbortSignal
): Promise<SeasonRacesResponse> {
  const { data, error, response } = await apiFetchClient.GET(
    "/api/v1/research/seasons/{year}/races",
    {
      params: { path: { year } },
      signal: safeSignal(signal),
    }
  );
  if (error || !response.ok) {
    throw new ApiClientError(
      response.status,
      extractErrorMessage(error, response.status),
      error
    );
  }
  return validateWithZod(
    SeasonRacesResponseSchema,
    data,
    "GET /api/v1/research/seasons/{year}/races"
  );
}
