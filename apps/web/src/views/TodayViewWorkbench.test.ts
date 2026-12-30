import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";
import TodayView from "./TodayView.vue";
import MetricDisplay from "@/design-system/components/MetricDisplay.vue";
import { localDate } from "@/utils/coreExperience";
import {
  buildLoadKpiCard,
  computeNaturalWeekQueryEnd,
  computeRollingAnchorDate,
  localizeCoachEvaluationSummary,
  ruleCodeLabel,
} from "@/utils/todayWorkbench";

const pushMock = vi.fn();
vi.mock("vue-router", () => ({
  useRouter: () => ({ push: pushMock }),
}));

const listTodayWorkoutsMock = vi.fn();
const listPlannedWorkoutsMock = vi.fn();
const getMobileTrainingMock = vi.fn();
const getMobileSeriesMock = vi.fn();
const getMobileActivitiesMock = vi.fn();
const getTodayReadinessMock = vi.fn();
const getCurrentRunnerStateMock = vi.fn();
const getTodayRuleEvaluationMock = vi.fn();
const getTodayDashboardMock = vi.fn();
const listTrainingCyclesMock = vi.fn();
const getActiveTrainingCycleMock = vi.fn();

vi.mock("@/api/plannedWorkouts", () => ({
  listTodayWorkouts: (...args: unknown[]) => listTodayWorkoutsMock(...args),
  listPlannedWorkouts: (...args: unknown[]) => listPlannedWorkoutsMock(...args),
}));
vi.mock("@/api/trainingCycles", () => ({
  listTrainingCycles: (...args: unknown[]) => listTrainingCyclesMock(...args),
  getActiveTrainingCycle: (...args: unknown[]) => getActiveTrainingCycleMock(...args),
}));
vi.mock("@/api/workoutLogs", () => ({
  updateWorkoutLog: vi.fn().mockResolvedValue({}),
}));
vi.mock("@/api/trainingReadiness", () => ({
  getTodayReadiness: (...args: unknown[]) => getTodayReadinessMock(...args),
  recalculateReadiness: vi.fn().mockResolvedValue(null),
}));
vi.mock("@/api/ruleLoop", () => ({
  getTodayRuleEvaluation: (...args: unknown[]) => getTodayRuleEvaluationMock(...args),
  recalculateTodayRuleEvaluation: vi.fn().mockResolvedValue(null),
}));
vi.mock("@/api/runnerState", () => ({
  getCurrentRunnerState: (...args: unknown[]) => getCurrentRunnerStateMock(...args),
}));
vi.mock("@/api/mobileTraining", () => ({
  getMobileTraining: (...args: unknown[]) => getMobileTrainingMock(...args),
  getMobileSeries: (...args: unknown[]) => getMobileSeriesMock(...args),
  getMobileActivities: (...args: unknown[]) => getMobileActivitiesMock(...args),
  getMobileTrainingDetail: vi.fn().mockResolvedValue(null),
}));
vi.mock("@/api/usageEvents", () => ({
  trackUsageEvent: vi.fn(),
}));
vi.mock("@/api/dataSync", () => ({
  listDataSyncProviders: vi.fn().mockResolvedValue({ providers: [] }),
  getDataSyncSummary: vi.fn().mockResolvedValue({ providers: [], connected_count: 1, needs_review_count: 0, failed_job_count: 0 }),
  startDataSync: vi.fn().mockResolvedValue({}),
}));
vi.mock("@/api/simplifiedWorkflow", () => ({
  getTodayDashboard: (...args: unknown[]) => getTodayDashboardMock(...args),
}));
vi.mock("@/composables/useNotifications", () => ({
  notifyStateChanged: vi.fn(),
}));

const TODAY = localDate();

