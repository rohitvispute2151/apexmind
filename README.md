# ApexMind

Formula 1 race strategy research platform combining a human-in-the-loop **LangGraph** multi-agent pipeline, **FastAPI** + **Celery/Redis** asynchronous execution, **PostgreSQL** state/checkpoint persistence, an **OpenF1 MCP** server, and a **Vue 3 + TypeScript** mission-control client with interactive **Chart.js** telemetry visualizations.

---

## Key Capabilities

- **Multi-Agent Research Pipeline (LangGraph)**: Breaks down natural-language F1 strategy questions into schema-validated OpenF1 tasks, pauses at the **Pit-Wall Gate** (`interrupt()`) for human approval or scope edits before external data retrieval, runs parallel analyst nodes (`race_researcher`, `strategy_analyst`, `tyre_analyst`), verifies claims deterministically against retrieved telemetry, synthesizes a structured report, and composes a grounded visual briefing.
- **Interactive Telemetry & Strategy Charts**: Visual report view powered by **Chart.js** with Pirelli tyre compound stint timelines, opening pit-window comparisons, and racing pit-stop duration breakdowns (automatically filtering out red-flag or prolonged pit-lane holds `> 120s`), plus a raw JSON/Markdown & verified-sources inspector.
- **OpenF1 MCP Server**: Independently runnable FastMCP tool server (`app.mcp.server`) wrapping OpenF1 endpoints with normalized Pydantic schemas and bounded tool responses.
- **Multi-Turn Thread Continuity**: Follow-up queries on the same `thread_id` carry compact conversation summaries and bounded prior-turn context while isolating checkpoints per user and job (`u:{user_id}:{thread_id}:job:{job_id}`).
- **Session Auth & Ownership Isolation**: Argon2id password hashing, rotating SHA-256-hashed refresh tokens with reuse detection, `HttpOnly` JWT cookies with double-submit CSRF validation (`X-CSRF-Token`), Redis/in-memory rate limiting & lockout, and strict per-user ownership scoping (`404` isolation across conversations, jobs, and reports).

---

## Architecture

### System Overview

```text
Vue 3 + Vite Client (Pinia, TanStack Query, Chart.js)
        │  HttpOnly JWT Cookies + X-CSRF-Token (or Bearer)
        ▼
FastAPI API (app/main.py) ──► PostgreSQL (SQLAlchemy Async + Alembic)
        │
        ├──► Auth Service (Argon2id, PyJWT, AuthRateLimiter via Redis)
        └──► Research Service ──► Celery + Redis (queue: apexmind.research)
                                         │
                                         ▼
                                  ResearchRunner
                                  (LangGraph + PostgresSaver)
                                         │
                                         ▼
                                  OpenF1 MCP Server ──► OpenF1 REST API
```

### LangGraph Workflow (`app/graph/workflow.py`)

```mermaid
flowchart LR
    S((START)) --> P[planner]
    P --> G{approval_gate}
    G -- approved / auto --> R[retrieve_data]
    G -- rejected --> E((END))
    R --> A1[race_researcher]
    R --> A2[strategy_analyst]
    R --> A3[tyre_analyst]
    A1 --> V{evidence_verifier}
    A2 --> V
    A3 --> V
    V -- additional pass --> R
    V -- verified --> SR[synthesize_report]
    SR --> VR[compose_visual_report]
    VR --> E
```

---

## Tech Stack

| Layer | Technologies |
| --- | --- |
| **Backend API** | Python `>=3.11`, FastAPI (`>=0.165.0`), Pydantic v2 (`[email]`), SQLAlchemy Async (`>=2.1.9`), Alembic (`>=1.20.1`), `asyncpg`, `psycopg[binary]` |
| **Orchestration & Queue** | LangGraph (`>=1.2.25`), `langgraph-checkpoint-postgres`, Celery (`[redis] >=5.7.0`), FastMCP (`mcp<2`) |
| **Auth & Security** | `argon2-cffi` (`>=25.1.0`), PyJWT (`>=2.15.1`), double-submit CSRF, Redis-backed sliding rate limiter |
| **Frontend Client** | Vue 3 (`^3.5.13`), TypeScript (strict), Vite (`^6.2.5`), Vue Router 4, Pinia 3, `@tanstack/vue-query` 5, `@tanstack/vue-virtual`, Zod, Chart.js (`^4.6.2`) |
| **Testing & Quality** | Python `unittest`, Vitest + `@vue/test-utils` + MSW 2, `vue-tsc`, ESLint, Playwright + `@axe-core/playwright` |

