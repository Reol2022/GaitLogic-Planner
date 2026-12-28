/** Shared runner lifecycle & Today Hero state resolution. */
export type OnboardingLifecycleStage =
  | 'not_initialized'
  | 'no_records_no_plan'
  | 'has_records_no_plan'
  | 'pending_draft'
  | 'active_cycle'
  | 'completed_cycle'
  | 'skipped'

export interface OnboardingStatusDto {
  should_show_welcome: boolean
  has_training_cycle: boolean
  has_accepted_ai_plan: boolean
  has_excel_import: boolean
  lifecycle_stage?: OnboardingLifecycleStage
  has_training_records?: boolean
  recent_record_count_28d?: number
  recent_distance_km_28d?: number | null
  has_pending_draft?: boolean
  pending_draft_id?: number | null
  pending_draft_title?: string | null
  has_active_cycle?: boolean
  active_cycle_id?: number | null
  active_cycle_name?: string | null
  has_completed_cycle?: boolean
  latest_completed_cycle_id?: number | null
  latest_completed_cycle_name?: string | null
  has_connected_device?: boolean
  onboarding_skipped?: boolean
  has_active_plan_job?: boolean
  active_plan_job_id?: number | null
  recommended_next_action?: string
}

export type TodayHeroMode =
  | 'welcome'
  | 'pending_draft'
  | 'has_records_no_plan'
  | 'completed_cycle'
  | 'active_cycle'
  | 'default'

export function resolveTodayHeroMode(
  onboarding: OnboardingStatusDto | null,
  hasTodayPlans: boolean,
  hasActualItems: boolean,
): TodayHeroMode {
  if (!onboarding) return 'default'
  const stage = onboarding.lifecycle_stage
  if (stage === 'active_cycle') return 'active_cycle'
  if (stage === 'pending_draft') return 'pending_draft'
  if (stage === 'completed_cycle') return 'completed_cycle'
  if (stage === 'has_records_no_plan') return 'has_records_no_plan'
  if (stage === 'not_initialized' || stage === 'no_records_no_plan') {
    if (!hasTodayPlans && !hasActualItems) return 'welcome'
    return onboarding.has_training_records ? 'has_records_no_plan' : 'default'
  }
  if (stage === 'skipped') {
    if (!hasTodayPlans && !hasActualItems && !onboarding.has_training_records) return 'welcome'
    if (!hasTodayPlans && onboarding.has_training_records) return 'has_records_no_plan'
    return 'default'
  }
  return 'default'
}

export function planEmptyLabel(
  mode: TodayHeroMode,
  isSyncError: boolean,
  deviceConnected: boolean,
): string {
  if (mode === 'welcome') return '尚未制定训练计划，可从上方选择开始方式。'
  if (mode === 'completed_cycle') return '上一周期已完成，制定或启用下一周期后课表将显示在这里。'
  if (mode === 'has_records_no_plan') return '暂无进行中的课表，可基于已有训练记录制定计划。'
  if (mode === 'active_cycle') return '今天没有安排课表（这不代表休息日，也不代表没有实际训练）。'
  if (isSyncError) return '今日暂无课表，且设备状态读取异常，请稍后重试。'
  if (!deviceConnected) return '今天没有安排课表；如需同步跑步记录，可按需连接设备。'
  return '今天没有安排课表。'
}
