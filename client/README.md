# ApexMind Frontend (`client/`)

Formula 1 pit-wall telemetry console built with **Bun**, **Vite**, **Vue 3** (`<script setup lang="ts">`), **TypeScript (strict)**, **Pinia**, and **TanStack Query**.

## Architecture Decisions

- **Bun + Vite + `vue-tsc`**: Bun is used as the package manager and script runner (`bun install`, `bun run`), while Vite bundles the app and `vue-tsc` handles strict type-checking because Bun's bundler does not natively compile `.vue` single-file components.
- **Contract-First Typed API Layer**: `src/api/generated/schema.d.ts` is generated from `openapi.json` via `openapi-typescript`, paired with `openapi-fetch` and runtime `Zod` validation in `src/api/schemas.ts` and `src/api/client.ts` so payload drift fails loudly at one boundary. No API calls live inside Vue components.
- **Polling vs. SSE/WebSocket**: Uses TanStack Query smart polling (`2.5s` interval while `queued` or `running`, stopping automatically on `waiting_for_approval`, `completed`, `failed`, or `cancelled`) with exponential backoff + jitter (`retryDelayWithJitter`) because the FastAPI backend exposes REST polling endpoints without SSE/WebSocket streams.
- **Five UI States Everywhere**: Every data screen uses `DataStateShell.vue` to render loading skeletons, empty states, error states with retry, stale banners with last-updated timestamps, and success views.
- **Design System & Motion Budget**: Tokens live in `src/styles/tokens.css` (dark default + `[data-theme="light"]`), derived from FIA live timing towers, Pirelli tyre compounds, and Race Control flags (`docs/DESIGN_SYSTEM.md`). Motion is capped at `120ms`/`200ms` and disabled under `prefers-reduced-motion: reduce`.

## Setup & Environment Variables

Copy `.env.example` to `.env` if you want to override the default backend URL:

```env
VITE_API_BASE_URL=http://localhost:8000
```

Install dependencies and generate API types:

```bash
bun install
bun run gen:api
```

## Scripts

| Script | Purpose |
| --- | --- |
| `bun run dev` | Start Vite dev server on `http://localhost:5173` |
| `bun run build` | Run `vue-tsc --noEmit` and build production bundle |
| `bun run typecheck` | Strict TypeScript + Vue SFC check (`vue-tsc --noEmit`) |
| `bun run lint` | Run ESLint across TypeScript and `.vue` files |
| `bun run gen:api` | Regenerate `src/api/generated/schema.d.ts` from `openapi.json` |
| `bun run test:unit` | Run Vitest unit, component (Vue Test Utils + MSW), and contract tests |
| `bun run test:contract` | Run OpenAPI + captured payload Zod contract tests |
| `bun run test:e2e` | Run Playwright E2E, visual snapshots, and `axe-core` accessibility scans |
| `bun run test:lhci` | Enforce Lighthouse CI budgets (LCP <= 2500ms, INP <= 200ms, CLS <= 0.05, JS <= 250KB) |

## Known Limitations

- `GET /api/v1/research/{job_id}` does not return the `interrupt` payload for Celery-queued jobs that pause at `waiting_for_approval` (only synchronous `run_sync=true` creation returns `interrupt`). When polled, the Approval Gate renders using job metadata (`query`, `season`, `grand_prix`).
- `POST /api/v1/research` accepts `season` `1950..2030` in OpenAPI, while the backend planner rejects seasons outside `2023..2026`.
- Playwright visual snapshots require generating baseline screenshots on the target OS (`bunx playwright test --update-snapshots`).
