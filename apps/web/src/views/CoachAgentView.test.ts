import { flushPromises, shallowMount } from "@vue/test-utils";
import { ElMessage, ElMessageBox } from "element-plus";
import { beforeEach, describe, expect, it, vi } from "vitest";
import CoachConversationList from "@/components/coach/CoachConversationList.vue";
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
const entryRoute = vi.hoisted(() => ({ query: {} as Record<string, string>,path:'/coach',hash:'' }));
const entryRouter=vi.hoisted(()=>({replace:vi.fn().mockResolvedValue(undefined)}));
vi.mock('vue-router', () => ({ useRoute: () => entryRoute,useRouter:()=>entryRouter }));

const conversation = {
  id: "conversation-1",
  title: "昨天间歇练得怎么样？",
  status: "active" as const,
  created_at: "2026-10-01T08:00:00",
  updated_at: "2026-10-01T08:00:00",
  last_message_at: "2026-10-01T08:00:00",
  message_count: 2,
};

const stubs = {
  CoachMessageBody: { props: ["content"], template: "<p>{{ content }}</p>" },
  ElButton: { emits: ['click'], template: "<button @click='$emit(\"click\")'><slot /></button>" },
  ElInput: {
    props: ["modelValue", "disabled"],
    emits: ["update:modelValue", "keydown"],
    template: "<textarea :value='modelValue' :disabled='disabled' @input='$emit(\"update:modelValue\", $event.target.value)' />",
  },
  ElDrawer: { template: "<aside><slot /></aside>" },
  ElSkeleton: { template: "<div />" },
};

function mountPage() {
  return shallowMount(CoachAgentView, { global: { stubs } });
}

