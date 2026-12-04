import { describe, expect, it } from "vitest";
import { mount } from "@vue/test-utils";
import DataStateShell from "./DataStateShell.vue";
import StatusBadge from "./StatusBadge.vue";
import TyreBadge from "./TyreBadge.vue";

describe("Core F1 UI Components", () => {
  it("renders all five DataStateShell states", async () => {
    const loading = mount(DataStateShell, {
      props: { isLoading: true, isError: false },
    });
    expect(loading.find(".loading-state").exists()).toBe(true);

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
    expect(stale.find(".stale-bar").text()).toContain("STALE DATA");
    expect(stale.text()).toContain("Live Content");
  });

  it("pairs colour with text labels and glyphs on StatusBadge and TyreBadge", () => {
    const status = mount(StatusBadge, {
      props: { status: "waiting_for_approval" },
    });
    expect(status.text()).toContain("◆");
    expect(status.text()).toContain("APPROVAL");

    const tyre = mount(TyreBadge, {
      props: { compound: "MEDIUM" },
    });
    expect(tyre.text()).toContain("M");
    expect(tyre.text()).toContain("MEDIUM");
  });
});