---

## Environment Configuration

Copy [`.env.example`](.env.example) to `.env` inside `apexmind/` and replace placeholder secrets before starting the backend. Settings use the `APP_` prefix via Pydantic Settings (`app/core/config.py`).

| Group | Variables | Notes |
| --- | --- | --- |
| **Core & Database** | `APP_ENV`, `APP_DATABASE_URL`, `APP_SECRET_KEY` | PostgreSQL async DSN (`postgresql+asyncpg://...`); use a 32+ char secret in production. |
| **JWT Sessions** | `APP_JWT_SECRET_KEY`, `APP_JWT_ALGORITHM`, `APP_ACCESS_TOKEN_EXPIRE_MINUTES`, `APP_REFRESH_TOKEN_EXPIRE_DAYS` | Defaults to `HS256`, 15 min access, 14 day refresh. `APP_JWT_SECRET_KEY` falls back to `APP_SECRET_KEY` if omitted. |
| **Cookies & CORS** | `APP_AUTH_COOKIE_SECURE`, `APP_AUTH_COOKIE_SAMESITE`, `APP_CORS_ALLOW_ORIGINS` | Set `APP_AUTH_COOKIE_SECURE=false` for local HTTP and `true` for HTTPS production. |
| **Rate Limits & Lockout** | `APP_AUTH_RATE_LIMIT_WINDOW_SECONDS`, `APP_AUTH_LOGIN_RATE_LIMIT_PER_IP`, `APP_AUTH_LOGIN_RATE_LIMIT_PER_ACCOUNT`, `APP_AUTH_SIGNUP_RATE_LIMIT_PER_IP`, `APP_AUTH_LOCKOUT_THRESHOLD`, `APP_AUTH_LOCKOUT_BASE_SECONDS`, `APP_AUTH_LOCKOUT_MAX_SECONDS` | Uses Redis when reachable with in-memory fallback. |
| **LLM Providers** | `APP_LLM_PROVIDER`, `APP_LLM_MODEL`, `APP_GEMINI_API_KEY`, `APP_LLM_FALLBACK_PROVIDER`, `APP_LLM_FALLBACK_MODEL`, `APP_GROQ_API_KEY` | Primary + optional fallback provider credentials. |
| **Celery / Redis** | `APP_CELERY_BROKER_URL`, `APP_CELERY_RESULT_BACKEND` | Defaults to `redis://localhost:6379/0` and `/1`. |

Frontend client notes:
- Vite dev server runs on `http://localhost:5173` (`client/vite.config.ts`) and targets `http://localhost:8000` by default (configurable via `VITE_API_BASE_URL`).

---

## Local Setup & Running

### Prerequisites

- **Python** `>=3.11` (with `.venv` or `uv`)
- **PostgreSQL** and **Redis** running locally
- **Bun** (or Node.js) for the Vue 3 client

### 1. Backend Dependencies & Database Migrations

```powershell
Set-Location apexmind
uv sync
.\.venv\Scripts\alembic.exe upgrade head
```

### 2. Start Backend API & Celery Worker (Windows PowerShell)

API server (`http://127.0.0.1:8000`):
```powershell
Set-Location apexmind
.\.venv\Scripts\uvicorn.exe app.main:app --reload
```

Celery worker (`apexmind.research` queue; `--pool=solo` recommended on Windows):
```powershell
Set-Location apexmind
.\.venv\Scripts\celery.exe -A app.worker.celery_app worker --loglevel=info --pool=solo -Q apexmind.research
```

*(Optional)* Run the OpenF1 MCP server standalone (`stdio`, `sse`, or `streamable-http` on port `8001`):
```powershell
Set-Location apexmind
.\.venv\Scripts\python.exe -m app.mcp.server --transport streamable-http --port 8001
```

### 3. Start Frontend Client

```powershell
Set-Location apexmind\client
bun install
bun run dev
```

