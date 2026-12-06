import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import captured from "../../fixtures/captured_responses.json";

const BASE = "http://localhost:8000";

export const defaultHandlers = [
  http.get(`${BASE}/health`, () =>
    HttpResponse.json(captured.health_200.body, {
      status: captured.health_200.status,
    })
  ),
  http.post(`${BASE}/api/v1/research`, () =>
    HttpResponse.json(captured.create_research_queued_202.body, {
      status: captured.create_research_queued_202.status,
    })
  ),
  http.get(`${BASE}/api/v1/research/:jobId`, ({ params }) => {
    const id = String(params.jobId);
    if (id === captured.job_status_waiting_approval_200.body.job_id) {
      return HttpResponse.json(captured.job_status_waiting_approval_200.body, {
        status: 200,
      });
    }
    if (id === captured.job_status_queued_200.body.job_id) {
      return HttpResponse.json(captured.job_status_queued_200.body, {
        status: 200,
      });
    }
    if (id === captured.job_status_completed_200.body.job_id) {
      return HttpResponse.json(captured.job_status_completed_200.body, {
        status: 200,
      });
    }
    return HttpResponse.json(captured.job_status_404.body, { status: 404 });
  }),
  http.get(`${BASE}/api/v1/research/:jobId/report`, ({ params }) => {
    const id = String(params.jobId);
    if (id === captured.job_report_200.body.job_id) {
      return HttpResponse.json(captured.job_report_200.body, { status: 200 });
    }
    if (id === captured.job_status_queued_200.body.job_id) {
      return HttpResponse.json(captured.job_report_409.body, { status: 409 });
    }
    return HttpResponse.json(captured.job_report_404.body, { status: 404 });
  }),
  http.get(`${BASE}/api/v1/research/:jobId/report/markdown`, () =>
    new HttpResponse(captured.job_report_200.body.markdown_content ?? "", {
      status: 200,
      headers: { "Content-Type": "text/markdown" },
    })
  ),
  http.post(`${BASE}/api/v1/research/:jobId/resume`, ({ params }) => {
    const id = String(params.jobId);
    if (id === captured.job_status_waiting_approval_200.body.job_id) {
      return HttpResponse.json(captured.job_resume_rejected_202.body, {
        status: 202,
      });
    }
    return HttpResponse.json(captured.job_resume_409.body, { status: 409 });
  }),
  http.get(`${BASE}/api/v1/research/threads/:threadId/history`, ({ params }) => {
    const tid = String(params.threadId);
    if (tid === captured.thread_history_200.body.thread_id) {
      return HttpResponse.json(captured.thread_history_200.body, { status: 200 });
    }
    return HttpResponse.json(captured.thread_history_404.body, { status: 404 });
  }),
  http.get(`${BASE}/api/v1/research/seasons/:year/races`, ({ params }) => {
    const yr = Number(params.year);
    if (yr === 2024) {
      return HttpResponse.json(captured.season_races_2024_200.body, { status: 200 });
    }
    if (Number.isInteger(yr) && yr >= 2023 && yr <= 2026) {
      return HttpResponse.json(
        {
          year: yr,
          races: captured.season_races_2024_200.body.races.slice(0, 3),
        },
        { status: 200 }
      );
    }
    return HttpResponse.json({ detail: "Invalid season" }, { status: 422 });
  }),
  http.get(`${BASE}/api/v1/auth/me`, () =>
    HttpResponse.json({ detail: "Not authenticated" }, { status: 401 }),
  ),
  http.post(`${BASE}/api/v1/auth/login`, () =>
    HttpResponse.json({
      user: {
        id: "user-1",
        email: "driver@example.com",
        username: "driver1",
        name: "Driver One",
        is_active: true,
        created_at: "2026-12-06T12:00:00Z",
        last_login_at: "2026-12-06T12:00:00Z",
      },
      access_token_expires_in: 900,
      csrf_token: "test-csrf",
    }),
  ),
  http.post(`${BASE}/api/v1/auth/signup`, () =>
    HttpResponse.json(
      {
        user: {
          id: "user-1",
          email: "driver@example.com",
          username: "driver1",
          name: "Driver One",
          is_active: true,
          created_at: "2026-12-06T12:00:00Z",
          last_login_at: "2026-12-06T12:00:00Z",
        },
        access_token_expires_in: 900,
        csrf_token: "test-csrf",
      },
      { status: 201 },
    ),
  ),
  http.post(`${BASE}/api/v1/auth/refresh`, () =>
    HttpResponse.json({ detail: "No refresh cookie" }, { status: 401 }),
  ),
  http.post(`${BASE}/api/v1/auth/logout`, () =>
    HttpResponse.json({ logged_out: true }, { status: 200 }),
  ),
];

export const server = setupServer(...defaultHandlers);
