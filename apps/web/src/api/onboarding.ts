import request from "./request";

export type OnboardingLifecycleStage =
  | "not_initialized"
  | "no_records_no_plan"
  | "has_records_no_plan"
  | "pending_draft"
  | "active_cycle"
  | "completed_cycle"
  | "skipped";

export type RecommendedNextAction =
  | "start_onboarding"
  | "review_draft"
  | "create_plan_from_records"
  | "view_today_plan"
  | "start_next_cycle"
  | "explore_today";

export interface OnboardingStatus {
  should_show_welcome: boolean;
  has_training_cycle: boolean;
  has_accepted_ai_plan: boolean;
  has_excel_import: boolean;
  lifecycle_stage?: OnboardingLifecycleStage;
  has_training_records?: boolean;
  recent_record_count_28d?: number;
  recent_distance_km_28d?: number | null;
  has_pending_draft?: boolean;
  pending_draft_id?: number | null;
  pending_draft_title?: string | null;
  has_active_cycle?: boolean;
  active_cycle_id?: number | null;
  active_cycle_name?: string | null;
  has_completed_cycle?: boolean;
  latest_completed_cycle_id?: number | null;
  latest_completed_cycle_name?: string | null;
  has_connected_device?: boolean;
  onboarding_skipped?: boolean;
  has_active_plan_job?: boolean;
  active_plan_job_id?: number | null;
  recommended_next_action?: RecommendedNextAction;
}

export function getOnboardingStatus() {
  return request.get<OnboardingStatus>("/onboarding/status", { skipErrorMessage: true });
}

export function skipOnboarding() {
  return request.post<OnboardingStatus>("/onboarding/skip", {}, { skipErrorMessage: true });
}

export function reopenOnboarding() {
  return request.post<OnboardingStatus>("/onboarding/reopen", {}, { skipErrorMessage: true });
}
