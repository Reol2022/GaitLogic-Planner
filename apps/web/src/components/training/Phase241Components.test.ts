import { flushPromises, mount } from "@vue/test-utils";
import { describe, expect, it, vi } from "vitest";
import TrainingTypeChart from "./TrainingTypeChart.vue";
import TrainingCalendarTab from "./TrainingCalendarTab.vue";
import TrainingActivitiesTab from "./TrainingActivitiesTab.vue";
import RollingMileageHeroCard from "./RollingMileageHeroCard.vue";

vi.mock("vue-router", () => ({
  useRouter: () => ({ push: vi.fn() }),
}));

vi.mock("@/api/mobileTraining", () => ({
  getMobileActivities: vi.fn().mockResolvedValue({
    as_of: "2026-12-29",
    range_start: "2026-12-29",
    range_end: "2026-12-29",
    items: [],
    summary: { total_activities: 0, completed_workout_logs: 0, total_distance_km: null, unresolved_activity_count: 0 },
  }),
}));

vi.mock("echarts", () => ({
  init: vi.fn(() => ({
    setOption: vi.fn(),
    resize: vi.fn(),
    dispose: vi.fn(),
    getDom: () => null,
  })),
}));

describe("Phase 2.4.1 Training Center components", () => {
  it("TrainingTypeChart renders unclassified state without donut when all records are unclassified", () => {
    const wrapper = mount(TrainingTypeChart, {
      props: {
        items: [
          {
            record_ref: "workout_log:1",
            date: "2026-12-29",
            distance_km: 10,
            duration_seconds: 3200,
            average_pace_seconds_per_km: 320,
            average_heart_rate: 145,
            rpe: 5,
            actual_training_type: null,
            planned_training_type: null,
            source: "garmin",
          },
          {
            record_ref: "workout_log:2",
            date: "2026-12-28",
            distance_km: 6.5,
            duration_seconds: 2100,
            average_pace_seconds_per_km: 323,
            average_heart_rate: 140,
            rpe: 4,
            actual_training_type: "unknown",
            planned_training_type: null,
            source: "garmin",
          },
        ],
      },
    });
    expect(wrapper.find(".gl-type-unclassified").exists()).toBe(true);
    expect(wrapper.find(".gl-type-donut").exists()).toBe(false);
    expect(wrapper.text()).toContain("全部未分类");
    expect(wrapper.text()).toContain("16.5 km");
    expect(wrapper.text()).toContain("2 条记录");
  });

  it("TrainingCalendarTab separates unplanned activity summary from formal plan content and distinguishes counts", async () => {
    const wrapper = mount(TrainingCalendarTab, {
      props: {
        month: "2026-12",
        cycleId: 1,
        cycles: [],
        loading: false,
        calendar: {
          month: "2026-12",
          summary: {
            planned_distance_km: "20.00",
            actual_distance_km: "28.50",
            completion_rate: "1.43",
            completed_days: 4,
            missed_days: 1,
            training_days: 4,
            total_activities: 5,
            planned_days: 3,
            planned_completed_days: 2,
          },
          days: [
            {
              date: "2026-12-29",
              weekday: "周二",
              planned_workout_id: null,
              planned_content: null,
              planned_distance_km: null,
              main_type: "unknown",
              status_normalized: "completed_normal",
              actual_distance_km: "10.00",
              avg_pace_seconds_per_km: 330,
              avg_heart_rate: 144,
              day_state: "unplanned_activity",
              has_plan: false,
              has_confirmed_rest: false,
              actual_activity_count: 1,
              activity_summary: "计划外晨跑",
              total_duration_seconds: 3300,
              moving_time_seconds: 3180,
              pace_basis: "timer",
            },
          ],
        },
      },
      global: {
        stubs: {
          ElDatePicker: { template: "<input />" },
          ElSelect: { template: "<select><slot /></select>" },
          ElOption: { template: "<option />" },
          ElButton: { template: "<button><slot /></button>" },
          ElEmpty: { template: "<div />" },
        },
      },
    });
    await flushPromises();
    const summaryText = wrapper.find(".gl-cal-summary").text();
    expect(summaryText).toContain("4 天");
    expect(summaryText).toContain("5 条独立活动");
    expect(summaryText).toContain("2/3 天");

    const detailText = wrapper.find(".gl-cal-detail").text();
    expect(detailText).toContain("当日无正式训练计划");
    expect(detailText).toContain("计划外活动摘要");
    expect(detailText).toContain("计划外晨跑");
    expect(detailText).toContain("5:30/km");
    expect(detailText).toContain("计时 55:00 · 移动 53:00");
  });

  it("TrainingActivitiesTab keeps same-day activities separate and switches cleanly", () => {
    const items = [
      {
        id: "log:1:act:1",
        record_ref: "workout_log:1",
        activity_ref: "external_activity:1",
        workout_log_id: 1,
        planned_workout_id: null,
        date: "2026-12-29",
        start_time_local: "2026-12-29T07:00:00",
        timezone: "Asia/Shanghai",
        title: "热身跑",
        training_type: "easy",
        planned_training_type: null,
        distance_km: 2.0,
        duration_seconds: 660,
        average_pace_seconds_per_km: 330,
        average_heart_rate: 136,
        rpe: null,
        source: "garmin",
        association_status: "unplanned_log" as const,
        is_unplanned: true,
        linked_activity_count: 2,
      },
      {
        id: "log:1:act:2",
        record_ref: "workout_log:1",
        activity_ref: "external_activity:2",
        workout_log_id: 1,
        planned_workout_id: null,
        date: "2026-12-29",
        start_time_local: "2026-12-29T07:20:00",
        timezone: "Asia/Shanghai",
        title: "主课跑",
        training_type: "tempo",
        planned_training_type: null,
        distance_km: 8.0,
        duration_seconds: 2400,
        average_pace_seconds_per_km: 300,
        average_heart_rate: 158,
        rpe: null,
        source: "garmin",
        association_status: "unplanned_log" as const,
        is_unplanned: true,
        linked_activity_count: 2,
      },
    ];
    const wrapper = mount(TrainingActivitiesTab, {
      props: {
        days: 7,
        rangeStart: "2026-12-23",
        rangeEnd: "2026-12-29",
        items,
        loading: false,
        error: "",
      },
      global: { stubs: { ElEmpty: { template: "<div />" } } },
    });
    expect(wrapper.text()).toContain("2 条活动");
    expect(wrapper.text()).toContain("合计 10.00 km");
    expect(wrapper.text()).toContain("热身跑");
    expect(wrapper.text()).toContain("主课跑");
  });

  it("RollingMileageHeroCard exposes bar/line toggle when enabled", async () => {
    const wrapper = mount(RollingMileageHeroCard, {
      props: {
        days: 7,
        totalDistanceKm: 12.5,
        rangeStart: "2026-12-23",
        rangeEnd: "2026-12-29",
        allowChartTypeToggle: true,
        loading: false,
        error: "",
        series: [
          { date: "2026-12-28", distance_km: 5.0, session_count: 1, missing_distance_count: 0, status: "RECORDED_TRAINING" },
          { date: "2026-12-29", distance_km: null, session_count: 0, missing_distance_count: 0, status: "NO_RECORDED_TRAINING" },
        ],
      },
    });
    const lineBtn = wrapper.findAll('button[role="tab"]').find((b) => b.text() === "折线");
    expect(lineBtn).toBeTruthy();
    await lineBtn!.trigger("click");
    expect(wrapper.text()).toContain("缺失日断线");
  });
});
