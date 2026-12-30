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

export function cancelAIPlanJob(jobId: number) {
  return request.post<AIPlanJobRead>(`/ai-plan/jobs/${jobId}/cancel`, {}, { skipErrorMessage: true });
}

export function getAIPlanDrafts() {
  return request.get<AIPlanDraft[]>("/ai-plan/drafts");
}

export function getAIPlanDraftDetail(id: number) {
  return request.get<AIPlanDraft>(`/ai-plan/drafts/${id}`);
}

export interface AIPlanApplication {
  message: string;
  cycle_id: number;
  cycle_status: string;
  activated: boolean;
  calendar_month?: string | null;
  workout_count?: number | null;
}

export function previewAIPlanApplication(id: number, activate: boolean) {
  return request.post<{
    approval_token: string; version: number; start_date: string; end_date: string;
    workout_count: number; requires_risk_confirmation: boolean; risk_message: string;
  }>(`/ai-plan/drafts/${id}/apply-preview`, { activate });
}

export function getAIPlanApplicationReceipt(id: number) {
  return request.get<AIPlanApplication | null>(`/ai-plan/drafts/${id}/apply-receipt`);
}

export function applyAIPlanDraft(id: number, confirmHigh = false, activate = false, approvalToken?: string) {
  return request.post<AIPlanApplication>(`/ai-plan/drafts/${id}/apply`, { activate, approval_token: approvalToken }, {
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
