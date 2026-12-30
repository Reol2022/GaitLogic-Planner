/** A native route can supply a decoded or still-escaped query value. Never decode twice. */
export function trainingRef(value: unknown, activityOnly = false): string | null {
  if (typeof value !== 'string' || value.length > 64) return null
  const pattern = activityOnly ? /^external_activity:[1-9][0-9]{0,17}$/ : /^(workout_log|external_activity):[1-9][0-9]{0,17}$/
  if (pattern.test(value)) return value
  try { const decoded = decodeURIComponent(value); return pattern.test(decoded) ? decoded : null }
  catch { return null }
}

export function trainingDetailPage(value: unknown): string | null {
  const record = trainingRef(value)
  return record == null ? null : '/pages/training/detail?record_ref=' + encodeURIComponent(record)
}
