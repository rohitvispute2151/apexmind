# ApexMind API Inventory & Contract Mismatch Report

Generated from live FastAPI contract (`client/openapi.json`) and 17 captured responses (`client/fixtures/captured_responses.json`) against `http://localhost:8000`.

## 1. API Inventory

| Endpoint | Method | Purpose | Key Request / Response Fields | Error Cases | Update Frequency |
| --- | --- | --- | --- | --- | --- |
| `/health` | `GET` | Database & API liveness check | `status` (`"ok"`), `database` (`"connected"`) | `503` (`{"detail": "Database unavailable"}`) | **Polling** (every 30s or manual refresh) |
| `/api/v1/research` | `POST` | Queue or synchronously start a research job | Req: `query`, `season?`, `grand_prix?`, `thread_id?`, `idempotency_key?`, `require_approval`, `run_sync` <br> Res (`202`): `job_id`, `thread_id`, `status`, `task_id?`, `interrupt?` | `422` (`detail: ValidationError[]`) | **Command** (mutation) |
| `/api/v1/research/{job_id}` | `GET` | Retrieve job lifecycle state & progress | `job_id`, `conversation_id`, `thread_id`, `query`, `season?`, `grand_prix?`, `status`, `progress` (`0..100`), `error_message?`, `retry_count`, `started_at?`, `completed_at?`, `created_at`, `updated_at` | `404` (`Research job '...' not found`), `422` (invalid UUID) | **Polling** (2s–3s while `queued` or `running`; stops on terminal/interrupt states) |
| `/api/v1/research/{job_id}/report` | `GET` | Retrieve completed report & verified evidence | `id`, `job_id`, `title`, `executive_summary?`, `report_data`, `markdown_content?`, `model_name?`, `token_usage?`, `created_at` | `404` (job/report not found), `409` (`Report not ready; job status is '...'`), `422` | **Static** once `status === "completed"` |
| `/api/v1/research/{job_id}/report/markdown` | `GET` | Retrieve raw Markdown report text | Plain text (`text/markdown`) | `404`, `409`, `422` | **Static** once `status === "completed"` |
| `/api/v1/research/{job_id}/resume` | `POST` | Resume an interrupted (`waiting_for_approval`) or failed/cancelled job | Req: `approved`, `comment?`, `run_sync` <br> Res (`202`): `job_id`, `thread_id`, `status`, `retry_count`, `task_id?` | `404`, `409` (`Job with status '...' cannot be resumed`), `422` | **Command** (mutation) |
| `/api/v1/research/threads/{thread_id}/history` | `GET` | Paginated & filtered job history + compact conversation summary | Query: `status?`, `limit` (`1..100`), `offset` (`>=0`) <br> Res (`200`): `thread_id`, `conversation_id`, `summary?`, `total`, `limit`, `offset`, `jobs[]` | `404` (`No research history found for thread '...'`), `422` | **Polling / On-focus** (stale-while-revalidate) |

---

## 2. Spec vs. Live Response Mismatches & Ambiguities

1. **`report_data` is untyped (`additionalProperties: true`) in `openapi.json`**
   - **Spec**: `ResearchReportResponse.report_data` is `type: "object"` with no inner properties.
   - **Live payload**: Always conforms to `FinalResearchReport` (`title`, `executive_summary`, `race_context`, `team_strategy_comparison`, `tyre_and_stint_analysis`, `decisive_strategic_moments[]`, `supporting_evidence[]`, `limitations_and_uncertainties[]`, `markdown_content`).
   - **Frontend mitigation**: Validate `report_data` at the Zod API boundary with a dedicated `ReportDataSchema` while keeping `.passthrough()` so extra keys never break future revisions.

2. **`status` fields are bare `string` in OpenAPI responses**
   - **Spec**: `ResearchCreateResponse.status`, `ResearchStatusResponse.status`, and `ResearchResumeResponse.status` are `type: "string"`, whereas the PostgreSQL `CheckConstraint` and `/threads/{thread_id}/history` query param restrict status to `queued | running | waiting_for_approval | completed | failed | cancelled`.
   - **Frontend mitigation**: Narrow `JobStatusSchema` in Zod to the known enum while logging/failing loudly if an unexpected status arrives.

3. **`interrupt` payload is missing from `GET /api/v1/research/{job_id}`**
   - **Live behavior**: When `POST /api/v1/research` runs via Celery (`run_sync: false`), `create_research_job` returns `status: "queued", interrupt: null`. When the Celery worker hits the LangGraph `approval_gate`, `GET /api/v1/research/{job_id}` returns `status: "waiting_for_approval"`, `progress: 25`, **without** the `interrupt` object (`planned_tools`, `task_count`, `message`). Only `run_sync: true` returns `interrupt` directly.
   - **Frontend mitigation**: The Approval Gate UI renders whenever `status === "waiting_for_approval"`, displaying `interrupt` details when present and falling back to job context (`query`, `season`, `grand_prix`) when polled from Celery.

4. **`404`, `409`, and `503` error shapes are undocumented in `openapi.json`**
   - **Spec**: Only `200`/`202` and `422 HTTPValidationError` are declared.
   - **Live behavior**: `404`, `409`, and `503` return `{"detail": "<message>"}`.
   - **Frontend mitigation**: Unified `ApiErrorSchema` parses both string `detail` (`404`/`409`/`503`) and array `detail` (`422`) into typed `ApiClientError`.

5. **`season` validation mismatch between API and Planner**
   - **Spec**: `ResearchRequest.season` allows `1950..2030`.
   - **Worker behavior**: `app/planning/validator.py` rejects seasons outside `2023..2026` (`UnsupportedSeasonError`), transitioning the job to `failed`.
   - **Frontend mitigation**: UI constrains/advises `2023–2026` (with inline hint) and clearly surfaces `error_message` if an unsupported season fails in the worker.

6. **Duplicate `operationId` warning during FastAPI OpenAPI generation**
   - `app.openapi()` emits `UserWarning: Duplicate Operation ID` due to router inclusion. Does not break `openapi-typescript`, though explicit `operation_id`s on backend routes would silence it.

---

## 3. Chosen Screens (4 Screens)

1. **Race Control & Dispatch (`/`)**: Live backend `/health` telemetry pill, research job dispatch form (`POST /api/v1/research`) with thread continuity, and quick jump to any `job_id` or `thread_id`.
2. **Job Telemetry & Approval Gate (`/jobs/:jobId`)**: Live job polling (`TanStack Query`), progress tower, error/retry states, and interactive Human-in-the-Loop Approve/Reject gate (`POST /api/v1/research/{job_id}/resume`) when `status === "waiting_for_approval"`.
3. **Strategy & Evidence Dossier (`/jobs/:jobId/report`)**: Full F1 debrief with tyre compound pills, pit/stint comparison, decisive race-control timeline, virtualized `supporting_evidence` table, limitations panel, and raw Markdown view.
4. **Thread History & Continuity (`/threads/:threadId`)**: Rolling compact conversation summary (`summary`), status filter, and paginated job history (`limit`/`offset`) with direct navigation to live jobs and reports.
