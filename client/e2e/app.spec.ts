import { expect, test, type Page } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import captured from "../fixtures/captured_responses.json" with { type: "json" };

async function mockCapturedBackend(page: Page) {
  await page.route("http://localhost:8000/**", async (route) => {
    const url = new URL(route.request().url());
    const method = route.request().method();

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
    if (url.pathname === `/api/v1/research/${captured.job_report_200.body.job_id}/report`) {
      return route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(captured.job_report_200.body),
      });
    }
    if (url.pathname === `/api/v1/research/${captured.job_report_200.body.job_id}/report/markdown`) {
      return route.fulfill({
        status: 200,
        contentType: "text/markdown",
        body: captured.job_report_200.body.markdown_content ?? "",
      });
    }
    if (url.pathname === `/api/v1/research/threads/${captured.thread_history_200.body.thread_id}/history`) {
      return route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(captured.thread_history_200.body),
      });
    }
    return route.fulfill({
      status: 404,
      contentType: "application/json",
      body: JSON.stringify(captured.job_status_404.body),
    });
  });
}

test.describe("ApexMind E2E, Visual & Axe Accessibility", () => {
  test("all four screens pass critical flows, axe-core, and visual snapshots", async ({
    page,
  }, testInfo) => {
    await mockCapturedBackend(page);

    // 1. Dispatch Screen
    await page.goto("/");
    await expect(page.getByRole("heading", { name: "Dispatch Research Job" })).toBeVisible();
    await expect(page.getByText("DB CONNECTED")).toBeVisible();
    const axeDispatch = await new AxeBuilder({ page }).analyze();
    expect(axeDispatch.violations).toEqual([]);
    await expect(page).toHaveScreenshot(`dispatch-${testInfo.project.name}.png`, {
      fullPage: true,
    });

    // 2. Job Telemetry & Approval Gate Screen
    await page.goto(`/jobs/${captured.job_status_waiting_approval_200.body.job_id}`);
    await expect(page.getByText("HUMAN APPROVAL REQUIRED")).toBeVisible();
    const axeTelemetry = await new AxeBuilder({ page }).analyze();
    expect(axeTelemetry.violations).toEqual([]);
    await expect(page).toHaveScreenshot(`telemetry-${testInfo.project.name}.png`, {
      fullPage: true,
    });

    // 3. Strategy & Evidence Dossier Screen
    await page.goto(`/jobs/${captured.job_report_200.body.job_id}/report`);
    await expect(
      page.getByRole("heading", { name: "2025 Yas Island Strategy & Performance Report" })
    ).toBeVisible();
    const axeReport = await new AxeBuilder({ page }).analyze();
    expect(axeReport.violations).toEqual([]);
    await expect(page).toHaveScreenshot(`report-${testInfo.project.name}.png`, {
      fullPage: true,
    });

    // 4. Thread History Screen
    await page.goto(`/threads/${captured.thread_history_200.body.thread_id}`);
    await expect(page.getByRole("heading", { name: "Conversation Continuity" })).toBeVisible();
    const axeHistory = await new AxeBuilder({ page }).analyze();
    expect(axeHistory.violations).toEqual([]);
    await expect(page).toHaveScreenshot(`history-${testInfo.project.name}.png`, {
      fullPage: true,
    });
  });
});
