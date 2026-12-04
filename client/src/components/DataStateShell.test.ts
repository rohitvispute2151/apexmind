import { describe, expect, it } from "vitest";
import { mount } from "@vue/test-utils";
import DataStateShell from "./DataStateShell.vue";
import StatusBadge from "./StatusBadge.vue";
import TyreBadge from "./TyreBadge.vue";

describe("Mission Control Core UI Components", () => {
  it("renders all five DataStateShell states with shaped skeletons", async () => {
    const loading = mount(DataStateShell, {
      props: { isLoading: true, isError: false },
    });
    expect(loading.find(".loading-state").exists()).toBe(true);
    expect(loading.findAll(".sk-sector")).toHaveLength(6);

    const errored = mount(DataStateShell, {
      props: {
        isLoading: false,
        isError: true,
        errorMessage: "DB unavailable",
      },
    });
    expect(errored.find(".error-state").text()).toContain("DB unavailable");
    await errored.find("button").trigger("click");
    expect(errored.emitted("retry")).toHaveLength(1);

    const empty = mount(DataStateShell, {
      props: {
        isLoading: false,
        isError: false,
        isEmpty: true,
        emptyTitle: "Empty Grid",
      },
    });
    expect(empty.text()).toContain("Empty Grid");

    const stale = mount(DataStateShell, {
      props: {
        isLoading: false,
        isError: false,
        isStale: true,
        dataUpdatedAt: Date.now(),
      },
      slots: { default: "<p>Live Content</p>" },
    });
    expect(stale.find(".stale-bar").text()).toContain("STALE TELEMETRY");
    expect(stale.text()).toContain("Live Content");
  });

  it("renders SVG icons paired with labels on StatusBadge and TyreBadge", () => {
    const status = mount(StatusBadge, {
      props: { status: "waiting_for_approval" },
    });
    expect(status.find("svg").exists()).toBe(true);
    expect(status.text()).toContain("PIT WALL GATE");

    const tyre = mount(TyreBadge, {
      props: { compound: "MEDIUM" },
    });
    expect(tyre.find("svg").exists()).toBe(true);
    expect(tyre.text()).toContain("M");
    expect(tyre.text()).toContain("MEDIUM");
  });
});
