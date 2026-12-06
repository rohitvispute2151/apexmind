import { mkdirSync } from "node:fs";
import path from "node:path";
import { expect, test, type Page } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import captured from "../fixtures/captured_responses.json" with { type: "json" };

const SCREENSHOT_DIR = path.resolve(
  "C:/Users/Misti Dhar/.gemini/antigravity/brain/d37d7c9a-74a7-4f22-b054-1403014f16ea/scratch/pw-screenshots"
);

const DEMO_USER = {
  id: "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
  email: "lando@mclaren.com",
  username: "lando_04",
  name: "Lando Norris",
  is_active: true,
  created_at: "2026-12-06T00:00:00Z",
  last_login_at: "2026-12-06T00:00:00Z",
};

interface MockController {
  authenticated: boolean;
  healthMode: "healthy" | "reconnecting" | "offline";
}

async function setupApiMocks(page: Page, state: MockController): Promise<void> {
  await page.route("http://localhost:8000/**", async (route) => {
    const url = new URL(route.request().url());
    const method = route.request().method();

    if (url.pathname === "/health") {
      if (state.healthMode === "reconnecting") {
        return route.fulfill({
          status: 503,
          contentType: "application/json",
          body: JSON.stringify({ detail: "Temporary unavailable" }),
        });
      }
      if (state.healthMode === "offline") {
        return route.fulfill({
          status: 404,
          contentType: "application/json",
          body: JSON.stringify({ detail: "Unreachable" }),
        });
      }
      return route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(captured.health_200.body),
      });
    }

    if (url.pathname === "/api/v1/auth/me") {
      if (!state.authenticated) {
        return route.fulfill({
          status: 401,
          contentType: "application/json",
          body: JSON.stringify({ detail: "Not authenticated" }),
        });
      }
      return route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(DEMO_USER),
      });
    }

    if (url.pathname === "/api/v1/auth/login" && method === "POST") {
      state.authenticated = true;
      return route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          user: DEMO_USER,
          access_token_expires_in: 900,
          csrf_token: "e2e-csrf-token",
        }),
      });
    }

    if (url.pathname === "/api/v1/auth/refresh" && method === "POST") {
      return route.fulfill({
        status: 401,
        contentType: "application/json",
        body: JSON.stringify({ detail: "No refresh session" }),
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

    if (url.pathname === "/api/v1/research" && method === "POST") {
      return route.fulfill({
        status: 202,
        contentType: "application/json",
        body: JSON.stringify(captured.create_research_queued_202.body),
      });
    }

    if (url.pathname === `/api/v1/research/${captured.create_research_queued_202.body.job_id}`) {
      return route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(captured.job_status_completed_200.body),
      });
    }

    if (url.pathname === `/api/v1/research/${captured.job_status_completed_200.body.job_id}/report`) {
      return route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(captured.job_report_200.body),
      });
    }

    if (
      url.pathname ===
      `/api/v1/research/threads/${captured.create_research_queued_202.body.thread_id}/history`
    ) {
      return route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(captured.thread_history_200.body),
      });
    }

    return route.fulfill({
      status: 404,
      contentType: "application/json",
      body: JSON.stringify({ detail: "Not mocked" }),
    });
  });
}

async function assertCleanAxeAndNoOverflow(page: Page, contextLabel: string): Promise<void> {
  const res = await new AxeBuilder({ page }).analyze();
  const serious = res.violations.filter(
    (v) => v.impact === "serious" || v.impact === "critical"
  );
  expect(serious, `Axe violations on ${contextLabel}`).toEqual([]);

  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth > document.documentElement.clientWidth
  );
  expect(overflow, `Horizontal overflow detected on ${contextLabel}`).toBe(false);
}

async function setTheme(page: Page, target: "dark" | "light"): Promise<void> {
  const current = await page.evaluate(
    () => document.documentElement.getAttribute("data-theme") || "dark"
  );
  if (current !== target) {
    await page.locator(".theme-toggle").click();
  }
  await expect(page.locator("html")).toHaveAttribute("data-theme", target);
}

