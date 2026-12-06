import { describe, expect, it, vi, beforeEach } from "vitest";
import { mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { QueryClient, VueQueryPlugin } from "@tanstack/vue-query";
import { http, HttpResponse } from "msw";
import { server } from "@/test/mswServer";
import captured from "../../fixtures/captured_responses.json";
import App from "@/App.vue";
import { authenticatedFetch, setCsrfToken } from "@/api/client";
import { createAppRouter, createMemoryHistory } from "@/router";
import { useAuthStore } from "@/stores/authStore";
import { useUiStore } from "@/stores/uiStore";

const BASE = "http://localhost:8000";

function buildAppHarness() {
  const pinia = createPinia();
  setActivePinia(pinia);
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  const router = createAppRouter(createMemoryHistory());
  const wrapper = mount(App, {
    global: {
      plugins: [pinia, [VueQueryPlugin, { queryClient }], router],
    },
  });
  return { pinia, queryClient, router, wrapper };
}

describe("Frontend Auth Guards, Redirect-Back & Silent 401 Refresh", () => {
  beforeEach(() => {
    setCsrfToken(null);
  });

  it("allows public access to main landing page and redirects unauthenticated protected routes to /login?redirect=...", async () => {
    server.use(
      http.get(`${BASE}/api/v1/auth/me`, () =>
        HttpResponse.json({ detail: "Authentication required" }, { status: 401 })
      ),
      http.post(`${BASE}/api/v1/auth/refresh`, () =>
        HttpResponse.json({ detail: "Missing refresh token" }, { status: 401 })
      )
    );

    const { router, wrapper } = buildAppHarness();
    await router.push("/");
    await router.isReady();
    expect(router.currentRoute.value.name).toBe("dispatch");
    expect(wrapper.text()).toContain("Sign in");
    expect(wrapper.text()).toContain("Sign up");

    const protectedJobId = captured.job_status_completed_200.body.job_id;
    await router.push(`/jobs/${protectedJobId}`);
    await vi.waitFor(() => {
      expect(router.currentRoute.value.name).toBe("login");
    });
    expect(router.currentRoute.value.query.redirect).toBe(`/jobs/${protectedJobId}`);
  });

  it("gates dispatch on / when logged out, preserves draft, logs in, and returns to /", async () => {
    let authed = false;
    const demoUser = {
      id: "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
      email: "lando@mclaren.com",
      username: "lando_04",
      name: "Lando Norris",
      is_active: true,
      created_at: "2026-12-06T00:00:00Z",
      last_login_at: "2026-12-06T00:00:00Z",
    };

    server.use(
      http.get(`${BASE}/api/v1/auth/me`, () => {
        if (!authed) {
          return HttpResponse.json({ detail: "Auth required" }, { status: 401 });
        }
        return HttpResponse.json(demoUser, { status: 200 });
      }),
      http.post(`${BASE}/api/v1/auth/refresh`, () =>
        HttpResponse.json({ detail: "Auth required" }, { status: 401 })
      ),
      http.post(`${BASE}/api/v1/auth/login`, () => {
        authed = true;
        return HttpResponse.json(
          {
            user: demoUser,
            access_token_expires_in: 900,
            csrf_token: "csrf-login-token",
          },
          { status: 200 }
        );
      })
    );

    const { pinia, router, wrapper } = buildAppHarness();
    await router.push("/");
    await router.isReady();
    const authStore = useAuthStore(pinia);
    await vi.waitFor(() => {
      expect(authStore.initialized).toBe(true);
    });

    await wrapper
      .find("#composer-prompt")
      .setValue("Why did Ferrari box on Lap 8?");
    await wrapper.find(".composer-shell").trigger("submit");

    await vi.waitFor(() => {
      expect(router.currentRoute.value.name).toBe("login");
    });
    expect(router.currentRoute.value.query.redirect).toBe("/");

    await wrapper.find("#login-identifier").setValue("lando_04");
    await wrapper.find("#login-password").setValue("Str0ng!PitWall99");
    await wrapper.find(".auth-form").trigger("submit");

    await vi.waitFor(() => {
      expect(router.currentRoute.value.name).toBe("dispatch");
    });
    expect(wrapper.find(".user-avatar").text()).toBe("LN");
    expect(wrapper.text()).toContain("Lando Norris");
    await wrapper.find(".user-menu-trigger").trigger("click");
    expect(wrapper.text()).toContain("@lando_04");
    expect(wrapper.text()).toContain("Sign out");
    const promptInput = wrapper.find("#composer-prompt").element as HTMLTextAreaElement;
    expect(promptInput.value).toBe("Why did Ferrari box on Lap 8?");
  });

  it("silently refreshes once on 401 and retries, and clears auth cleanly when refresh fails", async () => {
    const pinia = createPinia();
    setActivePinia(pinia);
    const authStore = useAuthStore(pinia);
    const uiStore = useUiStore(pinia);
    uiStore.recordJob({
      jobId: "11111111-1111-4111-8111-111111111111",
      threadId: "t-1",
      query: "Saved",
      createdAt: "2026-12-06T00:00:00Z",
    });

    const demoUser = {
      id: "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb",
      email: "oscar@mclaren.com",
      username: "oscar_81",
      name: "Oscar Piastri",
      is_active: true,
      created_at: "2026-12-06T00:00:00Z",
      last_login_at: "2026-12-06T00:00:00Z",
    };

    let jobCalls = 0;
    let refreshShouldFail = false;

    server.use(
      http.get(`${BASE}/api/v1/research/${captured.job_status_completed_200.body.job_id}`, () => {
        jobCalls += 1;
        if (jobCalls === 1 || refreshShouldFail) {
          return HttpResponse.json({ detail: "Expired" }, { status: 401 });
        }
        return HttpResponse.json(captured.job_status_completed_200.body, {
          status: 200,
        });
      }),
      http.post(`${BASE}/api/v1/auth/refresh`, () => {
        if (refreshShouldFail) {
          return HttpResponse.json({ detail: "Refresh revoked" }, { status: 401 });
        }
        return HttpResponse.json(
          {
            user: demoUser,
            access_token_expires_in: 900,
            csrf_token: "rotated-csrf-123",
          },
          { status: 200 }
        );
      })
    );

    // 1. Silent refresh succeeds and retries the original request
    const okResp = await authenticatedFetch(
      `${BASE}/api/v1/research/${captured.job_status_completed_200.body.job_id}`
    );
    expect(okResp.status).toBe(200);
    expect(jobCalls).toBe(2);
    expect(authStore.isAuthenticated).toBe(true);
    expect(authStore.user?.username).toBe("oscar_81");

    // 2. When refresh fails, session is cleared cleanly
    refreshShouldFail = true;
    const expiredCalls = { count: 0 };
    authStore.registerSessionExpiredRedirect(() => {
      expiredCalls.count += 1;
    });
    const failResp = await authenticatedFetch(
      `${BASE}/api/v1/research/${captured.job_status_completed_200.body.job_id}`
    );
    expect(failResp.status).toBe(401);
    expect(authStore.isAuthenticated).toBe(false);
    expect(authStore.user).toBeNull();
    expect(expiredCalls.count).toBe(1);
  });
});