function setupBaseMocks() {
  listTrainingCyclesMock.mockResolvedValue([{ id: 1, name: "春季半马备赛", status: "active" }]);
  getActiveTrainingCycleMock.mockResolvedValue({ id: 1, name: "春季半马备赛", status: "active" });
  listPlannedWorkoutsMock.mockResolvedValue([
    {
      id: 101,
      cycle_id: 1,
      block_id: 1,
      workout_date: TODAY,
      session_index: 1,
      planned_content: "轻松跑 8 km",
      planned_distance_km: 8,
      main_type_normalized: "easy",
      target_pace_text: "5:30/km",
      sort_order: 1,
      is_locked: false,
      plan_version: 1,
      created_at: "",
      updated_at: "",
    },
  ]);
  listTodayWorkoutsMock.mockResolvedValue([
    {
      id: 101,
      cycle_id: 1,
      block_id: 1,
      workout_date: TODAY,
      session_index: 1,
      planned_content: "轻松跑 8 km",
      planned_distance_km: 8,
      main_type_normalized: "easy",
      target_pace_text: "5:30/km",
      sort_order: 1,
      is_locked: false,
      plan_version: 1,
      created_at: "",
      updated_at: "",
      workout_log: null,
    },
  ]);
  getMobileTrainingMock.mockImplementation(({ start_date, end_date }: { start_date: string; end_date: string }) => {
    const spanDays = Math.round((new Date(end_date).getTime() - new Date(start_date).getTime()) / 86400000) + 1;
    if (spanDays >= 28) {
      return Promise.resolve({
        as_of: TODAY,
        range_start: start_date,
        range_end: end_date,
        items: [],
        summary: { total_distance_km: 120.5, total_sessions: 14, unresolved_activity_count: 0 },
        details_complete: true,
        next_cursor: null,
      });
    }
    if (spanDays === 7) {
      return Promise.resolve({
        as_of: TODAY,
        range_start: start_date,
        range_end: end_date,
        items: [],
        summary: { total_distance_km: 38.4, total_sessions: 4, unresolved_activity_count: 0 },
        details_complete: true,
        next_cursor: null,
      });
    }
    // Natural week (distinct value from rolling 7d!)
    return Promise.resolve({
      as_of: TODAY,
      range_start: start_date,
      range_end: end_date,
      items: [],
      summary: { total_distance_km: 16.2, total_sessions: 2, unresolved_activity_count: 0 },
      details_complete: true,
      next_cursor: null,
    });
  });
  getMobileSeriesMock.mockResolvedValue({
    as_of: TODAY,
    range_start: TODAY,
    range_end: TODAY,
    items: [
      { date: TODAY, distance_km: 6.2, session_count: 1, missing_distance_count: 0, status: "RECORDED_TRAINING" },
    ],
    gaps: [],
    unresolved_activity_count: 0,
  });
  getMobileActivitiesMock.mockResolvedValue({
    as_of: TODAY,
    range_start: TODAY,
    range_end: TODAY,
    items: [
      {
        id: "act-1",
        record_ref: "external_activity:11",
        activity_ref: "external_activity:11",
        workout_log_id: null,
        planned_workout_id: null,
        date: TODAY,
        start_time_local: `${TODAY}T06:50:00`,
        timezone: "Asia/Shanghai",
        title: "晨间轻松跑",
        training_type: "easy",
        planned_training_type: null,
        distance_km: 6.45,
        duration_seconds: 2100,
        average_pace_seconds_per_km: 325,
        average_heart_rate: 141,
        rpe: null,
        source: "garmin",
        association_status: "unlinked_activity",
        is_unplanned: true,
        linked_activity_count: 1,
      },
    ],
    summary: { total_activities: 1, completed_workout_logs: 0, total_distance_km: 6.45, unresolved_activity_count: 0 },
  });
  getTodayReadinessMock.mockResolvedValue({
    assessment: {
      id: 1,
      assessment_date: TODAY,
      status: "insufficient_data",
      data_quality: "low",
      metrics_json: { load_change_percentage: 42.5 },
      reasons_json: ["样本不足"],
      recommendations_json: [],
      algorithm_version: "1",
      threshold_version: "1",
      generated_at: "",
      created_at: "",
      updated_at: "",
    },
    recovery_checkin_completed: false,
  });
  getCurrentRunnerStateMock.mockResolvedValue({ snapshot: null });
  getTodayRuleEvaluationMock.mockResolvedValue({
    validation_status: "passed",
    title: "Keep plan",
    message: "KEEP_PLAN with READINESS_LOW",
    data_limited: true,
    decision_readiness: "PARTIAL",
    data_limitations: [],
    summary: { blocking: 0, high: 0, caution: 0, notice: 0, info: 0 },
    evaluation: {
      context_type: "daily_adjustment",
      final_action: "keep_plan",
      matched_rules: [{ rule_code: "DAILY_LOAD_SPIKE_NOTICE", rule_version: "1", severity: "notice", priority: 10, action: "monitor", explanation: "负荷波动偏大。", output: {} }],
      conflict_resolution: {},
      recommendations: [],
      rule_status_counts: {},
      rule_traces: [],
      engine_version: "1",
      ruleset_version: "1",
    },
  });
  getTodayDashboardMock.mockResolvedValue({
    today: TODAY,
    has_active_cycle: true,
    lifecycle: { state: "active" },
    workouts: [],
    tasks: [],
    data_sync: { providers: [{ provider: "garmin", connected: true, status: "connected", auto_import_enabled: true, auto_sync_enabled: false }], connected_count: 1, needs_review_count: 0, failed_job_count: 0 },
    recovery_checkin_completed: false,
  });
}