test.describe("UI Polish Verification: Dark & Light, 390/768/1440, Axe & Status States", () => {
  test("captures logged-out, login, signup, logged-in (empty & with runs), and status dot states", async ({
    page,
  }, testInfo) => {
    mkdirSync(SCREENSHOT_DIR, { recursive: true });
    const vp = testInfo.project.name;
    const mockState: MockController = {
      authenticated: false,
      healthMode: "healthy",
    };
    await setupApiMocks(page, mockState);

    const capture = async (name: string) => {
      const filePath = path.join(SCREENSHOT_DIR, `${name}-${vp}.png`);
      await page.screenshot({ path: filePath, fullPage: true });
    };

    // 1. Main page logged out (dark + light)
    await page.goto("/");
    await expect(
      page.getByRole("heading", { name: "Ask a Grand Prix Strategy Question" })
    ).toBeVisible();
    await expect(page.locator(".thread-rail")).toHaveCount(0);
    await expect(page.locator(".inspector-pane")).toHaveCount(0);
    await assertCleanAxeAndNoOverflow(page, `logged-out-dark-${vp}`);
    await capture("main-logged-out-dark");

    await setTheme(page, "light");
    await assertCleanAxeAndNoOverflow(page, `logged-out-light-${vp}`);
    await capture("main-logged-out-light");
    await setTheme(page, "dark");

    // 2. Sign in page (dark + light)
    await page.goto("/login");
    await expect(page.getByRole("heading", { name: "Sign In" })).toBeVisible();
    await assertCleanAxeAndNoOverflow(page, `login-dark-${vp}`);
    await capture("login-dark");

    await setTheme(page, "light");
    await assertCleanAxeAndNoOverflow(page, `login-light-${vp}`);
    await capture("login-light");
    await setTheme(page, "dark");

    // 3. Sign up page (dark + light)
    await page.goto("/signup");
    await expect(page.getByRole("heading", { name: "Create Account" })).toBeVisible();
    await assertCleanAxeAndNoOverflow(page, `signup-dark-${vp}`);
    await capture("signup-dark");

    await setTheme(page, "light");
    await assertCleanAxeAndNoOverflow(page, `signup-light-${vp}`);
    await capture("signup-light");
    await setTheme(page, "dark");

    // 4. Sign in and view main page logged in (empty runs)
    await page.goto("/login");
    await page.locator("#login-identifier").fill("lando_04");
    await page.locator("#login-password").fill("Str0ng!PitWall99");
    await page.locator(".auth-submit").click();
    await expect(page).toHaveURL(/\/$/);
    await expect(page.locator(".conn-indicator.is-healthy")).toBeVisible();

    await assertCleanAxeAndNoOverflow(page, `logged-in-empty-dark-${vp}`);
    await capture("main-logged-in-empty-dark");

    await setTheme(page, "light");
    await assertCleanAxeAndNoOverflow(page, `logged-in-empty-light-${vp}`);
    await capture("main-logged-in-empty-light");
    await setTheme(page, "dark");

    // 5. Submit an example prompt so Recent runs has entries grouped under Today
    await page.locator(".example-chip").first().click();
    await page.getByRole("button", { name: "Run Research" }).click();
    await expect(page).toHaveURL(/\/jobs\//);
    await expect(page.locator(".inspector-pane")).toBeVisible();

    await page.getByRole("link", { name: "ApexMind Console home" }).click();
    await expect(page).toHaveURL(/\/$/);
    if (vp === "mobile-390") {
      await page.getByRole("button", { name: "Open recent runs menu" }).click();
      await expect(page.locator(".thread-rail.mobile-open")).toBeVisible();
    } else {
      await expect(page.locator(".thread-rail")).toBeVisible();
    }
    await assertCleanAxeAndNoOverflow(page, `logged-in-with-runs-dark-${vp}`);
    await capture("main-logged-in-with-runs-dark");

    await setTheme(page, "light");
    await assertCleanAxeAndNoOverflow(page, `logged-in-with-runs-light-${vp}`);
    await capture("main-logged-in-with-runs-light");
    await setTheme(page, "dark");

    if (vp === "mobile-390") {
      const closeBtn = page.getByRole("button", { name: "Close recent runs sidebar" });
      if (await closeBtn.isVisible()) {
        await closeBtn.click();
      }
    }

    // 6. Status indicator states: healthy, reconnecting, offline
    await expect(page.locator(".conn-indicator.is-healthy")).toBeVisible();
    await capture("status-healthy");

    mockState.healthMode = "reconnecting";
    await page.reload();
    await expect(page.locator(".conn-indicator.is-reconnecting")).toBeVisible();
    await assertCleanAxeAndNoOverflow(page, `status-reconnecting-${vp}`);
    await capture("status-reconnecting");

    mockState.healthMode = "offline";
    await page.reload();
    await expect(page.locator(".conn-indicator.is-offline")).toBeVisible();
    await assertCleanAxeAndNoOverflow(page, `status-offline-${vp}`);
    await capture("status-offline");
  });
});
