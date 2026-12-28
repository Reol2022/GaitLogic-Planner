/** Arithmetic pace conversion utility (platform-agnostic). Not a race prediction. */
export type PaceTarget = 'pace' | 'time' | 'distance' | 'lap'

export const DISTANCE_PRESETS = [
  { label: '全马', km: 42.195 },
  { label: '半马', km: 21.0975 },
  { label: '10 公里', km: 10 },
  { label: '5 公里', km: 5 },
] as const

export function convertPace(
  target: PaceTarget,
  distance: number,
  total: number,
  pace: number,
  lap: number,
): { km: number; time: number; pace: number; lap: number } | null {
  let km = distance
  let time = total
  let speed = pace
  if (target === 'pace') speed = time / km
  if (target === 'time') time = km * speed
  if (target === 'distance') km = time / speed
  if (target === 'lap') {
    speed = lap / 0.4
    time = km * speed
  }
  if (![km, time, speed].every((value) => Number.isFinite(value) && value > 0)) return null
  return { km, time, pace: speed, lap: speed * 0.4 }
}

export function formatClock(seconds: number, includeHours = false): string {
  if (!Number.isFinite(seconds) || seconds < 0) return '—'
  const rounded = Math.round(seconds)
  const tail = String(rounded % 60).padStart(2, '0')
  if (includeHours || rounded >= 3600) {
    return (
      String(Math.floor(rounded / 3600)).padStart(2, '0') +
      ':' +
      String(Math.floor(rounded / 60) % 60).padStart(2, '0') +
      ':' +
      tail
    )
  }
  return Math.floor(rounded / 60) + ':' + tail
}
