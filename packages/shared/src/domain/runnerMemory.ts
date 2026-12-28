export interface MemoryCandidate {
  kind: string
  value: string
  valid_until: string | null
}

export interface MemoryRow extends MemoryCandidate {
  id: number
  status: string
  version: number
  source_type?: string
  source_ref?: string | null
}

const labels: Record<string, string> = {
  MON: '周一',
  TUE: '周二',
  WED: '周三',
  THU: '周四',
  FRI: '周五',
  SAT: '周六',
  SUN: '周日',
  INTERVAL: '间歇跑',
  TEMPO: '节奏跑',
  HILLS: '坡跑',
  EASY: '轻松跑',
  BRIEF: '简短',
  DETAILED: '详细',
}

export function describeMemory(item: MemoryCandidate): string {
  if (item.kind === 'RESPONSE_SUPPRESSION') return '已停止使用：' + (responseLabels[item.value] || item.value)
  if (item.kind === 'GOAL_DISCUSSION') return `讨论目标：${item.value}`
  if (item.kind === 'GOAL_RESULT') return `目标调整候选：半马 ${item.value.slice(3)} 分钟`
  if (item.kind === 'GOAL_CANCEL') return '拟取消原目标，正式周期保持不变'
  if (item.kind === 'TEMP_QUALITY_DAY') return (item.valid_until || '') + ' 质量课（临时）'
  if (item.kind === 'QUALITY_DAY') return '通常' + (labels[item.value] || '未知') + '安排质量课'
  if (item.kind === 'RUN_TIME') return item.value === 'MORNING' ? '偏好早晨跑步' : '偏好晚上跑步'
  if (item.kind === 'HOT_DAY_FORMAT') return item.value === 'REST' ? '天热时偏好休息' : '天热时偏好轻松跑'
  if (item.kind === 'TEMP_REST_DAY') return `${item.valid_until} 休息（临时）`
  const value = labels[item.value] || '未知'
  if (item.kind === 'REST_DAY') return `通常${value}休息`
  if (item.kind === 'SESSION_FORMAT') return `偏好${value}`
  return `偏好${value}的回答`
}

export interface ResponseObservation {
  date: string
  direction: 'SUPPORT' | 'CONTRADICT' | 'NEUTRAL'
  evidence_refs: string[]
  values: Record<string, number | string | null>
  conditions: Record<string, number | string | null>
}

export interface ResponseHypothesis {
  hypothesis_type: string
  statement: string
  status: string
  sample_count: number
  observation_window: { start: string; end: string }
  limitations: string[]
  observations: ResponseObservation[]
  previous_status?: string | null
  summary_metrics?: Record<string, unknown>
}

export interface PersonalResponseReport {
  mode: 'SHADOW'
  as_of: string
  status: string
  phase_name: string | null
  hypotheses: ResponseHypothesis[]
  suppressed_types: string[]
  limitations: string[]
  feedback_links: {
    proposal_ref: string
    version_ref: string
    planned_workout_ref: string
    plan_version: number
    planned_date: string
    planned_distance_km: number | null
    actual_record_ref: string | null
    actual_distance_km: number | null
    distance_difference_km: number | null
    recovery_ref: string | null
    fatigue_next_day: number | null
    status: string
  }[]
}

export const responseLabels: Record<string, string> = {
  long_run_recovery: '长距离恢复',
  threshold_completion: '阈值课完成',
  consecutive_load_fatigue: '连续负荷与疲劳',
  weekly_volume_completion: '周跑量与完成率',
  race_pacing: '比赛半程配速',
  workout_type_feedback: '课型反馈',
}

export const feedbackStatus: Record<string, string> = {
  OBSERVED: '已关联观察',
  AWAITING_OBSERVATION: '待观察',
  VERSION_CHANGED: '计划版本已变化',
}

export const responseStatus: Record<string, string> = {
  CANDIDATE: '候选观察',
  SUPPORTED: '重复支持',
  UNCERTAIN: '证据不一致',
  INVALIDATED: '后续反例否定',
  STALE: '已过期',
  SUPPORT: '支持',
  CONTRADICT: '反对',
  NEUTRAL: '描述性记录',
}

const metricLabels: Record<string, string> = {
  fatigue_before: '训练前一日疲劳（1–5）',
  fatigue_after: '后续疲劳（1–5）',
  fatigue_change: '疲劳变化',
  actual_distance_km: '实际距离 km',
  planned_threshold_km: '计划阈值距离 km',
  recorded_threshold_km: '记录阈值距离 km',
  first_srpe_au: '第一日 sRPE AU',
  second_srpe_au: '第二日 sRPE AU',
  prior_observed_median_au: '此前 sRPE 中位数 AU',
  prior_week_km: '前周 km',
  current_week_km: '当周 km',
  prior_completion_fraction: '前周完成率（比例）',
  current_completion_fraction: '当周完成率（比例）',
  first_half_timer_pace_s_per_km: '前半程 s/km',
  second_half_timer_pace_s_per_km: '后半程 s/km',
  difference_s_per_km: '配速差 s/km',
  session_rpe: '主观 RPE',
  actual_duration_seconds: '实际时长 s',
  average_heart_rate_bpm: '平均心率 bpm',
  training_type: '已确认课型',
  sleep_before_minutes: '前期睡眠 min',
  sleep_after_minutes: '后续睡眠 min',
  hrv_before: '前期 HRV（原口径）',
  hrv_after: '后续 HRV（原口径）',
  stress_before: '前期主观压力',
  stress_after: '后续主观压力',
}

export function describeResponseObservation(item: ResponseObservation): string {
  const metrics = { ...item.values, ...item.conditions }
  return Object.entries(metrics)
    .filter(([key]) => Boolean(metricLabels[key]))
    .map(([key, value]) => metricLabels[key] + ' ' + (value == null ? '未记录' : String(value)))
    .join(' · ')
}

export function describeResponseSummary(item: ResponseHypothesis): string {
  const data = item.summary_metrics || {}
  if (typeof data.median_fatigue_change === 'number')
    return '主观疲劳变化中位数 ' + data.median_fatigue_change + '（1–5 量表）'
  if (typeof data.median_completion_ratio === 'number')
    return '阈值距离完成比中位数 ' + Math.round(data.median_completion_ratio * 100) + '%'
  if (typeof data.median_completion_change === 'number')
    return '完成率变化中位数 ' + Math.round(data.median_completion_change * 100) + ' 个百分点'
  if (typeof data.median_difference_s_per_km === 'number')
    return '后半程配速差中位数 ' + data.median_difference_s_per_km + ' s/km'
  const groups = data.by_training_type
  if (groups && typeof groups === 'object')
    return Object.entries(groups)
      .map(([key, value]) => {
        const row = value as { sessions: number; median_rpe: number }
        return key + ' ' + row.sessions + ' 次 · RPE 中位数 ' + row.median_rpe
      })
      .join('；')
  return ''
}
