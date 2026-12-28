import { beforeEach, describe, expect, it, vi } from "vitest";

const { get, post, isAxiosError, authenticatedFetch } = vi.hoisted(() => ({
  get: vi.fn(),
  post: vi.fn(),
  authenticatedFetch: vi.fn(),
  isAxiosError: vi.fn((error: { isAxiosError?: boolean }) => error?.isAxiosError === true),
}));

vi.mock("./request", () => ({ default: { get, post }, authenticatedFetch }));
vi.mock("axios", () => ({ default: { isAxiosError }, isAxiosError }));

import {
  CoachAgentRequestError,
  getCoachConversationTurnStatus,
  getCoachAgentErrorMessage,
  queryCoach,
  sendCoachConversationMessage,
} from "./coachAgent";
import { createCoachResponse } from "@/test/coachAgentFixture";

describe("coach agent api", () => {
  beforeEach(() => {
    get.mockReset();
    post.mockReset();
    authenticatedFetch.mockReset();
    isAxiosError.mockClear();
  });

  it("parses a split UTF-8 stream and publishes only the validated final frame", async () => {
    const encoder = new TextEncoder();
    const wire = encoder.encode(
      'event: stage\ndata: {"stage":"FACTS_READY","summary":[]}\n\n' +
      'event: provider_first_delta\ndata: {"ms":10}\n\n' +
      'event: final\ndata: {"conversation_id":"c1","content":"验证后","status":"completed"}\n\n',
    );
    const body = new ReadableStream({
      start(controller) {
        for (const byte of wire) controller.enqueue(Uint8Array.of(byte));
        controller.close();
      },
    });
    authenticatedFetch.mockResolvedValue(new Response(body, { headers: { "Content-Type": "text/event-stream" } }));
    const onStage = vi.fn();
    const result = await sendCoachConversationMessage("c1", "test", "turn", { signal: new AbortController().signal, onStage });
    expect(onStage).toHaveBeenCalledTimes(1);
    expect(onStage).toHaveBeenCalledWith("FACTS_READY", []);
    expect(result.content).toBe("验证后");
    expect(post).not.toHaveBeenCalled();
  });

  it("never silently resubmits an admitted stream that closes before final", async () => {
    authenticatedFetch.mockResolvedValue(new Response("event: stage\ndata: {\"stage\":\"QUEUED\"}\n\n", {
      headers: { "Content-Type": "text/event-stream" },
    }));
    await expect(sendCoachConversationMessage("c1", "test", "turn", {
      signal: new AbortController().signal, onStage: vi.fn(),
    })).rejects.toThrow("教练连接中断");
    expect(post).not.toHaveBeenCalled();
  });

  it("suppresses the expected initial progress-read race from global error toasts", async () => {
    get.mockResolvedValue({});
    await getCoachConversationTurnStatus("conversation-1", "turn-1");
    expect(get).toHaveBeenCalledWith(
      "/coach/conversations/conversation-1/turns/turn-1/status",
      { skipErrorMessage: true },
    );
  });

  it("sends one authenticated-client POST with only the public request", async () => {
    post.mockResolvedValue(createCoachResponse());
    const payload = {
      message: "虚构问题",
      intent: "TODAY_RECOMMENDATION" as const,
      conversation_context: [{ role: "user" as const, content: "公开摘要" }],
    };
    await queryCoach(payload);
    expect(post).toHaveBeenCalledTimes(1);
    expect(post).toHaveBeenCalledWith("/coach/query", payload, {
      signal: undefined,
      skipErrorMessage: true,
    });
    const sent = JSON.stringify(post.mock.calls[0][1]);
    for (const key of ["user_id", "provider", "model", "base_url", "api_key", "system_prompt", "tools"]) {
      expect(sent).not.toContain(key);
    }
  });

  it.each([
    [401, "登录状态已失效，请重新登录"],
    [403, "该教练能力暂未开放"],
    [400, "请求内容不符合要求，请检查后重试"],
    [422, "请求内容不符合要求，请检查后重试"],
    [429, "请求过于频繁，请稍后再试"],
    [503, "AI 教练暂不可用"],
  ])("maps HTTP %s to a safe message", async (status, message) => {
    post.mockRejectedValue({ isAxiosError: true, response: { status } });
    await expect(queryCoach({ message: "虚构问题" })).rejects.toMatchObject({
      name: "CoachAgentRequestError",
      status,
      message,
    });
    expect(post).toHaveBeenCalledTimes(1);
  });

  it("maps network failures without exposing raw details", async () => {
    post.mockRejectedValue({ isAxiosError: true, code: "ERR_NETWORK" });
    await expect(queryCoach({ message: "虚构问题" })).rejects.toThrow("暂时无法连接服务，请稍后重试");
    expect(post).toHaveBeenCalledTimes(1);
  });

  it("preserves a sanitized application error instead of masking every HTTP 400", () => {
    expect(getCoachAgentErrorMessage({
      isAxiosError: true,
      response: {
        status: 400,
        data: { code: "TURN_ID_REUSED", message: "该消息已被其他内容占用，请重新发送。" },
      },
    })).toBe("该消息已被其他内容占用，请重新发送。");
  });

  it.each([
    ["string_too_long", "message", "消息不能超过 4000 个字符"],
    ["missing", "message", "消息内容不能为空"],
    ["string_pattern_mismatch", "client_turn_id", "本次请求标识无效，请刷新页面后重试"],
  ])("maps validation detail %s for %s without exposing raw input", (type, field, expected) => {
    expect(getCoachAgentErrorMessage({
      isAxiosError: true,
      response: {
        status: 400,
        data: {
          code: "VALIDATION_ERROR",
          message: "请求参数不正确，请检查填写内容。",
          detail: [{ type, loc: ["body", field], input: "sensitive raw input" }],
        },
      },
    })).toBe(expected);
  });

  it("exposes the same safe message for wrapped request errors", () => {
    expect(getCoachAgentErrorMessage(new CoachAgentRequestError("安全错误", 429))).toBe("安全错误");
  });
});
