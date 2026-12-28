export interface CycleWorkout {
  block_id: number
  workout_date: string | null
  phase_name?: string | null
  main_type_normalized: string
  planned_distance_km: number | string | null
  workout_log?: { actual_distance_km: number | string | null } | null
}

export interface CycleBlock {
  id: number
  block_name: string
  sort_order: number
}

export interface TypeEntry {
  label: string
  count: number
  amount: number | null
  missing: number
}

export interface TypeBucket {
  key: string
  label: string
  amount: number
  values: TypeEntry[]
}

const TYPE_LABELS: Record<string, string> = {
  easy: '轻松跑',
  easy_with_speed: '轻松跑 + 速度',
  interval_speed: '间歇 / 速度',
  tempo: '节奏跑',
  recovery: '恢复跑',
  long_run: '长距离',
  rest: '休息',
  mixed: '混合',
  unknown: '未知',
}

function toPositiveKm(value: number | string | null | undefined): number {
  const parsed = Number(value ?? 0)
  return Number.isFinite(parsed) && parsed > 0 ? parsed : 0
}

function workoutKm(workout: CycleWorkout): number {
  return toPositiveKm(workout.workout_log?.actual_distance_km) || toPositiveKm(workout.planned_distance_km)
}

function mix(workouts: CycleWorkout[]): TypeEntry[] {
  const entries = new Map<string, TypeEntry>()
  for (const workout of workouts) {
    const label = TYPE_LABELS[workout.main_type_normalized] ?? '未知'
    const entry = entries.get(label) ?? { label, count: 0, amount: 0, missing: 0 }
    entry.count++
    entry.amount = (entry.amount ?? 0) + workoutKm(workout)
    entries.set(label, entry)
  }
  return Array.from(entries.values())
}

export function typeDistribution(workouts: CycleWorkout[], blocks: CycleBlock[]) {
  const months = new Map<string, CycleWorkout[]>()
  const weeks = new Map<number, CycleWorkout[]>()
  const byId = new Map<number, CycleBlock>()
  for (const block of blocks) byId.set(block.id, block)
  for (const workout of workouts) {
    const month = workout.workout_date?.slice(0, 7) || '未填日期'
    if (!months.has(month)) months.set(month, [])
    months.get(month)!.push(workout)
    if (!weeks.has(workout.block_id)) weeks.set(workout.block_id, [])
    weeks.get(workout.block_id)!.push(workout)
  }
  function bucket(key: string, label: string, items: CycleWorkout[]): TypeBucket {
    const values = mix(items)
    return { key, label, values, amount: values.reduce((sum, entry) => sum + (entry.amount ?? 0), 0) }
  }
  return {
    cycle: mix(workouts).sort((a, b) => (b.amount ?? 0) - (a.amount ?? 0)),
    month: Array.from(months.keys())
      .sort()
      .map((key) => bucket(key, key, months.get(key)!)),
    week: Array.from(weeks.keys())
      .sort((a, b) => (byId.get(a)?.sort_order ?? a) - (byId.get(b)?.sort_order ?? b) || a - b)
      .map((key) => {
        const items = weeks.get(key)!
        return bucket(String(key), byId.get(key)?.block_name || items[0].phase_name || '训练块 ' + key, items)
      }),
  }
}
