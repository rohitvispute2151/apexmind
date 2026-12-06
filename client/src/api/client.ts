import createClient from "openapi-fetch";
import type { paths } from "@/api/generated/schema";
import { ApiErrorDetailSchema } from "@/api/schemas";

export class ApiClientError extends Error {
  readonly status: number;
  readonly detail: unknown;

  constructor(status: number, message: string, detail?: unknown) {
    super(message);
    this.name = "ApiClientError";
    this.status = status;
    this.detail = detail;
  }
}

export function resolveApiBaseUrl(): string {
  const configured = import.meta.env.VITE_API_BASE_URL;
  return (configured && configured.trim().length > 0
    ? configured
    : "http://localhost:8000"
  ).replace(/\/+$/, "");
}

const UNSAFE_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"]);
let inMemoryCsrfToken: string | null = null;
let refreshHandler: (() => Promise<boolean>) | null = null;
let sessionExpiredHandler: (() => void) | null = null;
let inflightRefreshPromise: Promise<boolean> | null = null;

export function setCsrfToken(token: string | null): void {
  inMemoryCsrfToken = token;
}

export function getCsrfToken(): string | null {
  if (inMemoryCsrfToken) {
    return inMemoryCsrfToken;
  }
  if (typeof document === "undefined" || !document.cookie) {
    return null;
  }
  const match = /(?:^|;\s*)apexmind_csrf=([^;]+)/.exec(document.cookie);
  return match?.[1] ? decodeURIComponent(match[1]) : null;
}

export function setAuthLifecycleHandlers(handlers: {
  onRefresh: () => Promise<boolean>;
  onSessionExpired: () => void;
}): void {
  refreshHandler = handlers.onRefresh;
  sessionExpiredHandler = handlers.onSessionExpired;
}

async function runSingleFlightRefresh(): Promise<boolean> {
  if (!refreshHandler) return false;
  if (!inflightRefreshPromise) {
    inflightRefreshPromise = refreshHandler().finally(() => {
      inflightRefreshPromise = null;
    });
  }
  return inflightRefreshPromise;
}

function buildCredentialedRequest(
  input: RequestInfo | URL,
  init?: RequestInit
): Request {
  const req = input instanceof Request ? input : new Request(input, init);
  const headers = new Headers(req.headers);
  const method = req.method.toUpperCase();
  if (UNSAFE_METHODS.has(method)) {
    const csrf = getCsrfToken();
    if (csrf && !headers.has("X-CSRF-Token")) {
      headers.set("X-CSRF-Token", csrf);
    }
  }
  return new Request(req, {
    credentials: "include",
    headers,
  });
}

function shouldAttemptRefresh(urlStr: string): boolean {
  try {
    const pathname = new URL(urlStr, "http://localhost").pathname;
    if (
      pathname.startsWith("/api/v1/auth/login") ||
      pathname.startsWith("/api/v1/auth/signup") ||
      pathname.startsWith("/api/v1/auth/refresh") ||
      pathname.startsWith("/api/v1/auth/logout")
    ) {
      return false;
    }
  } catch {
    // ignore malformed URL
  }
  return true;
}

export async function authenticatedFetch(
  input: RequestInfo | URL,
  init?: RequestInit
): Promise<Response> {
  const originalReq = buildCredentialedRequest(input, init);
  const retryReq = originalReq.clone();
  const response = await globalThis.fetch(originalReq);

  if (response.status !== 401 || !shouldAttemptRefresh(originalReq.url)) {
    return response;
  }

  const refreshed = await runSingleFlightRefresh();
  if (!refreshed) {
    sessionExpiredHandler?.();
    return response;
  }

  const headers = new Headers(retryReq.headers);
  if (UNSAFE_METHODS.has(retryReq.method.toUpperCase())) {
    const nextCsrf = getCsrfToken();
    if (nextCsrf) {
      headers.set("X-CSRF-Token", nextCsrf);
    }
  }
  return globalThis.fetch(
    new Request(retryReq, { credentials: "include", headers })
  );
}

export const apiFetchClient = createClient<paths>({
  baseUrl: resolveApiBaseUrl(),
  fetch: (request) => authenticatedFetch(request),
});

export function extractErrorMessage(errorBody: unknown, status: number): string {
  const parsed = ApiErrorDetailSchema.safeParse(errorBody);
  if (!parsed.success) {
    return `Request failed with HTTP ${status}`;
  }
  const { detail } = parsed.data;
  if (typeof detail === "string") {
    return detail;
  }
  return detail
    .map((item) => {
      const loc = item.loc ? item.loc.join(".") : "input";
      return `${loc}: ${item.msg}`;
    })
    .join("; ");
}

export function safeSignal(signal?: AbortSignal): AbortSignal | undefined {
  if (!signal) return undefined;
  try {
    new globalThis.Request("http://localhost", { signal });
    return signal;
  } catch {
    return undefined;
  }
}

export function formatUserError(
  raw: string | null | undefined,
  fallback = "An unexpected error occurred. Please try again."
): string {
  if (!raw) return fallback;
  const normalized = raw.replace(/\s+/g, " ").trim();
  if (!normalized) return fallback;

  if (
    /errors\.pydantic\.dev|validation errors? for VisualNarrative|schema\/JSON validation|\[type=/i.test(
      normalized
    )
  ) {
    return "Visual briefing could not be formatted cleanly; showing verified dossier.";
  }
  if (/grounding validation failed/i.test(normalized)) {
    return "Visual briefing failed grounding verification; showing verified dossier.";
  }
  if (/Contract validation failed/i.test(normalized)) {
    return "Received an unexpected response format from the server.";
  }
  if (
    /Failed to fetch|NetworkError|ECONNREFUSED|Load failed/i.test(normalized)
  ) {
    return "Unable to reach the ApexMind backend. Please check your connection.";
  }
  if (
    /Traceback \(most recent call last\)|File "[^"]+", line \d+/i.test(
      normalized
    )
  ) {
    const beforeTrace = normalized
      .split(/Traceback \(most recent call last\)/i)[0]
      ?.trim();
    if (beforeTrace && beforeTrace.length >= 3 && beforeTrace.length <= 160) {
      return beforeTrace;
    }
    return fallback;
  }
  if (/timed out|timeout/i.test(normalized) && normalized.length > 120) {
    return "The operation timed out. Please retry.";
  }
  if (normalized.length > 180) {
    return `${normalized.slice(0, 177).trimEnd()}…`;
  }
  return normalized;
}

export function toDisplayError(err: unknown): string | undefined {
  if (err == null) return undefined;
  if (err instanceof Error) return formatUserError(err.message);
  return formatUserError(String(err));
}

export function validateWithZod<T>(
  schema: {
    safeParse: (
      d: unknown
    ) => { success: true; data: T } | { success: false; error: { message: string } };
  },
  data: unknown,
  endpoint: string
): T {
  const result = schema.safeParse(data);
  if (!result.success) {
    throw new ApiClientError(
      500,
      `Contract validation failed at ${endpoint}: ${result.error.message}`,
      result.error
    );
  }
  return result.data;
}
