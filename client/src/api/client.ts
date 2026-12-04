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

export const apiFetchClient = createClient<paths>({
  baseUrl: resolveApiBaseUrl(),
  fetch: (request) => globalThis.fetch(request),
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

export function toDisplayError(err: unknown): string | undefined {
  if (err == null) return undefined;
  if (err instanceof Error) return err.message;
  return String(err);
}

export function validateWithZod<T>(
  schema: { safeParse: (d: unknown) => { success: true; data: T } | { success: false; error: { message: string } } },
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
