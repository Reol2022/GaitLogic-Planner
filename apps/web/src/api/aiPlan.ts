import request from "./request";
import type {PlanContext} from '@/types/planContext';

export function getAIPlanContext(){return request.get<PlanContext>('/ai-plan/context');}
export function assessAIPlanContext(payload:AIPlanGeneratePayload){return request.post<PlanContext>('/ai-plan/context/assess',payload);}
import type {
  AIPlanDraft,
  AIPlanExportFormat,
  AIPlanGeneratePayload,
  AIPlanGenerateResult,
  AIPlanJobRead,
  AIPlanQuota,
} from "@/types/models";

export function generateAIPlan(payload: AIPlanGeneratePayload) {
  return request.post<AIPlanGenerateResult>("/ai-plan/generate", payload, {
    timeout: 600000,
    skipErrorMessage: true,
  });
}

export function submitAIPlanJob(payload: AIPlanGeneratePayload) {
  return request.post<AIPlanJobRead>("/ai-plan/jobs", payload, {
    timeout: 30000,
    skipErrorMessage: true,
  });
}

export function getAIPlanJob(jobId: number) {
  return request.get<AIPlanJobRead>(`/ai-plan/jobs/${jobId}`, {
    timeout: 15000,
    skipErrorMessage: true,
  });
}

export function getLatestAIPlanJob() {
  return request.get<AIPlanJobRead | null>("/ai-plan/jobs/latest", {
    timeout: 15000,
    skipErrorMessage: true,
  });
}

export function getAIPlanDrafts() {
  return request.get<AIPlanDraft[]>("/ai-plan/drafts");
}

export function getAIPlanDraftDetail(id: number) {
  return request.get<AIPlanDraft>(`/ai-plan/drafts/${id}`);
}

export function applyAIPlanDraft(id: number, confirmHigh = false, activate = false) {
  return request.post<{ message: string; cycle_id: number; cycle_status:string; activated:boolean }>(`/ai-plan/drafts/${id}/apply`, {activate}, {
    params: { confirm_high: confirmHigh },
  });
}

export function rejectAIPlanDraft(id: number) {
  return request.post<{ message: string }>(`/ai-plan/drafts/${id}/reject`);
}

export function exportAIPlanDraft(id: number, format: AIPlanExportFormat) {
  return request.get<Blob>(`/ai-plan/drafts/${id}/export`, {
    params: { format },
    responseType: "blob",
  });
}

export function getAIPlanQuota() {
  return request.get<AIPlanQuota>("/ai-plan/quota");
}