describe("CoachAgentView persistent chat", () => {
  beforeEach(() => {
    entryRoute.query = {};
    vi.clearAllMocks();
    api.listCoachConversations.mockResolvedValue({ items: [conversation], page: 1, page_size: 20, total: 1 });
    api.getDefaultCoachConversation.mockResolvedValue({ ...conversation, is_default: true });
    api.getCoachTimeline.mockResolvedValue({
      items: [{
        id: "message-1", role: "assistant", content: "虚构安全回答。", status: "completed", sequence_no: 2,
        evidence_refs: [], warnings: [], limitations: [], tool_calls: [], created_at: "2026-10-01T08:00:00",
        training_fact_context: {
          range_start: "2026-10-01", range_end: "2026-10-26", range_label: "本月截至当前日期",
          as_of: "2026-10-26", sources: ["GARMIN"], gaps: ["rpe"], issues: [],
        },
      }], page: 1, page_size: 100, total: 1,
    });
    api.getCoachConversationTurnStatus.mockResolvedValue({
      conversation_id: conversation.id,
      message_id: "message-2",
      message_status: "completed",
      client_turn_id: "synthetic_turn",
      progress: { stage: "COMPLETED", sequence: 4, summary: [], terminal: true },
    });
  });

  it("restores the default conversation without browser chat storage", async () => {
    const localSet = vi.spyOn(Storage.prototype, "setItem");
    const wrapper = mountPage();
    await flushPromises();
    expect(api.listCoachConversations).toHaveBeenCalledTimes(1);
    expect(api.getDefaultCoachConversation).toHaveBeenCalledTimes(1);
    expect(api.getCoachTimeline).toHaveBeenCalledWith("conversation-1");
    expect(wrapper.text()).toContain("虚构安全回答。");
    expect(wrapper.text()).toContain("训练事实与统计口径");
    expect(wrapper.text()).toContain("本月截至当前日期");
    expect(localSet).not.toHaveBeenCalled();
    localSet.mockRestore();
  });

  it('shows Gilo branding without changing stored content or calling the provider on mount',async()=>{
    const wrapper=mountPage();await flushPromises();expect(wrapper.text()).toContain('和 Gilo 聊训练');expect(wrapper.text()).toContain('Gilo · 洛教练');
    expect(api.sendCoachConversationMessage).not.toHaveBeenCalled();expect(wrapper.find('.gilo-signal').exists()).toBe(false);wrapper.unmount();
  });

  it('stops working effects after a failed request and keeps retry available',async()=>{
    api.sendCoachConversationMessage.mockRejectedValue(new Error('synthetic provider unavailable'));
    api.getCoachConversationTurnStatus.mockRejectedValue(new Error('no durable reservation'));
    const wrapper=mountPage();await flushPromises();await wrapper.find('textarea').setValue('合成训练问题');await wrapper.find('form').trigger('submit');await flushPromises();
    expect(wrapper.find('.gilo-signal').exists()).toBe(false);expect(wrapper.find('.submit-error').text()).toContain('重试');expect(wrapper.find('.message-state').text()).toContain('未能完成');wrapper.unmount();
  });

  it('recovers a committed reply after the stream disconnects without resubmitting',async()=>{
    api.sendCoachConversationMessage.mockRejectedValue(new Error('synthetic stream disconnect'));
    const wrapper=mountPage();await flushPromises();
    await wrapper.find('textarea').setValue('合成恢复请求');await wrapper.find('form').trigger('submit');await flushPromises();
    expect(api.sendCoachConversationMessage).toHaveBeenCalledTimes(1);
    expect(wrapper.text()).toContain('虚构安全回答。');
    expect(wrapper.find('.submit-error').exists()).toBe(false);wrapper.unmount();
  });

  it('prepares a page question in a new conversation without sending or changing plans', async () => {
    entryRoute.query = { topic: 'today', date: '2026-11-05' };
    api.createCoachConversation.mockResolvedValue({ ...conversation, id: 'context-conversation' });
    const wrapper = mountPage(); await flushPromises();
    expect(api.createCoachConversation).not.toHaveBeenCalled();
    await wrapper.findAll('button').find(b => b.text() === '放入新对话')!.trigger('click');
    await flushPromises();
    expect(api.createCoachConversation).toHaveBeenCalledTimes(1);
    expect(wrapper.find('textarea').element.value).toContain('2026-11-05');
    expect(api.sendCoachConversationMessage).not.toHaveBeenCalled();
    expect(wrapper.find('.context-entry').exists()).toBe(false);
    expect(entryRouter.replace).toHaveBeenCalledWith({path:'/coach',query:{},hash:''});
    wrapper.unmount();
  });

  it('keeps entry after a failed create, and consumes only entry query parameters after success',async()=>{
    entryRoute.query={topic:'today',date:'2026-11-06',from:'/my'};
    const wrapper=mountPage();await flushPromises();
    api.createCoachConversation.mockRejectedValueOnce(new Error('synthetic unavailable'));
    await wrapper.findAll('button').find(b=>b.text()==='放入新对话')!.trigger('click');await flushPromises();
    expect(wrapper.find('.context-entry').exists()).toBe(true);expect(entryRouter.replace).not.toHaveBeenCalled();
    api.createCoachConversation.mockResolvedValueOnce({...conversation,id:'prepared-conversation'});
    await wrapper.findAll('button').find(b=>b.text()==='放入新对话')!.trigger('click');await flushPromises();
    expect(wrapper.find('.context-entry').exists()).toBe(false);expect(wrapper.find('textarea').element.value).toContain('2026-11-06');
    expect(entryRouter.replace).toHaveBeenCalledWith({path:'/coach',query:{from:'/my'},hash:''});expect(api.sendCoachConversationMessage).not.toHaveBeenCalled();wrapper.unmount();
  });

  it("scrolls to the latest message when opening and switching conversations", async () => {
    const originalScrollHeight = Object.getOwnPropertyDescriptor(HTMLElement.prototype, "scrollHeight");
    Object.defineProperty(HTMLElement.prototype, "scrollHeight", { configurable: true, get: () => 960 });
    const wrapper = mountPage();
    await flushPromises();

    const messageList = wrapper.find<HTMLElement>(".message-list").element;
    expect(messageList.scrollTop).toBe(960);

    messageList.scrollTop = 0;
    wrapper.findComponent(CoachConversationList).vm.$emit("select", "conversation-2");
    await flushPromises();

    expect(api.getCoachTimeline).toHaveBeenLastCalledWith("conversation-2");
    expect(messageList.scrollTop).toBe(960);

    if (originalScrollHeight) {
      Object.defineProperty(HTMLElement.prototype, "scrollHeight", originalScrollHeight);
    } else {
      Reflect.deleteProperty(HTMLElement.prototype, "scrollHeight");
    }
  });

  it("submits a message through the active persistent conversation", async () => {
    api.sendCoachConversationMessage.mockResolvedValue({
      conversation_id: conversation.id, message_id: "message-2", status: "completed", content: "虚构安全回答。",
    });
    const wrapper = mountPage();
    await flushPromises();
    const input = wrapper.find("textarea");
    await input.setValue("今天怎么练？");
    const form = wrapper.find("form");
    await form.trigger("submit");
    await flushPromises();
    expect(api.sendCoachConversationMessage).toHaveBeenCalledWith(
      conversation.id,
      "今天怎么练？",
      expect.any(String),
      expect.objectContaining({ onStage: expect.any(Function) }),
    );
  });

  it("renames a conversation through the existing protected update API", async () => {
    vi.spyOn(ElMessage, "success").mockImplementation(() => ({ close: vi.fn() }) as never);
    api.updateCoachConversation.mockResolvedValue({ ...conversation, title: "十月赛前训练" });
    const wrapper = mountPage();
    await flushPromises();

    wrapper.findComponent(CoachConversationList).vm.$emit("rename", conversation.id, conversation.title);
    await flushPromises();
    await wrapper.find('[data-testid="coach-rename-input"]').setValue("  十月赛前训练  ");
    await wrapper.find('[data-testid="coach-rename-form"]').trigger("submit");
    await flushPromises();

    expect(api.updateCoachConversation).toHaveBeenCalledWith(conversation.id, { title: "十月赛前训练" });
    expect(api.listCoachConversations).toHaveBeenCalledTimes(2);
    wrapper.unmount();
  });

  it("deletes a conversation via inline non-modal confirmation without ElMessageBox", async () => {
    const confirmSpy = vi.spyOn(ElMessageBox, "confirm");
    api.deleteCoachConversation.mockResolvedValue(undefined);
    const wrapper = mountPage();
    await flushPromises();

    wrapper.findComponent(CoachConversationList).vm.$emit("delete", conversation.id);
    await flushPromises();
    expect(confirmSpy).not.toHaveBeenCalled();
    expect(wrapper.find('[data-testid="coach-delete-confirm"]').exists()).toBe(true);

    await wrapper.find('[data-testid="coach-delete-submit"]').trigger("click");
    await flushPromises();
    expect(api.deleteCoachConversation).toHaveBeenCalledWith(conversation.id);
    wrapper.unmount();
  });
});
