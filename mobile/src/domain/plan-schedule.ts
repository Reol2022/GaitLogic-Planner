/**
 * Platform-agnostic schedule grouping, structured workout formatting,
 * and distance/duration unit helpers (uni-app H5 + MP-Weixin copy of
 * packages/shared/src/domain/planSchedule.ts).
 */

export type StructuredStepEnd =
  | { kind: 'DISTANCE'; meters: number }
  | { kind: 'TIME'; seconds: number }
  | { kind: 'LAP_BUTTON' }

export type StructuredStepTarget =
  | { kind: 'OPEN' }
  | { kind: 'PACE_RANGE'; fastest_seconds_per_km: number; slowest_seconds_per_km: number }
  | { kind: 'HEART_RATE_RANGE'; min_bpm: number; max_bpm: number }

export interface StructuredWorkoutStep {
  kind: 'WARMUP' | 'RUN' | 'RECOVERY' | 'REST' | 'COOLDOWN'
  end: StructuredStepEnd
  target?: StructuredStepTarget
  intensity_zone?: 'REC' | 'E' | 'M' | 'T1' | 'T2' | 'I' | 'R' | null
}

export interface StructuredWorkoutRepeat {
  kind: 'REPEAT'
  iterations: number
  steps: StructuredWorkoutStep[]
}

export type StructuredWorkoutInstruction = StructuredWorkoutStep | StructuredWorkoutRepeat

export interface StructuredWorkoutSpec {
  name: string
  description?: string | null
  sport_type?: 'RUNNING' | string
  workout_version?: number
  estimated_distance_m?: number | null
  estimated_duration_s?: number | null
  steps: StructuredWorkoutInstruction[]
}

export interface PrescriptionQuantityBounds {
  kind: 'EXACT' | 'ESTIMATED' | 'UNKNOWN' | string
  known_target: number
  lower?: number | null
  upper?: number | null
}

export interface PrescriptionTotals {
  distance_m: PrescriptionQuantityBounds
  duration_s?: PrescriptionQuantityBounds
  quality_distance_m?: PrescriptionQuantityBounds
  run_steps?: number
  recovery_steps?: number
}

export interface PlanScheduleWorkoutInput {
  id?: number | null
  workout_date: string
  weekday?: string | null
  block_name?: string | null
  phase_name?: string | null
  planned_content: string
  focus_note?: string | null
  planned_distance_km?: number | string | null
  main_type_raw?: string | null
  main_type_normalized?: string | null
  target_pace_text?: string | null
  sort_order?: number
  structured_workout?: StructuredWorkoutSpec | null
  prescription_totals?: PrescriptionTotals | null
}

export interface FormattedWorkoutInterval {
  reps: number
  workText: string
  recoveryText: string | null
  targetText: string
  zone: string | null
  label: string
}

export interface StructuredWorkoutDetails {
  hasStructured: boolean
  name: string | null
  description: string | null
  warmup: string[]
  main: string[]
  intervals: FormattedWorkoutInterval[]
  recovery: string[]
  cooldown: string[]
  paceAndIntensity: string[]
  summaryLine: string
  purposeAndTips: string
}

export type NaturalWeekDayKind = 'out_of_range' | 'rest' | 'single' | 'double'

export interface NaturalWeekDaySlot<T extends PlanScheduleWorkoutInput = PlanScheduleWorkoutInput> {
  date: string
  weekday: string
  weekdayIndex: number
  shortDateLabel: string
  inPlanRange: boolean
  dayKind: NaturalWeekDayKind
  workouts: T[]
  nonRestCount: number
  totalDistanceKm: number | null
  hasEstimatedDistance: boolean
  hasUnestimatedDistance: boolean
}

