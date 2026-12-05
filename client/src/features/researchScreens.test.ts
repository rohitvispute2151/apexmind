import { describe, expect, it, vi } from "vitest";
import { mount } from "@vue/test-utils";
import { createPinia } from "pinia";
import { VueQueryPlugin, QueryClient } from "@tanstack/vue-query";
import { createMemoryHistory, createRouter } from "vue-router";
import { http, HttpResponse } from "msw";
import captured from "../../fixtures/captured_responses.json";
import { server } from "@/test/mswServer";
import { useUiStore } from "@/stores/uiStore";
import CommandPalette from "@/components/CommandPalette.vue";
import DispatchView from "./dispatch/DispatchView.vue";
import JobTelemetryView from "./telemetry/JobTelemetryView.vue";
import ReportView from "./report/ReportView.vue";
import ThreadHistoryView from "./history/ThreadHistoryView.vue";
import ResearchComposer from "@/components/ResearchComposer.vue";
import StageStrip from "@/components/StageStrip.vue";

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
    pinia,
    router,
    wrapper: mount(component as never, {
      props: props as never,
      global: {
        plugins: [pinia, [VueQueryPlugin, { queryClient }], router],
      },
    }),
  };
}

describe("ApexMind Mission Control Screens (MSW + Real Captured Payloads)", () => {
  it("validates and dispatches a research job from ResearchComposer", async () => {
    const { wrapper, router } = mountWithPlugins(DispatchView);
    await router.isReady();

    await wrapper.find("#composer-prompt").setValue("ab");
    await wrapper.find(".composer-shell").trigger("submit");
    await vi.waitFor(() => {
      expect(wrapper.find(".composer-error").text()).toContain("at least 3 characters");
    });

    await wrapper
      .find("#composer-prompt")
      .setValue("Compare McLaren and Ferrari pit strategies");
    await wrapper.find(".composer-shell").trigger("submit");

    await vi.waitFor(() => {
      expect(router.currentRoute.value.name).toBe("job-telemetry");
    });
    expect(router.currentRoute.value.params.jobId).toBe(
      captured.create_research_queued_202.body.job_id
    );
  });

  it("navigates via CommandPalette when pasting a Job UUID", async () => {
    const { wrapper, router, pinia } = mountWithPlugins(CommandPalette);
    await router.isReady();
    const store = useUiStore(pinia);
    store.openCommandPalette();

    await vi.waitFor(() => {
      expect(document.querySelector("#cmd-palette-input")).not.toBeNull();
    });
    const input = document.querySelector("#cmd-palette-input") as HTMLInputElement;
    input.value = captured.job_status_completed_200.body.job_id;
    input.dispatchEvent(new Event("input"));
    await vi.waitFor(() => {
      const btn = document.querySelector(".palette-item") as HTMLButtonElement | null;
      expect(btn?.textContent).toContain("Open Job");
      btn?.click();
    });
    await vi.waitFor(() => {
      expect(router.currentRoute.value.name).toBe("job-telemetry");
    });
    wrapper.unmount();
  });

  it("renders StageStrip and PitWallApprovalGate with Approve / Edit Scope / Reject", async () => {
    const waitingId = captured.job_status_waiting_approval_200.body.job_id;
    const { wrapper, router } = mountWithPlugins(JobTelemetryView, {
      jobId: waitingId,
    });
    await router.isReady();

    await vi.waitFor(() => {
      expect(wrapper.text()).toContain("PIT WALL DECISION");
      expect(wrapper.text()).toContain("SECTOR TIMELINE");
    });

    // Toggle Edit Scope
    const buttons = wrapper.findAll(".gate-actions button");
    await buttons.at(1)?.trigger("click");
    expect(wrapper.find("#scoped-query-input").exists()).toBe(true);
    await buttons.at(1)?.trigger("click");

    await wrapper.find("#gate-comment").setValue("Reject test");
    await wrapper.find(".btn-reject").trigger("click");
    await vi.waitFor(() => {
      expect(wrapper.find(".gate-error").exists()).toBe(false);
    });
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

  it("renders AnswerDossier, inline citation chips, TyreBadges, and Inspector Raw Markdown", async () => {
    const jobId = captured.job_report_200.body.job_id;
    const { wrapper, router } = mountWithPlugins(ReportView, { jobId });
    await router.isReady();

    await vi.waitFor(() => {
      expect(wrapper.text()).toContain("2025 Yas Island Strategy & Performance Report");
    });
    expect(wrapper.findAll(".tyre-pill").length).toBeGreaterThan(0);
    expect(wrapper.findAll(".citation-chip").length).toBeGreaterThan(0);

    // Click citation chip -> filters Inspector Sources tab
    await wrapper.find(".citation-chip").trigger("click");
    expect(wrapper.find(".clear-chip").exists()).toBe(true);

    // Switch Inspector to Raw tab -> Markdown
    const rawTab = wrapper.findAll(".tab-btn").at(2);
    await rawTab?.trigger("click");
    const mdBtn = wrapper.findAll(".raw-toggle button").at(1);
    await mdBtn?.trigger("click");
    await vi.waitFor(() => {
      expect(wrapper.find(".raw-pre").text()).toContain(
        "# 2025 Yas Island Strategy & Performance Report"
      );
    });
  });

  it("renders ThreadHistoryView summary, timing tower, and follow-up composer", async () => {
    const tid = captured.thread_history_200.body.thread_id;
    const { wrapper, router } = mountWithPlugins(ThreadHistoryView, {
      threadId: tid,
    });
    await router.isReady();

    await vi.waitFor(() => {
      expect(wrapper.text()).toContain("Conversation Continuity");
    });
    expect(wrapper.text()).toContain("Timing Tower (1)");
    expect(wrapper.findAll(".job-row")).toHaveLength(1);
    expect(wrapper.find("#composer-prompt").exists()).toBe(true);
  });

  it("populates GP dropdown from backend when selecting a season and submits selected Season and GP", async () => {
    let postedBody: Record<string, unknown> | null = null;
    server.use(
      http.get("http://localhost:8000/api/v1/research/seasons/:year/races", ({ params }) => {
        const yr = Number(params.year);
        if (yr === 2023) {
          return HttpResponse.json({
            year: 2023,
            races: [
              {
                session_key: 9141,
                meeting_key: 1216,
                country_name: "Belgium",
                location: "Spa-Francorchamps",
                circuit_short_name: "Spa-Francorchamps",
                value: "Belgium",
                label: "Belgium — Spa-Francorchamps",
                date_start: "2023-07-30T13:00:00Z",
              },
            ],
          });
        }
        return HttpResponse.json(captured.season_races_2024_200.body, { status: 200 });
      }),
      http.post("http://localhost:8000/api/v1/research", async ({ request }) => {
        postedBody = (await request.json()) as Record<string, unknown>;
        return HttpResponse.json(captured.create_research_queued_202.body, {
          status: 202,
        });
      })
    );

    const { wrapper, router } = mountWithPlugins(DispatchView);
    await router.isReady();

    // Default 2024 races load into #gp-select
    await vi.waitFor(() => {
      const options = wrapper.findAll("#gp-select option").map((o) => o.text());
      expect(options).toContain("Bahrain — Sakhir");
    });

    // Change season to 2023 -> GP dropdown refetches 2023 races
    await wrapper.find("#season-select").setValue("2023");
    await vi.waitFor(() => {
      const options = wrapper.findAll("#gp-select option").map((o) => o.text());
      expect(options).toContain("Belgium — Spa-Francorchamps");
    });

    await wrapper.find("#gp-select").setValue("Belgium");

    await wrapper.find("#composer-prompt").setValue("Compare tyre wear at Spa 2023");
    await wrapper.find(".composer-shell").trigger("submit");

    await vi.waitFor(() => {
      expect(postedBody).not.toBeNull();
    });
    expect(postedBody).toMatchObject({
      season: 2023,
      grand_prix: "Belgium",
      require_approval: true,
    });
  });

  it("keeps StageStrip at Pit-Wall Gate instead of resetting to Queued after approval", async () => {
    const waitingId = captured.job_status_waiting_approval_200.body.job_id;
    let approvedPolled = false;
    server.use(
      http.get("http://localhost:8000/api/v1/research/:jobId", () => {
        if (approvedPolled) {
          return HttpResponse.json({
            ...captured.job_status_waiting_approval_200.body,
            status: "queued",
            progress: 25,
            retry_count: 1,
          });
        }
        return HttpResponse.json(captured.job_status_waiting_approval_200.body, {
          status: 200,
        });
      }),
      http.post("http://localhost:8000/api/v1/research/:jobId/resume", () => {
        approvedPolled = true;
        return HttpResponse.json(
          {
            job_id: waitingId,
            thread_id: captured.job_status_waiting_approval_200.body.thread_id,
            status: "queued",
            retry_count: 1,
            task_id: "resume-task-1",
          },
          { status: 202 }
        );
      })
    );

    const { wrapper, router } = mountWithPlugins(JobTelemetryView, {
      jobId: waitingId,
    });
    await router.isReady();

    await vi.waitFor(() => {
      expect(wrapper.find(".btn-approve").exists()).toBe(true);
    });

    await wrapper.find(".btn-approve").trigger("click");

    await vi.waitFor(() => {
      const nodes = wrapper.findAll(".sector-node");
      expect(nodes.at(0)?.classes()).toContain("is-done");
      expect(nodes.at(1)?.classes()).toContain("is-done");
      expect(nodes.at(2)?.classes()).toContain("is-active");
    });

    // Direct StageStrip verification across post-gate transitions
    const stripWrapper = mount(StageStrip, {
      props: {
        status: "queued",
        progress: 25,
        retryCount: 1,
        createdAt: new Date().toISOString(),
      },
    });
    const nodes = stripWrapper.findAll(".sector-node");
    expect(nodes.at(0)?.classes()).toContain("is-done");
    expect(nodes.at(1)?.classes()).toContain("is-done");
    expect(nodes.at(2)?.classes()).toContain("is-active");
  });

  it("remembers selected Season and Grand Prix across ResearchComposer remounts", async () => {
    server.use(
      http.get("http://localhost:8000/api/v1/research/seasons/:year/races", ({ params }) => {
        const yr = Number(params.year);
        if (yr === 2023) {
          return HttpResponse.json({
            year: 2023,
            races: [
              {
                session_key: 9141,
                meeting_key: 1216,
                country_name: "Belgium",
                location: "Spa-Francorchamps",
                circuit_short_name: "Spa-Francorchamps",
                value: "Belgium",
                label: "Belgium — Spa-Francorchamps",
                date_start: "2023-07-30T13:00:00Z",
              },
            ],
          });
        }
        return HttpResponse.json(captured.season_races_2024_200.body, { status: 200 });
      })
    );

    if (typeof window !== "undefined" && typeof window.localStorage?.clear === "function") {
      window.localStorage.clear();
    }
    const pinia = createPinia();
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [
        { path: "/", name: "dispatch", component: { template: "<div />" } },
        { path: "/jobs/:jobId", name: "job-telemetry", component: { template: "<div />" }, props: true },
      ],
    });
    await router.push("/");
    await router.isReady();

    const first = mount(ResearchComposer, {
      global: { plugins: [pinia, [VueQueryPlugin, { queryClient }], router] },
    });
    await first.find("#season-select").setValue("2023");
    await vi.waitFor(() => {
      expect(first.findAll("#gp-select option").map((o) => o.text())).toContain(
        "Belgium — Spa-Francorchamps"
      );
    });
    await first.find("#gp-select").setValue("Belgium");
    first.unmount();

    // Remount composer (simulating route navigation) with same Pinia store
    const second = mount(ResearchComposer, {
      global: { plugins: [pinia, [VueQueryPlugin, { queryClient }], router] },
    });
    await vi.waitFor(() => {
      const options = second.findAll("#gp-select option").map((o) => o.text());
      expect(options).toContain("Belgium — Spa-Francorchamps");
    });
    expect((second.find("#season-select").element as HTMLSelectElement).value).toBe("2023");
    expect((second.find("#gp-select").element as HTMLSelectElement).value).toBe("Belgium");
    second.unmount();
  });
});
