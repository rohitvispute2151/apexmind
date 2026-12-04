import { describe, expect, it, vi } from "vitest";
import { mount } from "@vue/test-utils";
import { createPinia } from "pinia";
import { VueQueryPlugin, QueryClient } from "@tanstack/vue-query";
import { createMemoryHistory, createRouter } from "vue-router";
import { http, HttpResponse } from "msw";
import captured from "../../fixtures/captured_responses.json";
import { server } from "@/test/mswServer";
import DispatchView from "./dispatch/DispatchView.vue";
import JobTelemetryView from "./telemetry/JobTelemetryView.vue";
import ReportView from "./report/ReportView.vue";
import ThreadHistoryView from "./history/ThreadHistoryView.vue";

function mountWithPlugins(component: unknown, props: Record<string, unknown> = {}) {
  const pinia = createPinia();
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: "/", name: "dispatch", component: DispatchView },
      { path: "/jobs/:jobId", name: "job-telemetry", component: JobTelemetryView, props: true },
      { path: "/jobs/:jobId/report", name: "job-report", component: ReportView, props: true },
      { path: "/threads/:threadId", name: "thread-history", component: ThreadHistoryView, props: true },
    ],
  });
  return {
    router,
    wrapper: mount(component as never, {
      props: props as never,
      global: {
        plugins: [pinia, [VueQueryPlugin, { queryClient }], router],
      },
    }),
  };
}

describe("ApexMind Feature Screens (MSW + Real Captured Payloads)", () => {
  it("validates and dispatches a research job on DispatchView", async () => {
    const { wrapper, router } = mountWithPlugins(DispatchView);
    await router.isReady();

    await wrapper.find("#query-input").setValue("ab");
    await wrapper.find(".dispatch-form").trigger("submit");
    await vi.waitFor(() => {
      expect(wrapper.find(".form-error").text()).toContain("at least 3 characters");
    });

    await wrapper
      .find("#query-input")
      .setValue("Compare McLaren and Ferrari pit strategies");
    await wrapper.find(".dispatch-form").trigger("submit");

    await vi.waitFor(() => {
      expect(router.currentRoute.value.name).toBe("job-telemetry");
    });
    expect(router.currentRoute.value.params.jobId).toBe(
      captured.create_research_queued_202.body.job_id
    );
  });

  it("renders approval gate and submits resume decision on JobTelemetryView", async () => {
    const waitingId = captured.job_status_waiting_approval_200.body.job_id;
    const { wrapper, router } = mountWithPlugins(JobTelemetryView, {
      jobId: waitingId,
    });
    await router.isReady();

    await vi.waitFor(() => {
      expect(wrapper.text()).toContain("APPROVAL");
      expect(wrapper.text()).toContain("HUMAN APPROVAL REQUIRED");
    });

    await wrapper.find("#approval-comment").setValue("Reject test");
    await wrapper.find(".btn-reject").trigger("click");
    await vi.waitFor(() => {
      expect(wrapper.find(".btn-reject").attributes("disabled")).toBeUndefined();
    });
    expect(wrapper.find(".error-banner").exists()).toBe(false);
  });

  it("renders 404 error state with retry on unknown job", async () => {
    server.use(
      http.get("http://localhost:8000/api/v1/research/:jobId", () =>
        HttpResponse.json(captured.job_status_404.body, { status: 404 })
      )
    );
    const { wrapper, router } = mountWithPlugins(JobTelemetryView, {
      jobId: "00000000-0000-0000-0000-000000000000",
    });
    await router.isReady();

    await vi.waitFor(() => {
      expect(wrapper.find(".error-state").exists()).toBe(true);
    });
    expect(wrapper.find(".error-state").text()).toContain("not found");
  });

  it("renders Strategy Dossier sections, TyreBadges, and Markdown toggle on ReportView", async () => {
    const jobId = captured.job_report_200.body.job_id;
    const { wrapper, router } = mountWithPlugins(ReportView, { jobId });
    await router.isReady();

    await vi.waitFor(() => {
      expect(wrapper.text()).toContain("2025 Yas Island Strategy & Performance Report");
    });
    expect(wrapper.findAll(".tyre-pill").length).toBeGreaterThan(0);
    expect(wrapper.text()).toContain("Supporting Evidence (24)");

    await wrapper.find(".breadcrumb-row button").trigger("click");
    await vi.waitFor(() => {
      expect(wrapper.find(".markdown-pre").exists()).toBe(true);
      expect(wrapper.find(".markdown-pre").text()).toContain(
        "# 2025 Yas Island Strategy & Performance Report"
      );
    });
  });

  it("renders ThreadHistoryView summary and job list", async () => {
    const tid = captured.thread_history_200.body.thread_id;
    const { wrapper, router } = mountWithPlugins(ThreadHistoryView, {
      threadId: tid,
    });
    await router.isReady();

    await vi.waitFor(() => {
      expect(wrapper.text()).toContain("Conversation Continuity");
    });
    expect(wrapper.text()).toContain("Research History (1)");
    expect(wrapper.findAll(".job-row")).toHaveLength(1);
  });
});
