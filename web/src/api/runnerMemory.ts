import request from '@/api/request'

export interface MemoryCandidate { kind: string; value: string; valid_until: string | null }
export interface MemoryRow extends MemoryCandidate { id: number; status: string; version: number }
const root = '/runner-memory'
const quiet = { skipErrorMessage: true }

export function previewMemory(message: string) {
  return request.post<MemoryCandidate | null>(root + '/extract', { message }, quiet)
}
export function fetchMemoryRows() {
  return request.get<{ items: MemoryRow[]; enabled: boolean }>(root, quiet)
}
export async function confirmMemory(candidate: MemoryCandidate) {
  const row = await request.post<MemoryRow>(root, candidate, quiet)
  if (row.status === 'pending_confirmation') await request.post(root + '/' + row.id + '/confirm', undefined, quiet)
}
export function deleteMemory(id: number) { return request.delete(root + '/' + id, quiet) }

const labels: Record<string, string> = {
  MON: '周一', TUE: '周二', WED: '周三', THU: '周四', FRI: '周五', SAT: '周六', SUN: '周日',
  INTERVAL: '间歇跑', TEMPO: '节奏跑', HILLS: '坡跑', EASY: '轻松跑', BRIEF: '简短', DETAILED: '详细',
}
export function describeMemory(item: MemoryCandidate): string {
  if (item.kind === 'GOAL_DISCUSSION') return `讨论目标：${item.value}`
  if (item.kind === 'GOAL_RESULT') return `目标调整候选：半马 ${item.value.slice(3)} 分钟`
  if (item.kind === 'GOAL_CANCEL') return '拟取消原目标，正式周期保持不变'
  if (item.kind === 'TEMP_REST_DAY') return `${item.valid_until} 休息（临时）`
  const value = labels[item.value] || '未知'
  if (item.kind === 'REST_DAY') return `通常${value}休息`
  if (item.kind === 'SESSION_FORMAT') return `偏好${value}`
  return `偏好${value}的回答`
}
