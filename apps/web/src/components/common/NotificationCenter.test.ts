import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";
import NotificationCenter from "./NotificationCenter.vue";
import { useNotifications } from "@/composables/useNotifications";

const mockGetTodos = vi.hoisted(() => vi.fn());
const mockCompleteTodo = vi.hoisted(() => vi.fn());
const mockRequestGet = vi.hoisted(() => vi.fn());
const mockPush = vi.hoisted(() => vi.fn());

vi.mock("@/api/auth", () => ({ getStoredToken: () => "token-user-a" }));
vi.mock("@/api/simplifiedWorkflow", () => ({
  getTodos: mockGetTodos,
  completeTodo: mockCompleteTodo,
}));
vi.mock("@/api/request", () => ({
  default: { get: mockRequestGet },
}));
vi.mock("vue-router", () => ({
  useRouter: () => ({ push: mockPush }),
}));
vi.mock("@/design-system", async () => {
  const { defineComponent, h } = await import("vue");
  const { ref } = await import("vue");
  return {
    AppIcon: defineComponent({ props: ["name"], render: () => h("i") }),
    BottomSheet: defineComponent({
      props: ["modelValue", "title"],
      emits: ["update:modelValue"],
      setup(props, { slots }) {
        return () => (props.modelValue ? h("div", { class: "mock-sheet" }, [slots.default?.(), slots.footer?.()]) : null);
      },
    }),
    SegmentedControl: defineComponent({
      props: ["modelValue", "options"],
      emits: ["update:modelValue"],
      render() {
        return h("div", { class: "mock-seg" });
      },
    }),
    useBreakpoints: () => ({ isDesktop: ref(true) }),
    useTheme: () => ({ preference: ref({ glassTier: "liquid" }) }),
  };
});

describe("NotificationCenter", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
    useNotifications().clearLocalState();
    mockRequestGet.mockResolvedValue([]);
  });

  it("hides red dot when there are no pending todos or proposals", async () => {
    mockGetTodos.mockResolvedValue({ items: [], total: 0 });
    await useNotifications().refresh(true);
    const wrapper = mount(NotificationCenter, { global: { stubs: { teleport: true } } });
    expect(wrapper.find(".gl-bell-dot").exists()).toBe(false);
    await wrapper.find(".gl-bell-btn").trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain("当前没有未读通知或待处理事项");
    wrapper.unmount();
  });

  it("shows red dot from real todos and separates read state from completion state", async () => {
    mockGetTodos.mockResolvedValue({
      items: [
        {
          task_key: "activity_needs_review",
          task_type: "activity_needs_review",
          title: "确认同步活动",
          description: "有 3 条设备活动需要你确认归属。",
          priority: 30,
          count: 3,
          action_path: "/data-sync/garmin",
        },
      ],
      total: 1,
    });
    mockRequestGet.mockResolvedValue([
      { proposal_ref: "prop-1", state: "PENDING", preview: { after: { planned_content: "轻松跑 6 km" } } },
    ]);

    const store = useNotifications();
    await store.refresh(true);
    expect(store.pendingCount.value).toBe(2);
    expect(store.unreadCount.value).toBe(2);
    expect(store.hasIndicator.value).toBe(true);

    const wrapper = mount(NotificationCenter, { global: { stubs: { teleport: true } } });
    expect(wrapper.find(".gl-bell-dot").exists()).toBe(true);

    // Opening panel does NOT clear unread or pending todos
    await wrapper.find(".gl-bell-btn").trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain("确认同步活动");
    expect(wrapper.text()).toContain("待确认课表提案");
    expect(store.pendingCount.value).toBe(2);
    expect(store.unreadCount.value).toBe(2);

    // Mark all read clears unread count, keeps pending todos & indicator active
    await wrapper.find(".gl-notif-mark-all").trigger("click");
    expect(store.unreadCount.value).toBe(0);
    expect(store.pendingCount.value).toBe(2);
    expect(store.hasIndicator.value).toBe(true);
    wrapper.unmount();
  });

  it("dismisses a todo via API and updates indicator when empty", async () => {
    mockGetTodos.mockResolvedValue({
      items: [
        {
          task_key: "subjective_data_missing",
          task_type: "subjective_data_missing",
          title: "补充训练感受",
          description: "有 1 条训练缺少 RPE。",
          priority: 40,
          count: 1,
          action_path: "/workouts/1/log",
        },
      ],
      total: 1,
    });
    mockCompleteTodo.mockResolvedValue({ items: [], total: 0 });
    await useNotifications().refresh(true);

    const wrapper = mount(NotificationCenter, { global: { stubs: { teleport: true } } });
    await wrapper.find(".gl-bell-btn").trigger("click");
    await flushPromises();
    mockGetTodos.mockResolvedValue({ items: [], total: 0 });
    await wrapper.find(".gl-notif-dismiss").trigger("click");
    await flushPromises();
    expect(mockCompleteTodo).toHaveBeenCalledWith("subjective_data_missing");
    expect(wrapper.find(".gl-bell-dot").exists()).toBe(false);
    wrapper.unmount();
  });

  it("shows error state with retry button when request fails", async () => {
    mockGetTodos.mockRejectedValueOnce(new Error("network error"));
    const wrapper = mount(NotificationCenter, { global: { stubs: { teleport: true } } });
    await wrapper.find(".gl-bell-btn").trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain("通知与待办加载失败");
    mockGetTodos.mockResolvedValueOnce({ items: [], total: 0 });
    await wrapper.find(".gl-notif-state button").trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain("当前没有未读通知或待处理事项");
    wrapper.unmount();
  });
});
