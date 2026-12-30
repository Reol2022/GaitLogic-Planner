import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import TrainingTypeBadge from "./TrainingTypeBadge.vue";
import StatusBadge from "./StatusBadge.vue";
import { getTrainingTypeMeta } from "@/utils/trainingTypeStyle";
import { basePaceAxis, formatPaceSeconds, nullableMetric } from "@/utils/chartTheme";

describe("GaitLogic Design System Components & Chart Helpers", () => {
  it("maps training types to Chinese labels and semantic tokens without altering enums", () => {
    expect(getTrainingTypeMeta("threshold").label).toBe("阈值训练");
    expect(getTrainingTypeMeta("interval_speed").shortLabel).toBe("间歇");
    expect(getTrainingTypeMeta("long_run").key).toBe("long");
    expect(getTrainingTypeMeta("rest").label).toBe("休息日");

    const badge = mount(TrainingTypeBadge, { props: { type: "threshold" } });
    expect(badge.text()).toBe("阈值训练");
    const compact = mount(TrainingTypeBadge, { props: { type: "interval", compact: true } });
    expect(compact.text()).toBe("间歇");
  });

  it("renders status badges with explicit text labels and tone classes", () => {
    const badge = mount(StatusBadge, { props: { label: "状态良好", tone: "success" } });
    expect(badge.text()).toBe("状态良好");
    expect(badge.classes()).toContain("tone-success");
  });

  it("keeps missing chart values as gaps instead of zero and inverts pace axes", () => {
    expect(nullableMetric(null)).toBe("-");
    expect(nullableMetric(undefined)).toBe("-");
    expect(nullableMetric("")).toBe("-");
    expect(nullableMetric(0)).toBe(0);
    expect(nullableMetric(12.5)).toBe(12.5);

    const paceAxis = basePaceAxis();
    expect(paceAxis.inverse).toBe(true);
    expect(formatPaceSeconds(275)).toBe("4:35 /km");
    expect(formatPaceSeconds(null)).toBe("—");
  });
});