Open `http://localhost:5173` in your browser.

---

## API & Auth Overview

### Authentication Mechanics

- **Signup & Login** issue an `HttpOnly`, `SameSite=Lax` JWT access cookie (`apexmind_access`), a scoped rotating refresh cookie (`apexmind_refresh` at `/api/v1/auth`), and a readable `apexmind_csrf` cookie.
- **CSRF Protection**: Unsafe cookie-authenticated requests (`POST`, `PUT`, `PATCH`, `DELETE`) must send `X-CSRF-Token` matching `apexmind_csrf`. `Authorization: Bearer <token>` is also supported for programmatic/CLI clients.
- **Refresh Rotation**: `POST /api/v1/auth/refresh` rotates refresh tokens stored as SHA-256 hashes in `refresh_tokens`; presenting a previously rotated/revoked token revokes the entire `family_id`.

### Endpoints

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| `GET` | `/health` | Public | API & PostgreSQL connectivity check |
| `POST` | `/api/v1/auth/signup` | Public | Create user account and issue session cookies |
| `POST` | `/api/v1/auth/login` | Public | Authenticate by email or username and issue session cookies |
| `POST` | `/api/v1/auth/refresh` | Refresh Cookie + CSRF | Rotate refresh token and issue new access token |
| `POST` | `/api/v1/auth/logout` | Cookie + CSRF (if set) | Revoke refresh token and clear session cookies |
| `GET` | `/api/v1/auth/me` | Required | Return current `UserPublic` profile |
| `GET` | `/api/v1/research/seasons/{year}/races` | Public | List Grands Prix for seasons `2023`–`2026` |
| `POST` | `/api/v1/research` | Required | Create & enqueue a research job (supports `Idempotency-Key`) |
| `POST` | `/api/v1/research/recover` | Required | Recover stale running jobs owned by current user |
| `GET` | `/api/v1/research/threads/{thread_id}/history` | Required | Paginated job history and summary for a user-owned thread |
| `GET` | `/api/v1/research/{job_id}` | Required | Job status, progress, interrupt payload, and agent events |
| `GET` | `/api/v1/research/{job_id}/report` | Required | Completed structured report + `visual_report` + evidence |
| `GET` | `/api/v1/research/{job_id}/report/markdown` | Required | Plain Markdown report export |
| `POST` | `/api/v1/research/{job_id}/resume` | Required | Approve, edit scope, or reject at Pit-Wall Gate |

---

## Frontend Routes & UX

- `/` (`dispatch`): Public landing composer with example F1 prompts, Season/Grand Prix selectors, and 3-step pipeline guide; logged-out submit redirects to `/login` while preserving the draft, and logged-in users see a collapsible **Recent runs** sidebar grouped by `Today` / `Earlier` with live connection status dot.
- `/login`, `/signup`: Minimal header, vertically centered card, password visibility toggle, inline blur validation, and live signup password checklist.
- `/jobs/:jobId` (`job-telemetry`): Live execution timeline (`StageStrip`), Pit-Wall approval controls, follow-up composer, and collapsible **Sources / Telemetry / Raw** inspector.
- `/jobs/:jobId/report` (`job-report`): Interactive Chart.js **Visual report** (`VisualReportView` + `StrategyChartsPanel`) and **Full data** dossier view (`AnswerDossier`).
- `/threads/:threadId` (`thread-history`): Paginated thread conversation timeline and follow-up entry point.

---

## Testing & Verification

### Backend (`apexmind`)

Covers auth/JWT, route authorization & 404 isolation, live PostgreSQL Alembic upgrade/downgrade migration (`tests/test_migration_user_ownership.py`), LangGraph checkpointing & interrupts, planner, OpenF1 & MCP integration, resilience controls, and visual report generation:

```powershell
Set-Location apexmind
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

### Frontend (`apexmind\client`)

```powershell
Set-Location apexmind\client
bun run typecheck   # vue-tsc --noEmit
bun run lint        # eslint .
bun run test:unit   # Vitest + MSW unit & component suites
bun run build       # Production Vite bundle
```

End-to-end Playwright & `@axe-core/playwright` accessibility checks:
```powershell
Set-Location apexmind\client
bunx playwright install chromium
bun run test:e2e
```