export interface NaturalWeekGroup<T extends PlanScheduleWorkoutInput = PlanScheduleWorkoutInput> {
  weekNumber: number
  weekLabel: string
  calendarStart: string
  calendarEnd: string
  calendarRangeLabel: string
  planCoverageStart: string
  planCoverageEnd: string
  coverageRangeLabel: string
  coveredDaysCount: number
  isPartialWeek: boolean
  partialReason: 'start' | 'end' | 'both' | null
  isCrossMonth: boolean
  isCrossYear: boolean
  phaseNames: string[]
  blockNames: string[]
  plannedDistanceKm: number | null
  hasEstimatedDistance: boolean
  trainingDayCount: number
  trainingSessionCount: number
  keyWorkoutCount: number
  restDayCount: number
  days: NaturalWeekDaySlot<T>[]
}

export interface PlanScheduleSummary {
  startDate: string
  endDate: string
  totalDays: number
  totalNaturalWeeks: number
  totalDistanceKm: number | null
  hasEstimatedDistance: boolean
  avgWeeklyDistanceKm: number | null
  totalTrainingDays: number
  totalTrainingSessions: number
  totalKeyWorkouts: number
  totalRestDays: number
  phases: string[]
}

export interface PlanScheduleResult<T extends PlanScheduleWorkoutInput = PlanScheduleWorkoutInput> {
  weeks: NaturalWeekGroup<T>[]
  summary: PlanScheduleSummary
}

const DAY_MS = 86_400_000
const WEEKDAYS_ZH = ['周一', '周二', '周三', '周四', '周五', '周六', '周日'] as const
const KEY_RAW_TYPES = new Set(['T1', 'T2', 'I', 'R', 'MIXED'])
const KEY_NORMALIZED_TYPES = new Set(['tempo', 'interval_speed', 'mixed'])

const ZONE_LABELS_ZH: Record<string, string> = {
  REC: '恢复 REC',
  E: '轻松 E',
  M: '马配 M',
  T1: '阈值 T1',
  T2: '乳酸阈 T2',
  I: '间歇 I',
  R: '重复 R',
}

function parseUtcDayNumber(iso: string | null | undefined): number {
  if (!iso || typeof iso !== 'string') return NaN
  const clean = iso.trim().slice(0, 10)
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(clean)
  if (!match) return NaN
  const y = Number(match[1])
  const m = Number(match[2])
  const d = Number(match[3])
  const ms = Date.UTC(y, m - 1, d)
  return new Date(ms).toISOString().slice(0, 10) === clean ? ms / DAY_MS : NaN
}

function dayNumberToIso(dayNum: number): string {
  return new Date(dayNum * DAY_MS).toISOString().slice(0, 10)
}

function formatShortDate(iso: string, showYear: boolean): string {
  const [y, m, d] = iso.split('-').map(Number)
  if (!Number.isFinite(y) || !Number.isFinite(m) || !Number.isFinite(d)) return iso
  return showYear ? `${y}/${m}/${d}` : `${m}/${d}`
}

function formatRangeLabel(startIso: string, endIso: string, forceYear = false): string {
  const [sy, sm] = startIso.split('-')
  const [ey, em] = endIso.split('-')
  const crossYear = sy !== ey
  if (forceYear || crossYear) {
    return `${startIso} 至 ${endIso}`
  }
  if (sm !== em) {
    return `${Number(sm)}月${Number(startIso.split('-')[2])}日 至 ${Number(em)}月${Number(endIso.split('-')[2])}日`
  }
  return `${Number(sm)}月${Number(startIso.split('-')[2])}日–${Number(endIso.split('-')[2])}日`
}

function roundKm(value: number, digits = 3): number {
  const factor = 10 ** digits
  return Math.round((value + Number.EPSILON) * factor) / factor
}

export function formatKmNumber(km: number): string {
  return String(roundKm(km, 3))
}

export function formatPlanKm(
  value: number | string | null | undefined,
  options?: { estimated?: boolean; emptyText?: string; digits?: number },
): string {
  const emptyText = options?.emptyText ?? '距离未估算'
  if (value == null || value === '') return emptyText
  const num = Number(value)
  if (!Number.isFinite(num)) return emptyText
  const formatted = options?.digits != null ? formatKmNumber(roundKm(num, options.digits)) : formatKmNumber(num)
  const suffix = options?.estimated ? '（估算）' : ''
  return `${formatted} km${suffix}`
}

