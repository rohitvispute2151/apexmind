# ApexMind Mission Control Frontend (`client/`)

Modern, futuristic Formula 1-inspired AI-agent console built with **Vue 3** (`<script setup lang="ts">`), **TypeScript (strict)**, **Pinia**, **TanStack Query**, **Bun**, and **Vite**.

## Architecture Decisions

- **Bun + Vite + `vue-tsc`**: Bun is used for `bun install` and script execution (`bun run`), while Vite bundles the app and `vue-tsc` handles strict type-checking because Bun's bundler does not natively compile `.vue` single-file components.
- **Experience & Layout**: Designed as a 3-zone mission-control console (`ThreadRail` left | `MissionStage` center | `TelemetryInspector` right) paired with a global `Cmd/Ctrl+K` `CommandPalette`, removing raw UUID/thread-ID input forms from the primary canvas (`docs/DESIGN_BRIEF.md`).
- **Self-Hosted Visual System**: Self-hosts `@fontsource/space-grotesk` and `@fontsource/jetbrains-mono` with tokens in `src/styles/tokens.css` (carbon dark default + tested light theme) and a strict `120ms`/`200ms`/`550ms` `transform`/`opacity`-only motion budget honoring `prefers-reduced-motion`.
- **Contract-First Typed API**: `openapi-typescript` generates `src/api/generated/schema.d.ts` from `openapi.json`, paired with `openapi-fetch` and runtime `Zod` boundary validation (`src/api/schemas.ts`, `src/api/client.ts`).
- **Adaptive Polling**: Uses TanStack Query `2.5s` polling while `queued`/`running` with exponential backoff + jitter, request cancellation, stale-while-revalidate, and a live `POLLING 2.5s / STANDBY / RECONNECTING / OFFLINE` transport indicator.

## Setup & Scripts

```bash
bun install
bun run gen:api
```

| Script | Purpose |
| --- | --- |
| `bun run dev` | Start Vite dev server (`http://localhost:5173`) |
| `bun run build` | Run `vue-tsc --noEmit` and Vite production build |
| `bun run typecheck` | Strict `vue-tsc --noEmit` check |
| `bun run lint` | Run ESLint across TS and `.vue` files |
| `bun run gen:api` | Regenerate `src/api/generated/schema.d.ts` from `openapi.json` |
| `bun run test:unit` | Run Vitest contract, component, and MSW screen tests |
| `bun run test:e2e` | Run Playwright E2E, `390px`/`768px`/`1440px` visual snapshots, and `axe-core` |
| `bun run test:lhci` | Enforce Lighthouse CI budgets (LCP `<=2500ms`, INP `<=200ms`, CLS `<=0.05`, JS `<=250KB`) |

## Environment Variables

Copy `.env.example` to `.env` if overriding the default local FastAPI URL:

```env
VITE_API_BASE_URL=http://localhost:8000
```
