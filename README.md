# ApexMind

Formula 1 race strategy research console powered by FastAPI, LangGraph, Celery + Redis, PostgreSQL, and Vue 3 + Vite.

## Environment Setup

Copy [`.env.example`](.env.example) to `.env` inside `apexmind/` and configure required values before starting the backend:

- **Database & App**: `APP_ENV`, `APP_DATABASE_URL`, `APP_SECRET_KEY`
- **JWT Sessions**: `APP_JWT_SECRET_KEY` (falls back to `APP_SECRET_KEY` if omitted; use a dedicated 32+ byte secret in production), `APP_JWT_ALGORITHM` (`HS256`), `APP_ACCESS_TOKEN_EXPIRE_MINUTES` (`15`), `APP_REFRESH_TOKEN_EXPIRE_DAYS` (`14`)
- **Cookies & CORS**: `APP_AUTH_COOKIE_SECURE` (`false` for local HTTP, `true` for HTTPS production), `APP_AUTH_COOKIE_SAMESITE` (`lax`), `APP_CORS_ALLOW_ORIGINS` (e.g. `["http://localhost:5173","http://127.0.0.1:5173"]` with credentials enabled)
- **Rate Limiting & Lockout**: `APP_AUTH_RATE_LIMIT_WINDOW_SECONDS`, `APP_AUTH_LOGIN_RATE_LIMIT_PER_IP`, `APP_AUTH_LOGIN_RATE_LIMIT_PER_ACCOUNT`, `APP_AUTH_SIGNUP_RATE_LIMIT_PER_IP`, `APP_AUTH_LOCKOUT_THRESHOLD`, `APP_AUTH_LOCKOUT_BASE_SECONDS`, `APP_AUTH_LOCKOUT_MAX_SECONDS`
- **LLM & Queue**: `APP_LLM_PROVIDER`, `APP_LLM_MODEL`, `APP_GEMINI_API_KEY`, `APP_LLM_FALLBACK_PROVIDER`, `APP_LLM_FALLBACK_MODEL`, `APP_GROQ_API_KEY`, `APP_CELERY_BROKER_URL`, `APP_CELERY_RESULT_BACKEND`

## Database Migrations

Run Alembic migrations before launching the API or Celery worker:

```powershell
Set-Location apexmind
.\.venv\Scripts\alembic.exe upgrade head
```

## Running Locally (Windows PowerShell)

1. **API server**:
   ```powershell
   Set-Location apexmind
   .\.venv\Scripts\uvicorn.exe app.main:app --reload
   ```
2. **Celery worker**:
   ```powershell
   Set-Location apexmind
   .\.venv\Scripts\celery.exe -A app.worker.celery_app worker --loglevel=info --pool=solo -Q apexmind.research
   ```
3. **Frontend client**:
   ```powershell
   Set-Location apexmind\client
   bun install
   bun run dev
   ```

## Authentication & Authorization Flow

- **Password hashing**: Argon2id (`argon2-cffi`), with constant-time dummy verification on unknown accounts.
- **Sessions**: Sign-up (`POST /api/v1/auth/signup`) and login (`POST /api/v1/auth/login`) issue short-lived JWT access tokens (`apexmind_access`) and opaque rotating refresh tokens (`apexmind_refresh`) in `HttpOnly`, `SameSite=Lax` cookies, plus a readable CSRF cookie (`apexmind_csrf`).
- **Refresh rotation & reuse detection**: `POST /api/v1/auth/refresh` rotates refresh tokens stored hashed (SHA-256) in PostgreSQL and revokes the entire token family if reuse is detected.
- **CSRF protection**: Cookie-authenticated unsafe methods (`POST`, `PUT`, `PATCH`, `DELETE`) require the `X-CSRF-Token` header matching `apexmind_csrf`. `Authorization: Bearer <token>` is also supported for API/CLI clients.
- **Public vs. protected routes**:
  - Public API routes: `GET /health`, `GET /api/v1/research/seasons/{year}/races`, and `/api/v1/auth/*` (`signup`, `login`, `refresh`, `logout`).
  - Protected API routes: `GET /api/v1/auth/me` and all other `/api/v1/research/*` endpoints require authentication (`401` when unauthenticated) and scope reads/writes to the authenticated user (`404` for resources owned by another user).
  - Public UI landing page: `/` loads the console header, theme toggle, and race selector without login, while executing research or Pit-Wall approval redirects unauthenticated users to `/login` (preserving their composer draft).

## Verification

Backend tests:
```powershell
Set-Location apexmind
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Frontend checks:
```powershell
Set-Location apexmind\client
bun run typecheck
bun run lint
bun run test:unit
bun run build
```

## Out of Scope / Follow-ups

- Email verification and password reset flows
- OAuth / social login providers
- Multi-role RBAC / admin console
