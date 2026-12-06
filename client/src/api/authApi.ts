import {
  ApiClientError,
  authenticatedFetch,
  extractErrorMessage,
  resolveApiBaseUrl,
  safeSignal,
  setCsrfToken,
  validateWithZod,
} from "@/api/client";
import {
  AuthSessionResponseSchema,
  LoginRequestSchema,
  LogoutResponseSchema,
  RefreshSessionResponseSchema,
  SignupRequestSchema,
  UserPublicSchema,
  type AuthSessionResponse,
  type LoginRequest,
  type LogoutResponse,
  type RefreshSessionResponse,
  type SignupRequest,
  type UserPublic,
} from "@/api/schemas";

async function parseJsonSafe(res: Response): Promise<unknown> {
  try {
    return await res.json();
  } catch {
    return null;
  }
}

export async function signupAccount(
  payload: SignupRequest,
  signal?: AbortSignal
): Promise<AuthSessionResponse> {
  const validated = SignupRequestSchema.parse(payload);
  const res = await authenticatedFetch(`${resolveApiBaseUrl()}/api/v1/auth/signup`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(validated),
    signal: safeSignal(signal),
  });
  const body = await parseJsonSafe(res);
  if (!res.ok) {
    throw new ApiClientError(res.status, extractErrorMessage(body, res.status), body);
  }
  const parsed = validateWithZod(
    AuthSessionResponseSchema,
    body,
    "POST /api/v1/auth/signup"
  );
  setCsrfToken(parsed.csrf_token);
  return parsed;
}

export async function loginAccount(
  payload: LoginRequest,
  signal?: AbortSignal
): Promise<AuthSessionResponse> {
  const validated = LoginRequestSchema.parse(payload);
  const res = await authenticatedFetch(`${resolveApiBaseUrl()}/api/v1/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(validated),
    signal: safeSignal(signal),
  });
  const body = await parseJsonSafe(res);
  if (!res.ok) {
    throw new ApiClientError(res.status, extractErrorMessage(body, res.status), body);
  }
  const parsed = validateWithZod(
    AuthSessionResponseSchema,
    body,
    "POST /api/v1/auth/login"
  );
  setCsrfToken(parsed.csrf_token);
  return parsed;
}

export async function refreshAuthSession(
  signal?: AbortSignal
): Promise<RefreshSessionResponse> {
  const res = await authenticatedFetch(`${resolveApiBaseUrl()}/api/v1/auth/refresh`, {
    method: "POST",
    signal: safeSignal(signal),
  });
  const body = await parseJsonSafe(res);
  if (!res.ok) {
    throw new ApiClientError(res.status, extractErrorMessage(body, res.status), body);
  }
  const parsed = validateWithZod(
    RefreshSessionResponseSchema,
    body,
    "POST /api/v1/auth/refresh"
  );
  setCsrfToken(parsed.csrf_token);
  return parsed;
}

export async function logoutAccount(
  signal?: AbortSignal
): Promise<LogoutResponse> {
  const res = await authenticatedFetch(`${resolveApiBaseUrl()}/api/v1/auth/logout`, {
    method: "POST",
    signal: safeSignal(signal),
  });
  const body = await parseJsonSafe(res);
  if (!res.ok) {
    throw new ApiClientError(res.status, extractErrorMessage(body, res.status), body);
  }
  setCsrfToken(null);
  return validateWithZod(
    LogoutResponseSchema,
    body,
    "POST /api/v1/auth/logout"
  );
}

export async function fetchCurrentUser(signal?: AbortSignal): Promise<UserPublic> {
  const res = await authenticatedFetch(`${resolveApiBaseUrl()}/api/v1/auth/me`, {
    method: "GET",
    signal: safeSignal(signal),
  });
  const body = await parseJsonSafe(res);
  if (!res.ok) {
    throw new ApiClientError(res.status, extractErrorMessage(body, res.status), body);
  }
  return validateWithZod(UserPublicSchema, body, "GET /api/v1/auth/me");
}
