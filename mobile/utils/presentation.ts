const limitationLabels: Record<string, string> = {
  actual_intensity_evidence_incomplete: '部分活动缺少实际强度分类。',
  composite_workout_intensity_segments_not_split: '复合训练未按不同强度拆分统计。',
  intensity_distance_uses_main_workout_type: '强度跑量按每堂训练的主要类型统计。',
  load_risk_is_not_recovery_clearance: '训练负荷风险不代表已充分恢复或适合加练。',
  rpe_incomplete_28d: '近 28 天部分训练未记录主观用力程度。',
  rpe_incomplete_7d: '近 7 天部分训练未记录主观用力程度。',
  heart_rate_incomplete_28d: '近 28 天部分训练缺少心率数据。',
  heart_rate_incomplete_7d: '近 7 天部分训练缺少心率数据。',
  completion_rate_28d_unavailable_no_planned_sessions: '近 28 天无可用于计算完成率的计划训练。',
  completion_rate_7d_unavailable_no_planned_sessions: '近 7 天无可用于计算完成率的计划训练。',
  no_completed_workouts_28d: '近 28 天没有已完成训练记录。',
  unclassified_workout_distance_excluded_from_intensity_buckets: '未分类训练的距离未计入强度分组。',
  days_since_last_quality_session_unavailable: '未能确认上一次质量课的日期。',
  recovery_data_unavailable: '尚无可用的恢复记录。',
  recovery_data_stale: '恢复记录已过时，不代表当前状态。',
}

export function limitationLabel(code: string): string {
  const label = limitationLabels[code]
  return typeof label === 'string' ? label : /[\u4e00-\u9fff]/.test(code) ? code : '还有一项数据或统计条件未能确认。'
}

export function limitationList(codes: string[]): string[] {
  return [...new Set(codes.map(limitationLabel))]
}

/** Garmin sync timestamps are persisted as UTC. Older REST responses omit the UTC offset. */
export function garminSyncTime(value: string | null | undefined, timezone?: string): string {
  if (value == null || !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/.test(value)) return '暂无'
  const date = new Date(/(?:Z|[+-]\d{2}:?\d{2})$/i.test(value) ? value : value + 'Z')
  if (!Number.isFinite(date.getTime())) return '暂无'
  if (typeof Intl !== 'undefined' && timezone) {
    try {
      return new Intl.DateTimeFormat('zh-CN', { timeZone: timezone, month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }).format(date)
    } catch { /* Use device local time when the runtime lacks this zone. */ }
  }
  const pad = (num: number): string => String(num).padStart(2, '0')
  return pad(date.getMonth() + 1) + '/' + pad(date.getDate()) + ' ' + pad(date.getHours()) + ':' + pad(date.getMinutes())
}
