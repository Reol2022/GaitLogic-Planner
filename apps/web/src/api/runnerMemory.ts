import request from '@/api/request'

import type { MemoryCandidate, MemoryRow } from "@gaitlogic/shared"
export { describeMemory } from "@gaitlogic/shared"
export type { MemoryCandidate, MemoryRow } from "@gaitlogic/shared"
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