function mountToday() {
  return mount(TodayView, {
    global: {
      stubs: {
        RollingMileageHeroCard: {
          props: ["days", "totalDistanceKm"],
          emits: ["changeDays"],
          template: `<div class="rolling-stub" :data-days="days" :data-total="totalDistanceKm"><button class="switch-28" @click="$emit('changeDays', 28)">28d</button><button class="switch-7" @click="$emit('changeDays', 7)">7d</button></div>`,
        },
        ActivityDetailDrawer: {
          props: ["open", "recordRef", "activityRef"],
          template: `<div class="drawer-stub" :data-open="String(open)" :data-ref="recordRef || ''" />`,
        },
        Dialog: { template: `<div v-if="modelValue"><slot /><slot name="footer" /></div>`, props: ["modelValue", "title"] },
        BottomSheet: { template: `<div v-if="modelValue"><slot /><slot name="footer" /></div>`, props: ["modelValue", "title"] },
        teleport: true,
      },
    },
  });
}

describe("Phase 2.4 Web Home Workbench helpers", () => {
  it("supports MetricDisplay showSign while preserving null placeholder", () => {
    const pos = mount(MetricDisplay, { props: { value: 12.3, decimals: 1, unit: "%", showSign: true, animate: false } });
    expect(pos.text()).toContain("+12.3");
    const neg = mount(MetricDisplay, { props: { value: -5.2, decimals: 1, unit: "%", showSign: true, animate: false } });
    expect(neg.text()).toContain("-5.2");
    const missing = mount(MetricDisplay, { props: { value: null, decimals: 1, unit: "%", showSign: true, animate: false } });
    expect(missing.text()).toBe("—");
  });

  it("clamps future rolling anchor and natural week windows cleanly", () => {
    expect(computeRollingAnchorDate("2026-12-30", "2026-12-29")).toBe("2026-12-29");
    expect(computeRollingAnchorDate("2026-12-27", "2026-12-29")).toBe("2026-12-27");
    expect(computeNaturalWeekQueryEnd("2027-01-04", "2027-01-10", "2026-12-29")).toBeNull();
    expect(computeNaturalWeekQueryEnd("2026-12-28", "2027-01-03", "2026-12-29")).toBe("2026-12-29");
  });

  it("localizes rule codes and English rule messages into Chinese", () => {
    expect(ruleCodeLabel("DAILY_PAIN_REVIEW_REQUIRED")).toBe("疼痛风险提醒");
    expect(ruleCodeLabel("UNKNOWN_CUSTOM_RULE_XYZ")).toBe("训练规则提醒");
    const copy = localizeCoachEvaluationSummary({
      ruleEvaluation: {
        validation_status: "passed",
        title: "Keep",
        message: "KEEP_PLAN with low data",
        data_limited: true,
        decision_readiness: "PARTIAL",
        data_limitations: [],
        summary: { blocking: 0, high: 0, caution: 0, notice: 0, info: 0 },
        evaluation: { context_type: "daily_adjustment", final_action: "keep_plan", matched_rules: [], conflict_resolution: {}, recommendations: [], rule_status_counts: {}, rule_traces: [], engine_version: "1", ruleset_version: "1" },
      },
      workouts: [],
      hasActualWorkout: false,
      todayActivities: [],
    });
    expect(copy).toContain("按计划执行");
    expect(copy).not.toMatch(/\bKEEP_PLAN\b/);
  });

  it("marks low data quality load change honestly as low-quality reference", () => {
    const card = buildLoadKpiCard(
      {
        assessment: {
          id: 1,
          assessment_date: TODAY,
          status: "insufficient_data",
          data_quality: "low",
          metrics_json: { load_change_percentage: 55.2 } as never,
          reasons_json: [],
          recommendations_json: [],
          algorithm_version: "1",
          threshold_version: "1",
          generated_at: "",
          created_at: "",
          updated_at: "",
        },
        recovery_checkin_completed: false,
      },
      null,
      true,
    );
    expect(card.badge).toBe("低质量");
    expect(card.subtext).toContain("仅供参考");
    expect(card.tone).toBe("warn");
  });
});

