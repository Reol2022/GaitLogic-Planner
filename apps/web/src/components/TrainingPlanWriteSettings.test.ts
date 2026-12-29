import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ElMessageBox } from "element-plus";
import TrainingPlanWriteSettings from "./TrainingPlanWriteSettings.vue";

const mockGet = vi.hoisted(() => vi.fn());
const mockPut = vi.hoisted(() => vi.fn());

vi.mock("@/api/request", () => ({
  default: { get: mockGet, put: mockPut },
}));

describe("TrainingPlanWriteSettings", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("renders inside standard SettingRow with aligned title, description, and select", async () => {
    mockGet.mockResolvedValue({ mode: "REQUIRE_APPROVAL", direct_write_enabled: true });
    const wrapper = mount(TrainingPlanWriteSettings, {
      global: {
        stubs: {
          ElSelect: {
            props: ["modelValue", "disabled", "loading"],
            emits: ["change"],
            template: "<select :value='modelValue' :disabled='disabled' @change='$emit(\"change\", $event.target.value)'><slot /></select>",
          },
          ElOption: { props: ["label", "value"], template: "<option :value='value'>{{ label }}</option>" },
        },
      },
    });
    await flushPromises();

    expect(wrapper.find(".gl-setting-row").exists()).toBe(true);
    expect(wrapper.text()).toContain("AI 训练计划写入权限");
    expect(wrapper.text()).toContain("只适用于你的本地未开始课表，不会修改训练日志或下发手表。");
    expect(wrapper.find("select").element.value).toBe("REQUIRE_APPROVAL");
  });

  it("requires confirmation for DIRECT_WRITE and shows inline error on failed save", async () => {
    mockGet.mockResolvedValue({ mode: "REQUIRE_APPROVAL", direct_write_enabled: true });
    const confirmSpy = vi.spyOn(ElMessageBox, "confirm").mockResolvedValue("confirm" as never);
    mockPut.mockRejectedValueOnce(new Error("timeout"));
    const wrapper = mount(TrainingPlanWriteSettings, {
      global: {
        stubs: {
          ElSelect: {
            props: ["modelValue", "disabled", "loading"],
            emits: ["change"],
            template: "<select :value='modelValue' :disabled='disabled' @change='$emit(\"change\", $event.target.value)'><slot /></select>",
          },
          ElOption: { props: ["label", "value"], template: "<option :value='value'>{{ label }}</option>" },
        },
      },
    });
    await flushPromises();

    await wrapper.find("select").setValue("DIRECT_WRITE");
    await flushPromises();
    expect(confirmSpy).toHaveBeenCalledTimes(1);
    expect(mockPut).toHaveBeenCalledWith(
      "/training-plan-write/policy",
      { mode: "DIRECT_WRITE", confirm_direct_write: true },
      { skipErrorMessage: true },
    );
    expect(wrapper.find('[role="alert"]').text()).toContain("未收到更新结果");
    confirmSpy.mockRestore();
  });
});