export function formatMetersAsKm(
  meters: number,
  options?: { shortAuxiliary?: boolean },
): string {
  if (!Number.isFinite(meters) || meters < 0) return '—'
  const cleanMeters = Math.round(meters)
  const kmText = formatKmNumber(cleanMeters / 1000)
  if (cleanMeters > 0 && cleanMeters < 1000 && options?.shortAuxiliary !== false) {
    return `${kmText} km（${cleanMeters} m）`
  }
  return `${kmText} km`
}

export function formatDurationSecondsZh(seconds: number): string {
  if (!Number.isFinite(seconds) || seconds < 0) return '—'
  const total = Math.round(seconds)
  if (total < 60) return `${total} 秒`
  const h = Math.floor(total / 3600)
  const m = Math.floor((total % 3600) / 60)
  const s = total % 60
  if (h > 0) {
    if (m === 0 && s === 0) return `${h} 小时`
    if (s === 0) return `${h} 小时 ${m} 分钟`
    return `${h} 小时 ${m} 分 ${s} 秒`
  }
  return s === 0 ? `${m} 分钟` : `${m} 分 ${s} 秒`
}

function paceSecToText(sec: number): string {
  const s = Math.round(sec)
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`
}

export function formatPaceRangeSeconds(fastest: number, slowest: number): string {
  if (!Number.isFinite(fastest) || !Number.isFinite(slowest)) return ''
  const lo = Math.min(fastest, slowest)
  const hi = Math.max(fastest, slowest)
  return lo === hi ? `${paceSecToText(lo)}/km` : `${paceSecToText(lo)}–${paceSecToText(hi)}/km`
}

function formatStepEnd(end: StructuredStepEnd): string {
  if (end.kind === 'DISTANCE') return formatMetersAsKm(end.meters)
  if (end.kind === 'TIME') return formatDurationSecondsZh(end.seconds)
  return '手动结束'
}

function formatStepTarget(target?: StructuredStepTarget): string {
  if (!target || target.kind === 'OPEN') return ''
  if (target.kind === 'PACE_RANGE') {
    return formatPaceRangeSeconds(target.fastest_seconds_per_km, target.slowest_seconds_per_km)
  }
  if (target.kind === 'HEART_RATE_RANGE') {
    return `${target.min_bpm}–${target.max_bpm} bpm`
  }
  return ''
}

function formatStepZone(zone?: string | null): string {
  if (!zone) return ''
  return ZONE_LABELS_ZH[zone] || zone
}

function formatSingleStep(step: StructuredWorkoutStep): string {
  const kindLabel: Record<StructuredWorkoutStep['kind'], string> = {
    WARMUP: '热身',
    RUN: '跑步',
    RECOVERY: '慢跑恢复',
    REST: '休息',
    COOLDOWN: '冷身',
  }
  const parts = [kindLabel[step.kind] || step.kind, formatStepEnd(step.end)]
  const zone = formatStepZone(step.intensity_zone)
  const target = formatStepTarget(step.target)
  if (zone) parts.push(zone)
  if (target) parts.push(target)
  return parts.join(' ')
}

function stepsEqual(a: StructuredWorkoutStep, b: StructuredWorkoutStep): boolean {
  return JSON.stringify(a) === JSON.stringify(b)
}

function collectTargetHints(step: StructuredWorkoutStep, sink: Set<string>): void {
  const target = formatStepTarget(step.target)
  const zone = formatStepZone(step.intensity_zone)
  if (target && zone) sink.add(`${zone} ${target}`)
  else if (target) sink.add(target)
  else if (zone && step.kind !== 'REST') sink.add(zone)
}

export function isRestWorkout(workout: Pick<PlanScheduleWorkoutInput, 'main_type_raw' | 'main_type_normalized'>): boolean {
  const raw = (workout.main_type_raw || '').trim().toUpperCase()
  const norm = (workout.main_type_normalized || '').trim().toLowerCase()
  return raw === 'REST' || norm === 'rest'
}

export function isKeyWorkout(workout: Pick<PlanScheduleWorkoutInput, 'main_type_raw' | 'main_type_normalized'>): boolean {
  if (isRestWorkout(workout)) return false
  const raw = (workout.main_type_raw || '').trim().toUpperCase()
  const norm = (workout.main_type_normalized || '').trim().toLowerCase()
  if (raw && KEY_RAW_TYPES.has(raw)) return true
  if (norm && KEY_NORMALIZED_TYPES.has(norm)) return true
  return false
}

export function extractStructuredWorkoutDetails(workout: PlanScheduleWorkoutInput): StructuredWorkoutDetails {
  const spec = workout.structured_workout
  const purposeAndTips = (workout.focus_note || '').trim()

  if (!spec || !Array.isArray(spec.steps) || spec.steps.length === 0) {
    const paceAndIntensity: string[] = []
    if (workout.target_pace_text?.trim()) {
      paceAndIntensity.push(workout.target_pace_text.trim())
    }
    return {
      hasStructured: false,
      name: null,
      description: null,
      warmup: [],
      main: [],
      intervals: [],
      recovery: [],
      cooldown: [],
      paceAndIntensity,
      summaryLine: (workout.planned_content || '').trim() || (isRestWorkout(workout) ? '休息日' : '训练课'),
      purposeAndTips,
    }
  }

  const warmup: string[] = []
  const main: string[] = []
  const intervals: FormattedWorkoutInterval[] = []
  const recovery: string[] = []
  const cooldown: string[] = []
  const paceSet = new Set<string>()
  const summaryParts: string[] = []

  const instructions = spec.steps
  let i = 0
  while (i < instructions.length) {
    const item = instructions[i]
    if (item.kind === 'REPEAT') {
      const childSteps = item.steps || []
      const workStep = childSteps.find((s) => s.kind === 'RUN') || childSteps[0]
      const recStep = childSteps.find((s) => s.kind === 'RECOVERY' || s.kind === 'REST')
      childSteps.forEach((s) => collectTargetHints(s, paceSet))

      let totalReps = item.iterations
      const next = instructions[i + 1]
      const hasTrailingSameWork = Boolean(
        workStep
        && recStep
        && childSteps.length === 2
        && next
        && next.kind === 'RUN'
        && stepsEqual(next, workStep),
      )
      if (hasTrailingSameWork) {
        totalReps += 1
        i += 1
      }

      if (workStep) {
        const workText = formatStepEnd(workStep.end)
        const targetText = formatStepTarget(workStep.target)
        const zone = workStep.intensity_zone ? String(workStep.intensity_zone) : null
        const recText = recStep
          ? `${formatStepEnd(recStep.end)}${recStep.kind === 'REST' ? '休息' : '慢跑恢复'}`
          : null
        const recNote = hasTrailingSameWork && recText ? `（组间 ${recText}，末组无恢复）` : recText ? `（组间 ${recText}）` : ''
        const label = `${totalReps} 组 × ${workText}${zone ? ` [${zone}]` : ''}${targetText ? ` ${targetText}` : ''}${recNote}`
        intervals.push({ reps: totalReps, workText, recoveryText: recText, targetText, zone, label })
        main.push(label)
        if (recText) {
          recovery.push(
            hasTrailingSameWork
              ? `组间 ${recText}（共 ${item.iterations} 次）`
              : `组间 ${recText}（共 ${totalReps} 次）`,
          )
        }
        summaryParts.push(`${totalReps} 组 × ${workText}`)
      } else {
        const block = `${item.iterations} 组 ×（${childSteps.map(formatSingleStep).join('；')}）`
        main.push(block)
        summaryParts.push(block)
      }
    } else {
      collectTargetHints(item, paceSet)
      const text = formatSingleStep(item)
      if (item.kind === 'WARMUP') {
        warmup.push(text.replace(/^热身\s+/, ''))
        summaryParts.push(`热身 ${formatStepEnd(item.end)}`)
      } else if (item.kind === 'COOLDOWN') {
        cooldown.push(text.replace(/^冷身\s+/, ''))
        summaryParts.push(`冷身 ${formatStepEnd(item.end)}`)
      } else if (item.kind === 'RECOVERY' || item.kind === 'REST') {
        recovery.push(text)
      } else {
        main.push(text.replace(/^跑步\s+/, ''))
        summaryParts.push(`${formatStepEnd(item.end)}${item.intensity_zone ? ` ${item.intensity_zone}` : ''}`)
      }
    }
    i += 1
  }

  if (workout.target_pace_text?.trim() && paceSet.size === 0) {
    paceSet.add(workout.target_pace_text.trim())
  }

  const baseName = (spec.name || '').trim()
  const detailSummary = summaryParts.join(' · ')
  const summaryLine = baseName && detailSummary
    ? `${baseName}（${detailSummary}）`
    : detailSummary || baseName || (workout.planned_content || '').trim()

  return {
    hasStructured: true,
    name: baseName || null,
    description: (spec.description || '').trim() || null,
    warmup,
    main,
    intervals,
    recovery,
    cooldown,
    paceAndIntensity: Array.from(paceSet),
    summaryLine,
    purposeAndTips,
  }
}

export function groupPlanByNaturalWeeks<T extends PlanScheduleWorkoutInput>(
  workouts: readonly T[] | null | undefined,
  startDate?: string | null,
  endDate?: string | null,
): PlanScheduleResult<T> {
  const validWorkouts = (workouts || []).filter((w) => Number.isFinite(parseUtcDayNumber(w.workout_date)))
  const workoutDays = validWorkouts.map((w) => parseUtcDayNumber(w.workout_date))
  let startNum = parseUtcDayNumber(startDate)
  let endNum = parseUtcDayNumber(endDate)

  if (!Number.isFinite(startNum) && workoutDays.length > 0) startNum = Math.min(...workoutDays)
  if (!Number.isFinite(endNum) && workoutDays.length > 0) endNum = Math.max(...workoutDays)
  if (Number.isFinite(startNum) && workoutDays.length > 0) startNum = Math.min(startNum, ...workoutDays)
  if (Number.isFinite(endNum) && workoutDays.length > 0) endNum = Math.max(endNum, ...workoutDays)

  if (!Number.isFinite(startNum) || !Number.isFinite(endNum) || startNum > endNum) {
    return {
      weeks: [],
      summary: {
        startDate: startDate || '',
        endDate: endDate || '',
        totalDays: 0,
        totalNaturalWeeks: 0,
        totalDistanceKm: null,
        hasEstimatedDistance: false,
        avgWeeklyDistanceKm: null,
        totalTrainingDays: 0,
        totalTrainingSessions: 0,
        totalKeyWorkouts: 0,
        totalRestDays: 0,
        phases: [],
      },
    }
  }

  const byDate = new Map<string, T[]>()
  for (const w of validWorkouts) {
    const key = w.workout_date.trim().slice(0, 10)
    const bucket = byDate.get(key)
    if (bucket) bucket.push(w)
    else byDate.set(key, [w])
  }
  for (const bucket of byDate.values()) {
    bucket.sort((a, b) => (a.sort_order ?? 0) - (b.sort_order ?? 0))
  }

  const startDow = (new Date(startNum * DAY_MS).getUTCDay() + 6) % 7
  const endDow = (new Date(endNum * DAY_MS).getUTCDay() + 6) % 7
  const firstMonday = startNum - startDow
  const lastSunday = endNum + (6 - endDow)
  const planCrossYear = dayNumberToIso(startNum).slice(0, 4) !== dayNumberToIso(endNum).slice(0, 4)

  const weeks: NaturalWeekGroup<T>[] = []
  const allPhases = new Set<string>()
  let totalDistanceAcc: number | null = 0
  let anyEstimated = false
  let totalTrainingDays = 0
  let totalTrainingSessions = 0
  let totalKeyWorkouts = 0
  let totalRestDays = 0

  for (let mon = firstMonday, weekNumber = 1; mon <= lastSunday; mon += 7, weekNumber += 1) {
    const sun = mon + 6
    const calStart = dayNumberToIso(mon)
    const calEnd = dayNumberToIso(sun)
    const covStartNum = Math.max(mon, startNum)
    const covEndNum = Math.min(sun, endNum)
    const covStart = dayNumberToIso(covStartNum)
    const covEnd = dayNumberToIso(covEndNum)
    const coveredDaysCount = covEndNum - covStartNum + 1
    const missingStart = startNum > mon
    const missingEnd = endNum < sun
    const partialReason: NaturalWeekGroup['partialReason'] = missingStart && missingEnd
      ? 'both'
      : missingStart
        ? 'start'
        : missingEnd
          ? 'end'
          : null

    const phaseSet = new Set<string>()
    const blockSet = new Set<string>()
    let weekDistAcc: number | null = 0
    let weekHasEstimated = false
    let weekTrainingDays = 0
    let weekSessions = 0
    let weekKeyCount = 0
    let weekRestDays = 0
    const days: NaturalWeekDaySlot<T>[] = []

    for (let offset = 0; offset < 7; offset += 1) {
      const dayNum = mon + offset
      const iso = dayNumberToIso(dayNum)
      const inPlanRange = dayNum >= startNum && dayNum <= endNum
      const dayWorkouts = inPlanRange ? (byDate.get(iso) || []) : []
      const nonRestWorkouts = dayWorkouts.filter((w) => !isRestWorkout(w))

      let dayDistAcc: number | null = 0
      let dayHasEst = false
      let dayHasUnest = false
      if (!inPlanRange) {
        dayDistAcc = null
      } else if (dayWorkouts.length === 0) {
        dayDistAcc = 0
      } else {
        for (const w of dayWorkouts) {
          if (w.phase_name?.trim()) {
            phaseSet.add(w.phase_name.trim())
            allPhases.add(w.phase_name.trim())
          }
          if (w.block_name?.trim()) {
            blockSet.add(w.block_name.trim())
          }
          if (w.prescription_totals?.distance_m?.kind === 'ESTIMATED') {
            dayHasEst = true
            weekHasEstimated = true
          }
          if (isRestWorkout(w)) continue
          if (w.planned_distance_km == null || w.planned_distance_km === '') {
            dayDistAcc = null
            dayHasUnest = true
          } else {
            const num = Number(w.planned_distance_km)
            if (!Number.isFinite(num)) {
              dayDistAcc = null
              dayHasUnest = true
            } else if (dayDistAcc !== null) {
              dayDistAcc += num
            }
          }
        }
      }

      const dayKind: NaturalWeekDayKind = !inPlanRange
        ? 'out_of_range'
        : nonRestWorkouts.length === 0
          ? 'rest'
          : nonRestWorkouts.length >= 2
            ? 'double'
            : 'single'

      if (inPlanRange) {
        if (nonRestWorkouts.length === 0) {
          weekRestDays += 1
        } else {
          weekTrainingDays += 1
          weekSessions += nonRestWorkouts.length
          weekKeyCount += nonRestWorkouts.filter(isKeyWorkout).length
        }
        if (dayDistAcc === null) {
          weekDistAcc = null
        } else if (weekDistAcc !== null) {
          weekDistAcc += dayDistAcc
        }
      }

      days.push({
        date: iso,
        weekday: WEEKDAYS_ZH[offset],
        weekdayIndex: offset,
        shortDateLabel: formatShortDate(iso, planCrossYear && (iso.endsWith('-01-01') || offset === 0)),
        inPlanRange,
        dayKind,
        workouts: dayWorkouts,
        nonRestCount: nonRestWorkouts.length,
        totalDistanceKm: dayDistAcc === null ? null : roundKm(dayDistAcc, 2),
        hasEstimatedDistance: dayHasEst,
        hasUnestimatedDistance: dayHasUnest,
      })
    }

    const weekDistRounded = weekDistAcc === null ? null : roundKm(weekDistAcc, 2)
    if (weekDistRounded === null) totalDistanceAcc = null
    else if (totalDistanceAcc !== null) totalDistanceAcc += weekDistRounded
    anyEstimated ||= weekHasEstimated
    totalTrainingDays += weekTrainingDays
    totalTrainingSessions += weekSessions
    totalKeyWorkouts += weekKeyCount
    totalRestDays += weekRestDays

    weeks.push({
      weekNumber,
      weekLabel: `第 ${weekNumber} 周`,
      calendarStart: calStart,
      calendarEnd: calEnd,
      calendarRangeLabel: formatRangeLabel(calStart, calEnd, planCrossYear),
      planCoverageStart: covStart,
      planCoverageEnd: covEnd,
      coverageRangeLabel: formatRangeLabel(covStart, covEnd, planCrossYear),
      coveredDaysCount,
      isPartialWeek: coveredDaysCount < 7,
      partialReason,
      isCrossMonth: calStart.slice(0, 7) !== calEnd.slice(0, 7),
      isCrossYear: calStart.slice(0, 4) !== calEnd.slice(0, 4),
      phaseNames: Array.from(phaseSet),
      blockNames: Array.from(blockSet),
      plannedDistanceKm: weekDistRounded,
      hasEstimatedDistance: weekHasEstimated,
      trainingDayCount: weekTrainingDays,
      trainingSessionCount: weekSessions,
      keyWorkoutCount: weekKeyCount,
      restDayCount: weekRestDays,
      days,
    })
  }

  const totalDays = endNum - startNum + 1
  const totalDistanceRounded = totalDistanceAcc === null ? null : roundKm(totalDistanceAcc, 2)
  const fullWeeks = weeks.filter((w) => !w.isPartialWeek && w.plannedDistanceKm != null)
  const avgWeeklyDistanceKm = fullWeeks.length > 0
    ? roundKm(fullWeeks.reduce((acc, w) => acc + (w.plannedDistanceKm || 0), 0) / fullWeeks.length, 1)
    : totalDistanceRounded != null && weeks.length > 0
      ? roundKm(totalDistanceRounded / weeks.length, 1)
      : null

  return {
    weeks,
    summary: {
      startDate: dayNumberToIso(startNum),
      endDate: dayNumberToIso(endNum),
      totalDays,
      totalNaturalWeeks: weeks.length,
      totalDistanceKm: totalDistanceRounded,
      hasEstimatedDistance: anyEstimated,
      avgWeeklyDistanceKm,
      totalTrainingDays,
      totalTrainingSessions,
      totalKeyWorkouts,
      totalRestDays,
      phases: Array.from(allPhases),
    },
  }
}

export function workoutTypeBadgeMeta(raw?: string | null, normalized?: string | null): {
  label: string
  color: string
  zoneKey: string
} {
  const code = (raw || '').trim().toUpperCase()
  const norm = (normalized || '').trim().toLowerCase()
  if (code === 'REST' || norm === 'rest') return { label: '休息日', color: '#94a3b8', zoneKey: 'rest' }
  if (code === 'REC' || norm === 'recovery') return { label: '恢复跑', color: '#0ea5e9', zoneKey: 'REC' }
  if (code === 'E' || norm === 'easy' || norm === 'easy_with_speed') return { label: '轻松跑', color: '#10b981', zoneKey: 'E' }
  if (code === 'LSD' || norm === 'long_run') return { label: '长距离', color: '#2563eb', zoneKey: 'E' }
  if (code === 'M') return { label: '马配跑', color: '#3b82db', zoneKey: 'M' }
  if (code === 'T1') return { label: '阈值 T1', color: '#f59e0b', zoneKey: 'T1' }
  if (code === 'T2' || norm === 'tempo') return { label: '阈值 T2', color: '#f97316', zoneKey: 'T2' }
  if (code === 'I' || norm === 'interval_speed') return { label: '间歇 I', color: '#e11d48', zoneKey: 'I' }
  if (code === 'R') return { label: '重复 R', color: '#8b5cf6', zoneKey: 'R' }
  if (code === 'MIXED' || norm === 'mixed') return { label: '混合课', color: '#0d9488', zoneKey: 'mixed' }
  return { label: code || '训练', color: '#64748b', zoneKey: 'other' }
}