import { useTheme } from "@/design-system/composables/useTheme";

describe("Phase 2.4 TodayView workbench", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    useTheme().preference.value.reducedMotion = true;
    setupBaseMocks();
  });

  it("separates natural week from rolling 7d KPIs, caches 7d/28d toggle, and removes duplicate sync card", async () => {
    const wrapper = mountToday();
    await flushPromises();

    // No duplicate sync card inside home body
    expect(wrapper.find(".gl-area-sync").exists()).toBe(false);

    const kpis = wrapper.findAll(".gl-wb-kpi-card");
    expect(kpis).toHaveLength(4);
    expect(kpis[0].text()).toContain("本自然周跑量");
    expect(kpis[1].text()).toContain("近 7 天活动");
    expect(kpis[2].text()).toContain("近 7 天训练天数");
    expect(kpis[3].text()).toContain("低质量");

    // Gilo coach copy must be Chinese and omit duplicate 评估依据 / 信息提示 rows
    const coachCard = wrapper.find(".gl-area-coach");
    const coachText = wrapper.find(".gl-coach-copy").text();
    expect(coachText).toContain("按计划执行");
    expect(coachText).not.toMatch(/\bKEEP_PLAN\b/);
    expect(coachCard.text()).not.toContain("评估依据");
    expect(coachCard.text()).not.toContain("信息提示");

    // Recovery summary preserves uncertainty notice and moves details into button entry
    const recCard = wrapper.find(".gl-area-recovery");
    expect(recCard.text()).toContain("数据不足");
    expect(recCard.find(".gl-rs-detail-btn").exists()).toBe(true);

    // Switch chart to 28d -> KPI 7d activity stays intact, switching back to 7d hits cache
    const kpi7Before = kpis[1].text();
    const callsBefore28 = getMobileTrainingMock.mock.calls.length;
    await wrapper.find(".switch-28").trigger("click");
    await flushPromises();
    expect(wrapper.find(".rolling-stub").attributes("data-days")).toBe("28");
    expect(wrapper.find(".rolling-stub").attributes("data-total")).toBe("120.5");
    expect(wrapper.findAll(".gl-wb-kpi-card")[1].text()).toBe(kpi7Before);
    const callsAfter28 = getMobileTrainingMock.mock.calls.length;
    expect(callsAfter28).toBe(callsBefore28 + 1);

    await wrapper.find(".switch-7").trigger("click");
    await flushPromises();
    expect(getMobileTrainingMock.mock.calls.length).toBe(callsAfter28);
  });

  it("shows actual activities when there is no planned workout and opens ActivityDetailDrawer on click", async () => {
    listTodayWorkoutsMock.mockResolvedValue([]);
    getTodayRuleEvaluationMock.mockResolvedValue(null);
    const wrapper = mountToday();
    await flushPromises();

    expect(wrapper.find(".gl-area-today").text()).toContain("无排课 · 有活动");
    expect(wrapper.find(".gl-area-today").text()).toContain("晨间轻松跑");
    expect(wrapper.find(".gl-area-today").text()).toContain("6.45");
    expect(wrapper.find(".gl-coach-copy").text()).toContain("无正式课表");

    await wrapper.find(".gl-recent-act-row").trigger("click");
    await flushPromises();
    expect(wrapper.find(".drawer-stub").attributes("data-open")).toBe("true");
    expect(wrapper.find(".drawer-stub").attributes("data-ref")).toBe("external_activity:11");
  });

  it("renders same-day independent runs as separate rows without merging", async () => {
    getMobileActivitiesMock.mockResolvedValue({
      as_of: TODAY,
      range_start: TODAY,
      range_end: TODAY,
      items: [
        {
          id: "log:1:act:2",
          record_ref: "workout_log:1",
          activity_ref: "external_activity:2",
          workout_log_id: 1,
          planned_workout_id: 101,
          date: TODAY,
          start_time_local: `${TODAY}T18:30:00`,
          timezone: "Asia/Shanghai",
          title: "晚间冷身跑",
          training_type: "recovery",
          planned_training_type: null,
          distance_km: 3.2,
          duration_seconds: 1080,
          average_pace_seconds_per_km: 338,
          average_heart_rate: 132,
          rpe: null,
          source: "garmin",
          association_status: "linked_to_plan",
          is_unplanned: false,
          linked_activity_count: 2,
        },
        {
          id: "log:1:act:1",
          record_ref: "workout_log:1",
          activity_ref: "external_activity:1",
          workout_log_id: 1,
          planned_workout_id: 101,
          date: TODAY,
          start_time_local: `${TODAY}T07:00:00`,
          timezone: "Asia/Shanghai",
          title: "晨间主课跑",
          training_type: "easy",
          planned_training_type: "easy",
          distance_km: 8.5,
          duration_seconds: 2640,
          average_pace_seconds_per_km: 311,
          average_heart_rate: 145,
          rpe: null,
          source: "garmin",
          association_status: "linked_to_plan",
          is_unplanned: false,
          linked_activity_count: 2,
        },
      ],
      summary: { total_activities: 2, completed_workout_logs: 1, total_distance_km: 11.7, unresolved_activity_count: 0 },
    });
    const wrapper = mountToday();
    await flushPromises();

    const rows = wrapper.findAll(".gl-recent-act-row");
    expect(rows).toHaveLength(2);
    expect(rows[0].text()).toContain("晚间冷身跑");
    expect(rows[0].text()).toContain("3.20");
    expect(rows[1].text()).toContain("晨间主课跑");
    expect(rows[1].text()).toContain("8.50");
  });

  it("shows error banner on load failure and recovers after retry", async () => {
    listTodayWorkoutsMock.mockRejectedValueOnce(new Error("boom"));
    const wrapper = mountToday();
    await flushPromises();

    expect(wrapper.find(".gl-alert-bar--err").exists()).toBe(true);
    await wrapper.find(".gl-alert-bar--err button").trigger("click");
    await flushPromises();
    expect(wrapper.find(".gl-alert-bar--err").exists()).toBe(false);
  });
});
