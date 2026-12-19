import axios from "axios";
import request, { authenticatedFetch } from "./request";
import type {
  CoachConversation,
  CoachConversationMessageResult,
  CoachConversationTurnStatus,
  CoachTurnStage,
  CoachProgressItem,
  CoachConversationPage,
  CoachConversationStatus,
  CoachMessagePage,
  CoachTimeline,
  CoachQueryRequest,
  CoachQueryResponse,
} from "@/types/coachAgent";

const ERROR_MESSAGES: Record<number, string> = {
  401: "登录状态已失效，请重新登录",
  403: "该教练能力暂未开放",
  400: "请求内容不符合要求，请检查后重试",
  422: "请求内容不符合要求，请检查后重试",
  429: "请求过于频繁，请稍后再试",
  409: "当前对话正在生成回复，请等待完成后再发送",
  503: "AI 教练暂不可用",
};

interface CoachErrorDetail {
  loc?: Array<string | number>;
  type?: string;
}

interface CoachErrorBody {
  code?: string | number;
  message?: string;
  detail?: CoachErrorDetail[];
}

function validationErrorMessage(body: CoachErrorBody | undefined): string | null {
  if (body?.code !== "VALIDATION_ERROR" || !Array.isArray(body.detail)) return null;

  for (const issue of body.detail) {
    const field = issue.loc?.length ? issue.loc[issue.loc.length - 1] : undefined;
    if (field === "message") {
      if (issue.type === "string_too_long") return "消息不能超过 4000 个字符";
      return "消息内容不能为空";
    }
    if (field === "client_turn_id") return "本次请求标识无效，请刷新页面后重试";
    if (field === "conversation_id") return "会话标识无效，请重新打开该对话";
  }
  return null;
}

export class CoachAgentRequestError extends Error {
  constructor(
    message: string,
    public readonly status: number | null,
  ) {
    super(message);
    this.name = "CoachAgentRequestError";
  }
}

export function getCoachAgentErrorMessage(error: unknown): string {
  if (error instanceof CoachAgentRequestError) return error.message;
  if (!axios.isAxiosError(error)) return "暂时无法连接服务，请稍后重试";
  const status = error.response?.status;
  const body = error.response?.data as CoachErrorBody | undefined;
  const validationMessage = validationErrorMessage(body);
  if (validationMessage) return validationMessage;
  // Application errors are already sanitized by the API exception layer. Keep
  // their actionable message instead of hiding every 400 behind one generic text.
  if (typeof body?.message === "string" && body.message.trim()) return body.message.trim();
  if (status !== undefined && ERROR_MESSAGES[status]) return ERROR_MESSAGES[status];
  return "暂时无法连接服务，请稍后重试";
}

export async function queryCoach(
  payload: CoachQueryRequest,
  signal?: AbortSignal,
): Promise<CoachQueryResponse> {
  try {
    return await request.post<CoachQueryResponse>("/coach/query", payload, {
      signal,
      skipErrorMessage: true,
    });
  } catch (error) {
    const status = axios.isAxiosError(error) ? error.response?.status ?? null : null;
    throw new CoachAgentRequestError(getCoachAgentErrorMessage(error), status);
  }
}

export async function createCoachConversation(title?: string): Promise<CoachConversation> {
  return request.post<CoachConversation>("/coach/conversations", title ? { title } : {});
}

export function getDefaultCoachConversation(): Promise<CoachConversation> {
  return request.post("/coach/conversations/default");
}

export function getCoachTimeline(id: string, before?: number): Promise<CoachTimeline> {
  return request.get(`/coach/conversations/${id}/timeline`, { params: before ? { before } : {} });
}

export function searchCoachHistory(id: string, keyword: string): Promise<CoachTimeline> {
  return request.post(`/coach/conversations/${id}/history-search`, { keyword });
}

export function getCoachMessageAround(id: string, messageId: string): Promise<CoachTimeline> {
  return request.get(`/coach/conversations/${id}/messages/${messageId}/around`);
}

export function cancelCoachTurn(id: string, turnId: string): Promise<CoachConversationTurnStatus> {
  return request.post(`/coach/conversations/${id}/turns/${turnId}/cancel`, undefined, { skipErrorMessage: true });
}

export async function eraseCoachMessage(id: string, messageId: string): Promise<void> {
  await request.delete(`/coach/conversations/${id}/messages/${messageId}`);
}

export async function listCoachConversations(
  page = 1,
  pageSize = 20,
  status?: CoachConversationStatus,
): Promise<CoachConversationPage> {
  return request.get<CoachConversationPage>("/coach/conversations", {
    params: { page, page_size: pageSize, status },
  });
}

