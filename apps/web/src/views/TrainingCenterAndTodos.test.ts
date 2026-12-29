import { flushPromises, shallowMount } from "@vue/test-utils";
import { describe, expect, it, vi } from "vitest";
import TrainingCalendar from "./TrainingCalendar.vue";
import TaskCenterView from "./TaskCenterView.vue";
import TrainingPlanWriteInbox from "@/components/TrainingPlanWriteInbox.vue";

vi.mock("vue-router", () => ({
  useRoute: () => ({ query: {} }),
  useRouter: () => ({ push: vi.fn() }),
}));
vi.mock("@/api/trainingCalendar", () => ({
  getTrainingCalendar: vi.fn().mockResolvedValue({
    summary: { planned_distance_km: 0, actual_distance_km: 0, completion_rate: 0, completed_days: 0, missed_days: 0 },
    days: [],
  }),
}));
vi.mock("@/api/trainingCycles", () => ({
  getActiveTrainingCycle: vi.fn().mockResolvedValue(null),
  listTrainingCycles: vi.fn().mockResolvedValue([]),
}));
vi.mock("@/api/simplifiedWorkflow", () => ({
  getTodos: vi.fn().mockResolvedValue({ items: [], total: 0 }),
  completeTodo: vi.fn().mockResolvedValue({ items: [], total: 0 }),
}));
vi.mock("@/api/runnerState", () => ({
  getCurrentRunnerState: vi.fn().mockResolvedValue({ snapshot: null }),
}));
vi.mock("@/api/mobileTraining", () => ({
  getMobileTraining: vi.fn().mockResolvedValue({ as_of: "2026-12-29", range_start: "2026-12-23", range_end: "2026-12-29", items: [], summary: { total_distance_km: 0, total_sessions: 0 }, details_complete: true, next_cursor: null }),
  getMobileSeries: vi.fn().mockResolvedValue({ as_of: "2026-12-29", range_start: "2026-12-23", range_end: "2026-12-29", items: [], gaps: [], unresolved_activity_count: 0 }),
  getMobileActivities: vi.fn().mockResolvedValue({ as_of: "2026-12-29", range_start: "2026-12-23", range_end: "2026-12-29", items: [], summary: { total_activities: 0, completed_workout_logs: 0, total_distance_km: null, unresolved_activity_count: 0 } }),
  getDailyTrainingLoad: vi.fn().mockResolvedValue({ items: [] }),
  getNativeTrainingLoad: vi.fn().mockResolvedValue({ items: [] }),
}));
vi.mock("@/api/auth", () => ({ getStoredToken: () => "tok" }));

describe("MCP proposal placement IA", () => {
  it("removes TrainingPlanWriteInbox from TrainingCalendar workbench", async () => {
    const wrapper = shallowMount(TrainingCalendar, {
      global: {
        stubs: {
          PageHeader: { template: "<header />" },
          WorkoutLibraryPanel: { template: "<div />" },
          ElDatePicker: { template: "<input />" },
          ElSelect: { template: "<select />" },
          ElOption: { template: "<option />" },
          ElButton: { template: "<button><slot /></button>" },
          ElEmpty: { template: "<div />" },
        },
        directives: { loading: () => {} },
      },
    });
    await flushPromises();
    expect(wrapper.findComponent(TrainingPlanWriteInbox).exists()).toBe(false);
    expect(wrapper.text()).not.toContain("MCP 课表提案");
  });

  it("keeps TrainingPlanWriteInbox accessible inside TaskCenterView", async () => {
    const wrapper = shallowMount(TaskCenterView, {
      global: {
        stubs: {
          PageHeader: { template: "<header />" },
          TrainingPlanWriteInbox: { props: ["hideWhenEmpty"], template: "<section class='inbox-stub' :data-hide='String(hideWhenEmpty)' />" },
          ElIcon: { template: "<i />" },
          ElTag: { template: "<span />" },
          ElButton: { template: "<button><slot /></button>" },
          ElEmpty: { template: "<div />" },
        },
      },
    });
    await flushPromises();
    const inbox = wrapper.find(".inbox-stub");
    expect(inbox.exists()).toBe(true);
    expect(inbox.attributes("data-hide")).toBe("true");
  });
});
