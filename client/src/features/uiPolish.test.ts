import { describe, expect, it, vi } from "vitest";
import { mount } from "@vue/test-utils";
import { createPinia } from "pinia";
import { QueryClient, VueQueryPlugin } from "@tanstack/vue-query";
import { createMemoryHistory } from "vue-router";
import { http, HttpResponse } from "msw";
import App from "@/App.vue";
import ConnectionStatusDot from "@/components/ConnectionStatusDot.vue";
import LoginView from "@/features/auth/LoginView.vue";
import SignupView from "@/features/auth/SignupView.vue";
import { createAppRouter } from "@/router";
import { useAuthStore } from "@/stores/authStore";
import { useUiStore } from "@/stores/uiStore";
import { server } from "@/test/mswServer";

const BASE = "http://localhost:8000";

const DEMO_USER = {
  id: "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
  email: "lando@mclaren.com",
  username: "lando_04",
  name: "Lando Norris",
  is_active: true,
  created_at: "2026-12-06T00:00:00Z",
  last_login_at: "2026-12-06T00:00:00Z",
};

function createShellHarness() {
  const pinia = createPinia();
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

describe("UI simplification, contextual headers, status dot, and auth polish", () => {
  it("renders minimal logged-out header, hides sidebar and sources rail, and fills composer from examples", async () => {
    server.use(
      http.get(`${BASE}/api/v1/auth/me`, () =>
        HttpResponse.json({ detail: "Not authenticated" }, { status: 401 })
      )
    );

    const { pinia, router, wrapper } = createShellHarness();
    await router.push("/");
    await router.isReady();
    const authStore = useAuthStore(pinia);

    await vi.waitFor(() => {
      expect(authStore.initialized).toBe(true);
    });

    const headerText = wrapper.find(".top-bar").text();
    expect(headerText).toContain("Sign in");
    expect(headerText).toContain("Sign up");
    expect(wrapper.find(".conn-indicator").exists()).toBe(false);
    expect(wrapper.find(".user-menu-trigger").exists()).toBe(false);
    expect(headerText).not.toContain("Jump to");

    // Sidebar and right rail hidden while logged out
    expect(wrapper.find(".thread-rail").exists()).toBe(false);
    expect(wrapper.find(".inspector-pane").exists()).toBe(false);
    expect(wrapper.find(".auth-gate-note").exists()).toBe(false);

    // Pipeline steps & clickable example questions
    expect(wrapper.text()).toContain("Plan");
    expect(wrapper.text()).toContain("Pit-Wall Gate");
    expect(wrapper.text()).toContain("Analyse & Verify");

    const examples = wrapper.findAll(".example-chip");
    expect(examples.length).toBeGreaterThanOrEqual(3);
    const firstExample = examples.at(0);
    if (!firstExample) throw new Error("Expected example prompt button");
    await firstExample.trigger("click");
    const textarea = wrapper.find("#composer-prompt").element as HTMLTextAreaElement;
    expect(textarea.value).toBe(firstExample.text());

    wrapper.unmount();
  });

  it("renders minimal auth header on /login and /signup without status dot or auth buttons", async () => {
    server.use(
      http.get(`${BASE}/api/v1/auth/me`, () =>
        HttpResponse.json({ detail: "Not authenticated" }, { status: 401 })
      )
    );

    const { router, wrapper } = createShellHarness();
    await router.push("/login");
    await router.isReady();

    expect(wrapper.find(".top-bar.is-auth-header").exists()).toBe(true);
    expect(wrapper.find(".auth-back-link").exists()).toBe(true);
    expect(wrapper.find(".theme-toggle").exists()).toBe(true);
    expect(wrapper.find(".conn-indicator").exists()).toBe(false);
    expect(wrapper.find(".top-bar").text()).not.toContain("Sign in");
    expect(wrapper.find(".top-bar").text()).not.toContain("Sign up");

    await router.push("/signup");
    expect(wrapper.find(".top-bar.is-auth-header").exists()).toBe(true);
    expect(wrapper.find(".conn-indicator").exists()).toBe(false);

    wrapper.unmount();
  });

  it("shows logged-in header with user menu & status dot, collapsible grouped sidebar, and hides empty inspector", async () => {
    server.use(
      http.get(`${BASE}/api/v1/auth/me`, () => HttpResponse.json(DEMO_USER, { status: 200 }))
    );

    const { pinia, router, wrapper } = createShellHarness();
    const uiStore = useUiStore(pinia);
    uiStore.recordJob({
      jobId: "11111111-1111-4111-8111-111111111111",
      threadId: "thread-today",
      query: "Today run query",
      status: "completed",
      createdAt: new Date().toISOString(),
    });
    uiStore.recordJob({
      jobId: "22222222-2222-4222-8222-222222222222",
      threadId: "thread-earlier",
      query: "Earlier run query",
      status: "failed",
      createdAt: "2025-05-01T12:00:00Z",
    });
    uiStore.activeThreadId = null;

    await router.push("/");
    await router.isReady();
    const authStore = useAuthStore(pinia);
    await vi.waitFor(() => {
      expect(authStore.isAuthenticated).toBe(true);
    });

    // Header shows status dot & user menu without auth buttons
    expect(wrapper.find(".conn-indicator").exists()).toBe(true);
    expect(wrapper.find(".user-menu-trigger").text()).toContain("LN");
    expect(wrapper.find(".user-menu-trigger").text()).toContain("Lando Norris");
    expect(wrapper.find(".top-bar").text()).not.toContain("Sign up");

    // Sidebar visible with New research and Today/Earlier groups; right rail hidden when no run active
    const rail = wrapper.find(".thread-rail");
    expect(rail.exists()).toBe(true);
    expect(rail.text()).toContain("New research");
    expect(rail.text()).toContain("Today");
    expect(rail.text()).toContain("Earlier");
    expect(wrapper.find(".inspector-pane").exists()).toBe(false);

    await rail.find(".rail-collapse-btn").trigger("click");
    expect(uiStore.railCollapsed).toBe(true);
    expect(rail.classes()).toContain("is-collapsed");

    wrapper.unmount();
  });

  it("renders ConnectionStatusDot across healthy, degraded, reconnecting, and offline states", async () => {
    const mountDot = () => {
      const pinia = createPinia();
      const queryClient = new QueryClient({
        defaultOptions: {
          queries: {
            retry: 1,
            retryDelay: 50,
          },
        },
      });
      return mount(ConnectionStatusDot, {
        global: { plugins: [pinia, [VueQueryPlugin, { queryClient }]] },
      });
    };

    // 1. Healthy
    const healthyWrapper = mountDot();
    await vi.waitFor(() => {
      expect(healthyWrapper.find(".conn-indicator").classes()).toContain("is-healthy");
    });
    expect(healthyWrapper.find(".conn-label").exists()).toBe(false);
    expect(healthyWrapper.find(".conn-indicator").attributes("aria-label")).toContain(
      "Connected"
    );
    healthyWrapper.unmount();

    // 2. Degraded (database not connected)
    server.use(
      http.get(`${BASE}/health`, () =>
        HttpResponse.json({ status: "degraded", database: "disconnected" }, { status: 200 })
      )
    );
    const degradedWrapper = mountDot();
    await vi.waitFor(() => {
      expect(degradedWrapper.find(".conn-indicator").classes()).toContain("is-degraded");
    });
    expect(degradedWrapper.find(".conn-label").text()).toBe("Degraded");
    degradedWrapper.unmount();

    // 3. Transient failure with retry -> Reconnecting...
    server.use(
      http.get(`${BASE}/health`, () =>
        HttpResponse.json({ detail: "Unavailable" }, { status: 503 })
      )
    );
    const reconnectWrapper = mountDot();
    await vi.waitFor(() => {
      expect(reconnectWrapper.find(".conn-indicator").classes()).toContain("is-reconnecting");
    });
    expect(reconnectWrapper.find(".conn-label").text()).toBe("Reconnecting...");
    reconnectWrapper.unmount();

    // 4. Deterministic unreachable health -> Offline, plus browser offline event
    server.use(
      http.get(`${BASE}/health`, () =>
        HttpResponse.json({ detail: "Not found" }, { status: 404 })
      )
    );
    const offlineWrapper = mountDot();
    await vi.waitFor(() => {
      expect(offlineWrapper.find(".conn-indicator").classes()).toContain("is-offline");
    });
    expect(offlineWrapper.find(".conn-label").text()).toBe("Offline");

    const onLineGetter = vi.spyOn(window.navigator, "onLine", "get").mockReturnValue(false);
    window.dispatchEvent(new Event("offline"));
    await offlineWrapper.vm.$nextTick();
    expect(offlineWrapper.find(".conn-indicator").classes()).toContain("is-offline");
    onLineGetter.mockRestore();
    offlineWrapper.unmount();
  });

  it("supports password visibility toggles, blur validation, and live signup checklist", async () => {
    const pinia = createPinia();
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    const router = createAppRouter(createMemoryHistory());
    await router.push("/signup");
    await router.isReady();

    const signupWrapper = mount(SignupView, {
      global: { plugins: [pinia, [VueQueryPlugin, { queryClient }], router] },
    });

    const pwInput = signupWrapper.find("#signup-password");
    expect(pwInput.attributes("type")).toBe("password");
    await signupWrapper.find(".pw-toggle").trigger("click");
    expect(pwInput.attributes("type")).toBe("text");

    await pwInput.setValue("Str0ng!PitWall99");
    expect(signupWrapper.findAll(".pw-check-item.is-met")).toHaveLength(4);

    await signupWrapper.find("#signup-email").setValue("bad-email");
    await signupWrapper.find("#signup-email").trigger("blur");
    expect(signupWrapper.find("#signup-email-error").text()).toContain("valid email");
    signupWrapper.unmount();

    const loginWrapper = mount(LoginView, {
      global: { plugins: [pinia, [VueQueryPlugin, { queryClient }], router] },
    });
    const loginPw = loginWrapper.find("#login-password");
    expect(loginPw.attributes("type")).toBe("password");
    await loginWrapper.find(".pw-toggle").trigger("click");
    expect(loginPw.attributes("type")).toBe("text");
    await loginWrapper.find("#login-identifier").trigger("blur");
    expect(loginWrapper.find("#login-identifier-error").exists()).toBe(true);
    loginWrapper.unmount();
  });
});