export async function getCoachConversationMessages(
  conversationId: string,
  page = 1,
  pageSize = 50,
): Promise<CoachMessagePage> {
  return request.get<CoachMessagePage>(`/coach/conversations/${conversationId}/messages`, {
    params: { page, page_size: pageSize },
  });
}

export async function sendCoachConversationMessage(
  conversationId: string,
  message: string,
  clientTurnId: string,
  options?: { signal: AbortSignal; onStage: (stage: CoachTurnStage, summary: CoachProgressItem[]) => void; onAnswer?: (content: string) => void; followUp?: {message_id:string; question_id:string}; proposalRef?: string },
): Promise<CoachConversationMessageResult> {
  const path = `/coach/conversations/${encodeURIComponent(conversationId)}`;
  const payload = { client_turn_id: clientTurnId, message, ...(options?.followUp ? {follow_up:options.followUp}: {}), ...(options?.proposalRef ? {context_ref:{kind:"adaptive_proposal",id:options.proposalRef}} : {}) };
  if (options && typeof fetch === "function" && typeof ReadableStream !== "undefined") {
    const response = await authenticatedFetch(path + "/stream", {
      method: "POST", headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
      body: JSON.stringify(payload), signal: options.signal,
    });
    if (response.ok && response.body && response.headers.get("content-type")?.includes("text/event-stream")) {
      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let pending = "";
      try {
        while (true) {
          const chunk = await reader.read();
          pending += decoder.decode(chunk.value, { stream: !chunk.done });
          pending = pending.replace(/\r\n/g, "\n");
          if (pending.length > 1_048_576) throw new Error("教练响应超出本地缓冲限制。");
          let newline: number;
          while ((newline = pending.indexOf("\n\n")) >= 0) {
            const block = pending.slice(0, newline);
            pending = pending.slice(newline + 2);
            const kind = block.split("\n").find(line => line.startsWith("event: "))?.slice(7);
            const body = block.split("\n").find(line => line.startsWith("data: "))?.slice(6);
            if (!kind || !body) continue;
            if (kind === "stage") {
              const phase = JSON.parse(body) as { stage: CoachTurnStage; summary?: CoachProgressItem[] };
              options.onStage(phase.stage, phase.summary || []);
            }
            if (kind === "answer") {
              const preview=JSON.parse(body) as {conversation_id:string; content:unknown};
              if (preview.conversation_id === conversationId && typeof preview.content === "string") options.onAnswer?.(preview.content);
            }
            if (kind === "final" || kind === "cancelled") {
              const result = JSON.parse(body) as CoachConversationMessageResult;
              if (result.conversation_id !== conversationId) throw new Error("教练响应与当前会话不符。");
              return result;
            }
            if (kind === "error") {
              const { code } = JSON.parse(body) as { code: string };
              throw new Error(code === "COACH_TURN_CONFLICT" ? "另一个设备正在处理本会话的回复。" : "本轮连接未能完成，可从历史查看结果。");
            }
          }
          if (chunk.done) throw new Error("教练连接中断，可用原问题重试。");
        }
      } finally {
        void reader.cancel().catch(() => undefined);
        reader.releaseLock();
      }
    }
    // Fall back only if the endpoint isn't implemented or isn't admitted.
    // A stream that may have started is never silently submitted again.
    if (![401, 404, 405].includes(response.status)) {
      throw new Error(ERROR_MESSAGES[response.status] ?? "教练连接未能建立，请稍后重试。");
    }
  }
  return request.post<CoachConversationMessageResult>(
    path + "/messages", payload,
    { skipErrorMessage: true },
  );
}

export async function getCoachConversationTurnStatus(
  conversationId: string,
  clientTurnId: string,
): Promise<CoachConversationTurnStatus> {
  return request.get<CoachConversationTurnStatus>(
    `/coach/conversations/${conversationId}/turns/${clientTurnId}/status`,
    // A status read may arrive before the POST has durably reserved the turn.
    // The caller retries that expected short race; it must not show a global toast.
    { skipErrorMessage: true },
  );
}

export async function updateCoachConversation(
  conversationId: string,
  payload: { title?: string; status?: CoachConversationStatus },
): Promise<CoachConversation> {
  return request.patch<CoachConversation>(`/coach/conversations/${conversationId}`, payload);
}

export async function deleteCoachConversation(conversationId: string): Promise<void> {
  await request.delete(`/coach/conversations/${conversationId}`);
}
