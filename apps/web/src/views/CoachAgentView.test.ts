import { flushPromises, shallowMount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";
import CoachAgentView from "./CoachAgentView.vue";

const api = vi.hoisted(() => ({
  createCoachConversation: vi.fn(),
  deleteCoachConversation: vi.fn(),
  getCoachAgentErrorMessage: vi.fn(() => "请求失败"),
  getCoachTimeline: vi.fn(),
  getDefaultCoachConversation: vi.fn(),
  searchCoachHistory: vi.fn(),
  getCoachMessageAround: vi.fn(),
  cancelCoachTurn: vi.fn(),
  eraseCoachMessage: vi.fn(),
  getCoachConversationTurnStatus: vi.fn(),
  listCoachConversations: vi.fn(),
  sendCoachConversationMessage: vi.fn(),
  updateCoachConversation: vi.fn(),
}));

vi.mock("@/api/coachAgent", () => api);
const entryRoute = vi.hoisted(() => ({ query: {} as Record<string, string>, path: "/coach", hash: "" }));
const entryRouter = vi.hoisted(() => ({ replace: vi.fn().mockResolvedValue(undefined), push: vi.fn() }));
vi.mock("vue-router", () => ({ useRoute: () => entryRoute, useRouter: () => entryRouter }));

const conversation = {
  id: "conversation-1",
  title: "主对话",
  status: "active" as const,
  created_at: "2026-10-01T08:00:00",
  updated_at: "2026-10-01T08:00:00",
  last_message_at: "2026-10-01T08:00:00",
  message_count: 2,
};

const stubs = {
  CoachMessageBody: { props: ["content"], template: "<p>{{ content }}</p>" },
  CoachStructuredResponse: {
    props: ["presentation", "hideKnowledgeBlocks", "disabled"],
    template: "<div class='stub-structured' :data-hide-kb='String(hideKnowledgeBlocks)' />",
  },
  BottomSheet: { props: ["modelValue", "title"], template: "<div class='stub-sheet'><slot /></div>" },
  AppIcon: { props: ["name"], template: "<i class='stub-icon' :data-name='name' />" },
  ElButton: { emits: ["click"], template: "<button @click='$emit(\"click\")'><slot /></button>" },
  ElInput: {
    props: ["modelValue", "disabled"],
    emits: ["update:modelValue", "keydown"],
    template: "<textarea :value='modelValue' :disabled='disabled' @input='$emit(\"update:modelValue\", $event.target.value)' />",
  },
};

function mountPage() {
  return shallowMount(CoachAgentView, { global: { stubs } });
}

describe("CoachAgentView Phase 2.1 primary continuous chat", () => {
  beforeEach(() => {
    entryRoute.query = {};
    vi.clearAllMocks();
    api.getDefaultCoachConversation.mockResolvedValue({ ...conversation, is_default: true });
    api.getCoachTimeline.mockResolvedValue({
      items: [
        {
          id: "user-1",
          role: "user",
          content: "帮我看看最近 7 天的跑量负荷",
          status: "completed",
          sequence_no: 1,
          evidence_refs: [],
          warnings: [],
          limitations: [],
          tool_calls: [],
          created_at: "2026-10-01T08:00:00",
        },
        {
          id: "message-1",
          role: "assistant",
          content: "虚构安全回答。",
          status: "completed",
          sequence_no: 2,
          evidence_refs: [
            {
              document_id: "doc-1",
              title: "负荷控制原则",
              section: "sec-1",
              source_id: "src-1",
              source_title: "公开指南",
              knowledge_version: "v2",
              evidence_level: "moderate",
              excerpt: "稳步递增跑量。",
              limitations: [],
            },
            {
              document_id: "doc-1",
              title: "负荷控制原则",
              section: "sec-1",
              source_id: "src-1",
              source_title: "公开指南",
              knowledge_version: "v2",
              evidence_level: "moderate",
              excerpt: "稳步递增跑量。",
              limitations: [],
            },
          ],
          warnings: [],
          limitations: [{ code: "LIMIT_1", message: "缺少睡眠基线" }],
          tool_calls: [],
          created_at: "2026-10-01T08:00:05",
          training_fact_context: {
            range_start: "2026-10-01",
            range_end: "2026-10-26",
            range_label: "本月截至当前日期",
            as_of: "2026-10-26",
            sources: ["GARMIN"],
            gaps: ["rpe"],
            issues: [],
          },
        },
      ],
      page: 1,
      page_size: 100,
      total: 2,
    });
    api.getCoachConversationTurnStatus.mockResolvedValue({
      conversation_id: conversation.id,
      message_id: "message-2",
      message_status: "completed",
      client_turn_id: "synthetic_turn",
      progress: { stage: "COMPLETED", sequence: 4, summary: [], terminal: true },
    });
  });

  it("opens the persisted draft job from the Gilo conversation", async () => {
    api.getCoachTimeline.mockResolvedValueOnce({
      items: [{
        id: "planning-message", role: "assistant", content: "已受理草稿生成。", status: "completed",
        sequence_no: 1, evidence_refs: [], warnings: [], limitations: [], tool_calls: [],
        created_at: "2026-12-30T08:00:00", plan_job_id: 31,
      }],
      next_before: null,
    });
    const wrapper = mountPage();
    await flushPromises();
    const button = wrapper.findAll("button").find((element) => element.text() === "查看训练计划草稿与进度");
    expect(button).toBeDefined();
    await button!.trigger("click");
    expect(entryRouter.push).toHaveBeenCalledWith({ path: "/ai-plan", query: { job_id: "31" } });
    wrapper.unmount();
  });

  it("loads only the single primary conversation without listing/managing conversations", async () => {
    const localSet = vi.spyOn(Storage.prototype, "setItem");
    const wrapper = mountPage();
    await flushPromises();
    expect(api.getDefaultCoachConversation).toHaveBeenCalledTimes(1);
    expect(api.listCoachConversations).not.toHaveBeenCalled();
    expect(api.getCoachTimeline).toHaveBeenCalledWith("conversation-1");
    expect(wrapper.find(".gl-coach-rail--left").exists()).toBe(false);
    expect(wrapper.text()).not.toContain("新建对话");
    expect(wrapper.text()).not.toContain("回到主对话");
    expect(wrapper.text()).not.toContain("历史与话题");
    expect(wrapper.text()).not.toContain("更多历史话题");
    expect(localSet).not.toHaveBeenCalled();
    localSet.mockRestore();
  });

  it("removes fact/limitation disclosure blocks and keeps deduplicated collapsed knowledge evidence", async () => {
    const wrapper = mountPage();
    await flushPromises();
    expect(wrapper.text()).toContain("虚构安全回答。");
    expect(wrapper.text()).not.toContain("训练事实与统计口径");
    expect(wrapper.text()).not.toContain("数据缺口与回答限制");
    expect(wrapper.text()).toContain("训练知识依据（1）");
    const details = wrapper.find(".evidence-details");
    expect(details.attributes("open")).toBeUndefined();
    const trigger = details.find(".gl-ev-trigger");
    expect(trigger.attributes("aria-expanded")).toBe("false");
    await trigger.trigger("click");
    expect(trigger.attributes("aria-expanded")).toBe("true");
    expect(details.find(".gl-accordion-body").classes()).toContain("is-open");
    expect(wrapper.find(".stub-structured").attributes("data-hide-kb")).toBe("true");
  });

  it("shows Gilo branding without calling provider on mount", async () => {
    const wrapper = mountPage();
    await flushPromises();
    expect(wrapper.text()).toContain("和 Gilo 聊训练");
    expect(wrapper.text()).toContain("Gilo · 洛教练");
    expect(api.sendCoachConversationMessage).not.toHaveBeenCalled();
    expect(wrapper.find(".gilo-signal").exists()).toBe(false);
    wrapper.unmount();
  });

  it("supports regenerating the latest assistant response with a fresh turn ID", async () => {
    api.sendCoachConversationMessage.mockResolvedValue({
      conversation_id: conversation.id,
      message_id: "message-3",
      status: "completed",
      content: "重新生成回答。",
    });
    const wrapper = mountPage();
    await flushPromises();
    const regenBtn = wrapper.findAll("button").find((b) => b.text().includes("重新生成"));
    expect(regenBtn).toBeDefined();
    await regenBtn!.trigger("click");
    await flushPromises();
    expect(api.sendCoachConversationMessage).toHaveBeenCalledWith(
      conversation.id,
      "帮我看看最近 7 天的跑量负荷",
      expect.any(String),
      expect.objectContaining({ onStage: expect.any(Function) }),
    );
    wrapper.unmount();
  });

  it("stops working effects after a failed request and keeps retry available", async () => {
    api.sendCoachConversationMessage.mockRejectedValue(new Error("synthetic provider unavailable"));
    api.getCoachConversationTurnStatus.mockRejectedValue(new Error("no durable reservation"));
    const wrapper = mountPage();
    await flushPromises();
    await wrapper.find("textarea").setValue("合成训练问题");
    await wrapper.find("form").trigger("submit");
    await flushPromises();
    expect(wrapper.find(".gilo-signal").exists()).toBe(false);
    expect(wrapper.find(".submit-error").text()).toContain("重试");
    expect(wrapper.find(".message-state").text()).toContain("未能完成");
    wrapper.unmount();
  });

  it("recovers a committed reply after the stream disconnects without resubmitting", async () => {
    api.sendCoachConversationMessage.mockRejectedValue(new Error("synthetic stream disconnect"));
    const wrapper = mountPage();
    await flushPromises();
    await wrapper.find("textarea").setValue("合成恢复请求");
    await wrapper.find("form").trigger("submit");
    await flushPromises();
    expect(api.sendCoachConversationMessage).toHaveBeenCalledTimes(1);
    expect(wrapper.text()).toContain("虚构安全回答。");
    expect(wrapper.find(".submit-error").exists()).toBe(false);
    wrapper.unmount();
  });

  it("puts contextual page questions directly into the primary conversation without creating a new thread", async () => {
    entryRoute.query = { topic: "today", date: "2026-11-05", from: "/my" };
    const wrapper = mountPage();
    await flushPromises();
    await wrapper.findAll("button").find((b) => b.text() === "放入对话")!.trigger("click");
    await flushPromises();
    expect(api.createCoachConversation).not.toHaveBeenCalled();
    expect(wrapper.find("textarea").element.value).toContain("2026-11-05");
    expect(api.sendCoachConversationMessage).not.toHaveBeenCalled();
    expect(wrapper.find(".context-entry").exists()).toBe(false);
    expect(entryRouter.replace).toHaveBeenCalledWith({ path: "/coach", query: { from: "/my" }, hash: "" });
    wrapper.unmount();
  });

  it("submits a message through the active primary conversation", async () => {
    api.sendCoachConversationMessage.mockResolvedValue({
      conversation_id: conversation.id,
      message_id: "message-2",
      status: "completed",
      content: "虚构安全回答。",
    });
    const wrapper = mountPage();
    await flushPromises();
    await wrapper.find("textarea").setValue("今天怎么练？");
    await wrapper.find("form").trigger("submit");
    await flushPromises();
    expect(api.sendCoachConversationMessage).toHaveBeenCalledWith(
      conversation.id,
      "今天怎么练？",
      expect.any(String),
      expect.objectContaining({ onStage: expect.any(Function) }),
    );
  });
});
