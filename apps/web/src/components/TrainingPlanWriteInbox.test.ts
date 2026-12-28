import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, expect, it, vi } from "vitest";
import TrainingPlanWriteInbox from "./TrainingPlanWriteInbox.vue";

const { get, post, confirm } = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn(), confirm: vi.fn() }));
vi.mock("@/api/request", () => ({ default: { get, post } }));
vi.mock("element-plus", () => ({ ElMessageBox: { confirm } }));

const draft = {
  proposal_ref: "synthetic-proposal", content_hash: "a".repeat(64), state: "PENDING",
  preview: {
    operation: { date: "2026-12-03", session_index: 1, operation: "CREATE" }, before: null,
    after: { planned_content: "1600米法特莱克\n4 组 ×（跑步 1600 米 3:20–3:30/km；恢复慢跑 400 米）",
      main_type_normalized: "mixed", planned_distance_km: "13.00", target_pace_text: "3:20–3:30/km" },
  },
};
const stubs = { ElButton: { template: "<button><slot /></button>" } };
beforeEach(() => { vi.resetAllMocks(); get.mockResolvedValue([draft]); });

it("renders a mixed changeset with accurate units and opts into its preview contract", async () => {
  const item = { ...draft, preview: { version: 4, entries: [
    { index: 0, operation: "MOVE_WORKOUT", ref: 5, before: { workout_date: "2026-12-03", session_index: 2 },
      after: { workout_date: "2026-12-04", session_index: 1 } },
    { index: 1, operation: "CANCEL_WORKOUT", ref: 6, cancellation_reason: "合成取消原因", after: {} },
  ], impact: { weekly: [{ cycle: 2, week_start: "2026-11-30",
    before: { distance_km: { kind: "EXACT", value: 8 }, duration_s: { kind: "UNKNOWN", value: null } },
    after: { distance_km: { kind: "ESTIMATED", value: 5 } },
  }] } } };
  get.mockResolvedValueOnce([item]);
  const wrapper = mount(TrainingPlanWriteInbox, { global: { stubs } });
  await flushPromises();
  expect(wrapper.text()).toContain("移动课程");
  expect(wrapper.text()).toContain("合成取消原因");
  expect(wrapper.text()).toContain("8 km → 约 5 km");
  expect(wrapper.text()).toContain("未知");
  confirm.mockResolvedValueOnce("confirm");
  post.mockResolvedValueOnce({ ...item, state: "APPROVED" });
  await wrapper.findAll("button").find(b => b.text() === "确认此提案")!.trigger("click");
  await flushPromises();
  expect(post).toHaveBeenCalledWith("/training-plan-write/proposals/synthetic-proposal/approve",
    { content_hash: draft.content_hash, preview_contract: "TRAINING_PLAN_CHANGES_V1" }, { skipErrorMessage: true });
});

it("displays the template definition before sending the supported preview contract", async () => {
  const item = { ...draft, preview: { library_preview: {
    operation: "CREATE_TEMPLATE", before: null, after: { scope: "MAIN_SET_ONLY", specification: { name: "组合间歇" } },
  } } };
  get.mockResolvedValueOnce([item]);
  const wrapper = mount(TrainingPlanWriteInbox, { global: { stubs } });
  await flushPromises();
  expect(wrapper.text()).toContain("新增课程模板");
  expect(wrapper.text()).toContain("组合间歇");
  confirm.mockResolvedValueOnce("confirm");
  post.mockResolvedValueOnce({ ...item, state: "APPROVED" });
  await wrapper.findAll("button").find(b => b.text() === "确认此提案")!.trigger("click");
  await flushPromises();
  expect(post).toHaveBeenCalledWith("/training-plan-write/proposals/synthetic-proposal/approve",
    { content_hash: draft.content_hash, preview_contract: "TRAINING_MANAGEMENT_V1" }, { skipErrorMessage: true });
});

it("shows the workout preview and only sends its hash after the browser confirmation", async () => {
  const wrapper = mount(TrainingPlanWriteInbox, { global: { stubs } });
  await flushPromises();
  expect(wrapper.text()).toContain("4 组 ×");
  expect(wrapper.text()).toContain("3:20–3:30/km");
  expect(post).not.toHaveBeenCalled();
  const button = wrapper.findAll("button").find(b => b.text() === "确认此提案")!;
  confirm.mockRejectedValueOnce("cancel");
  await button.trigger("click");
  await flushPromises();
  expect(post).not.toHaveBeenCalled();
  confirm.mockResolvedValueOnce("confirm");
  post.mockResolvedValueOnce({ ...draft, state: "APPROVED" });
  await button.trigger("click");
  await flushPromises();
  expect(post).toHaveBeenCalledWith("/training-plan-write/proposals/synthetic-proposal/approve",
    { content_hash: draft.content_hash }, { skipErrorMessage: true });
  expect(wrapper.text()).toContain("已确认，待 MCP 执行");
});

it("keeps the calendar usable when the feature is disabled", async () => {
  get.mockRejectedValueOnce(new Error("disabled"));
  const wrapper = mount(TrainingPlanWriteInbox, { global: { stubs } });
  await flushPromises();
  expect(wrapper.text()).not.toContain("MCP 课表提案");
});

it("shows all sessions in a batch and requires confirmation before sending a rejection", async () => {
  const batch = { ...draft, preview: { entries: [draft.preview, {
    ...draft.preview,
    operation: { ...draft.preview.operation, session_index: 2 },
    after: { ...draft.preview.after, planned_content: "下午 15×400m" },
  }] } };
  get.mockResolvedValueOnce([batch]);
  const wrapper = mount(TrainingPlanWriteInbox, { global: { stubs } });
  await flushPromises();
  expect(wrapper.text()).toContain("2 堂课");
  expect(wrapper.text()).toContain("下午 15×400m");
  expect(post).not.toHaveBeenCalled();
  confirm.mockResolvedValueOnce("confirm");
  post.mockResolvedValueOnce({ ...batch, state: "REJECTED" });
  await wrapper.findAll("button").find(button => button.text() === "拒绝提案")!.trigger("click");
  await flushPromises();
  expect(post).toHaveBeenCalledWith("/training-plan-write/proposals/synthetic-proposal/reject",
    { content_hash: draft.content_hash }, { skipErrorMessage: true });
  expect(wrapper.text()).toContain("已拒绝");
});
