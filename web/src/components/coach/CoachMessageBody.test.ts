import { mount } from "@vue/test-utils";
import { expect, it } from "vitest";
import CoachMessageBody from "./CoachMessageBody.vue";

it("renders a bounded Markdown table without interpreting HTML", () => {
  const item = mount(CoachMessageBody, {
    props: { content: "## 训练数据\n| 距离 | 用时 |\n| --- | --- |\n| 6 km | <img src=x> |" },
  });
  expect(item.find(".body-heading").text()).toBe("训练数据");
  expect(item.find("table").text()).toContain("6 km");
  expect(item.find("img").exists()).toBe(false);
  expect(item.text()).toContain("<img src=x>");
});
