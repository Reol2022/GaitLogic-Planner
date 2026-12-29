import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import CoachMessageBody from "./CoachMessageBody.vue";
import type { TermAnnotation } from "@gaitlogic/shared";

const term: TermAnnotation = {
  term_id: "lt",
  name_zh: "乳酸阈值",
  name_en: "Lactate Threshold",
  aliases: ["乳酸阈值"],
  category: "physiology",
  definition: "乳酸生成与清除平衡的临界强度",
  applicability: "耐力跑巡航训练",
  common_misconceptions: "不等同于全力冲刺",
  source_ids: ["Daniels"],
  version: "1.0",
  status: "active",
};

describe("CoachMessageBody", () => {
  it("renders a bounded Markdown table without interpreting HTML", () => {
    const item = mount(CoachMessageBody, {
      props: { content: "## 训练数据\n| 距离 | 用时 |\n| --- | --- |\n| 6 km | <img src=x> |" },
    });
    expect(item.find(".body-heading").text()).toBe("训练数据");
    expect(item.find("table").text()).toContain("6 km");
    expect(item.find("img").exists()).toBe(false);
    expect(item.text()).toContain("<img src=x>");
  });

  it("renders bold, lists, quotes, inline code, and interactive term annotations safely", async () => {
    const md = [
      "### 执行要点",
      "- **控制强度**：核心段保持在乳酸阈值区间，参考 `4:22/km`。",
      "1. 热身 2 km",
      "> 若体感偏沉，请主动降速，勿硬顶。",
    ].join("\n");
    const wrapper = mount(CoachMessageBody, {
      props: { content: md, annotations: [term] },
      global: { stubs: { teleport: true } },
    });
    expect(wrapper.find(".heading-l3").text()).toBe("执行要点");
    expect(wrapper.find("ul.body-list strong").text()).toBe("控制强度");
    expect(wrapper.find("code.inline-code").text()).toBe("4:22/km");
    expect(wrapper.find("ol.body-olist li").text()).toBe("热身 2 km");
    expect(wrapper.find("blockquote.body-quote").text()).toContain("勿硬顶");
    const termBtn = wrapper.find("button.term");
    expect(termBtn.exists()).toBe(true);
    await termBtn.trigger("click");
    expect(wrapper.text()).toContain("乳酸生成与清除平衡的临界强度");
    expect(wrapper.text()).toContain("适用条件");
    expect(wrapper.text()).toContain("常见误解");
  });
});
