import { expect, test, type Page } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import captured from "../fixtures/captured_responses.json" with { type: "json" };

async function mockAllStates(page: Page) {
  const runningId = "11111111-1111-4111-8111-111111111111";
  const failedId = "22222222-2222-4222-8222-222222222222";
  const offlineId = "33333333-3333-4333-8333-333333333333";

  await page.route("http://localhost:8000/**", async (route) => {
    const url = new URL(route.request().url());
    const method = route.request().method();

    if (url.pathname === "/api/v1/auth/me") {
      return route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          id: "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
          email: "lando@mclaren.com",
          username: "lando_04",
          name: "Lando Norris",
          is_active: true,
          created_at: "2026-12-06T00:00:00Z",
          last_login_at: "2026-12-06T00:00:00Z",
        }),
      });
    }
    if (url.pathname === "/health") {
      return route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(captured.health_200.body),
      });
    }
    if (url.pathname === "/api/v1/research" && method === "POST") {
      return route.fulfill({
        status: 202,
        contentType: "application/json",
        body: JSON.stringify(captured.create_research_queued_202.body),
      });
    }
    const seasonMatch = url.pathname.match(/^\/api\/v1\/research\/seasons\/(\d+)\/races$/);
    if (seasonMatch && method === "GET") {
      return route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          ...captured.season_races_2024_200.body,
          year: Number(seasonMatch[1]),
        }),
      });
    }
    if (url.pathname === `/api/v1/research/${captured.job_status_queued_200.body.job_id}`) {
      return route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(captured.job_status_queued_200.body),
      });
    }
    if (url.pathname === `/api/v1/research/${runningId}`) {
      return route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          ...captured.job_status_queued_200.body,
          job_id: runningId,
          status: "running",
          progress: 55,
        }),
      });
    }
    if (url.pathname === `/api/v1/research/${captured.job_status_waiting_approval_200.body.job_id}`) {
      return route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(captured.job_status_waiting_approval_200.body),
      });
    }
    if (url.pathname === `/api/v1/research/${captured.job_status_completed_200.body.job_id}`) {
      return route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(captured.job_status_completed_200.body),
      });
    }
    if (url.pathname === `/api/v1/research/${failedId}`) {
      return route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          ...captured.job_status_cancelled_200.body,
          job_id: failedId,
          status: "failed",
          error_message: "UnsupportedSeasonError: Season 1998 is not supported",
        }),
      });
    }
    if (url.pathname === `/api/v1/research/${offlineId}`) {
      return route.abort("failed");
    }
    if (url.pathname === `/api/v1/research/${captured.job_report_200.body.job_id}/report`) {
      return route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(captured.job_report_200.body),
      });
    }
    if (url.pathname === `/api/v1/research/threads/${captured.thread_history_200.body.thread_id}/history`) {
      return route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(captured.thread_history_200.body),
      });
    }
    if (url.pathname === "/api/v1/research/threads/empty-thread/history") {
      return route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          ...captured.thread_history_200.body,
          thread_id: "empty-thread",
          total: 0,
          jobs: [],
        }),
      });
    }
    return route.fulfill({
      status: 404,
      contentType: "application/json",
      body: JSON.stringify(captured.job_status_404.body),
    });
  });

  return { runningId, failedId, offlineId };
}

test.describe("Mission Control E2E, States, Visuals & Axe", () => {
  test("captures all states across 390px, 768px, and 1440px with zero axe serious violations", async ({
    page,
  }, testInfo) => {
    const { runningId, failedId, offlineId } = await mockAllStates(page);
    const vp = testInfo.project.name;

    const assertCleanAxe = async () => {
      const res = await new AxeBuilder({ page }).analyze();
      const serious = res.violations.filter(
        (v) => v.impact === "serious" || v.impact === "critical"
      );
      expect(serious).toEqual([]);
    };

    // Dispatch -> Queued flow
    await page.goto("/");
    await expect(page.getByRole("heading", { name: "Ask a Grand Prix Strategy Question" })).toBeVisible();
    await assertCleanAxe();
    await page.locator("#composer-prompt").fill("Compare McLaren and Ferrari strategies");
    await page.getByRole("button", { name: "Run Research" }).click();
    await expect(page).toHaveURL(new RegExp(captured.create_research_queued_202.body.job_id));
    await expect(page).toHaveScreenshot(`state-queued-${vp}.png`, { fullPage: true });

    // Running
    await page.goto(`/jobs/${runningId}`);
    await expect(page.getByText("RUNNING")).toBeVisible();
    await assertCleanAxe();
    await expect(page).toHaveScreenshot(`state-running-${vp}.png`, { fullPage: true });

    // Awaiting Approval (Pit Wall Gate)
    await page.goto(`/jobs/${captured.job_status_waiting_approval_200.body.job_id}`);
    await expect(page.getByText("PIT WALL DECISION")).toBeVisible();
    await assertCleanAxe();
    await expect(page).toHaveScreenshot(`state-awaiting-approval-${vp}.png`, { fullPage: true });

    // Done (Completed Answer Dossier)
    await page.goto(`/jobs/${captured.job_status_completed_200.body.job_id}`);
    await expect(
      page.getByRole("heading", { name: "2025 Yas Island Strategy & Performance Report" })
    ).toBeVisible();
    await assertCleanAxe();
    await expect(page).toHaveScreenshot(`state-done-${vp}.png`, { fullPage: true });

    // Failed
    await page.goto(`/jobs/${failedId}`);
    await expect(page.getByText("RED FLAG")).toBeVisible();
    await expect(page).toHaveScreenshot(`state-failed-${vp}.png`, { fullPage: true });

    // Empty Thread History
    await page.goto("/threads/empty-thread");
    await expect(page.getByText("No jobs match the selected filter.")).toBeVisible();
    await assertCleanAxe();
    await expect(page).toHaveScreenshot(`state-empty-${vp}.png`, { fullPage: true });

    // Offline / Network fault
    await page.goto(`/jobs/${offlineId}`);
    await expect(page.getByText("TELEMETRY FAULT")).toBeVisible({ timeout: 10_000 });
    await expect(page).toHaveScreenshot(`state-offline-${vp}.png`, { fullPage: true });
  });
});
