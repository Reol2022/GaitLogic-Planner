import { expect, test } from 'vitest'
import {
  extractStructuredWorkoutDetails,
  formatMetersAsKm,
  formatPlanKm,
  groupPlanByNaturalWeeks,
} from '../src/domain/plan-schedule'

test('formats meters cleanly in km with short-distance meter annotations', () => {
  expect(formatMetersAsKm(400)).toBe('0.4 km（400 m）')
  expect(formatMetersAsKm(10000)).toBe('10 km')
  expect(formatPlanKm(12.5)).toBe('12.5 km')
  expect(formatPlanKm(null)).toBe('距离未估算')
})

test('groups 2026-12-30..2027-02-28 into 61 days and 9 natural weeks with partial Week 1', () => {
  const start = new Date(Date.UTC(2026, 11, 30))
  const end = new Date(Date.UTC(2027, 1, 28))
  const workouts = []
  let order = 1
  for (let ms = start.getTime(); ms <= end.getTime(); ms += 86_400_000) {
    const iso = new Date(ms).toISOString().slice(0, 10)
    const dow = new Date(ms).getUTCDay()
    workouts.push({
      workout_date: iso,
      main_type_raw: dow === 1 ? 'Rest' : 'E',
      main_type_normalized: dow === 1 ? 'rest' : 'easy',
      planned_distance_km: dow === 1 ? 0 : 6,
      planned_content: dow === 1 ? '休息日' : '轻松跑',
      sort_order: order++,
    })
  }
  const res = groupPlanByNaturalWeeks(workouts, '2026-12-30', '2027-02-28')
  expect(res.summary.totalDays).toBe(61)
  expect(res.summary.totalNaturalWeeks).toBe(9)
  expect(res.weeks[0].isPartialWeek).toBe(true)
  expect(res.weeks[0].coveredDaysCount).toBe(5)
  expect(res.weeks[0].days[0].dayKind).toBe('out_of_range')
  expect(res.weeks[0].days[1].dayKind).toBe('out_of_range')
  expect(res.weeks[0].restDayCount).toBe(0)
})

test('preserves double-run sessions separately and parses structured interval details', () => {
  const grouped = groupPlanByNaturalWeeks([
    { workout_date: '2027-01-07', main_type_raw: 'E', main_type_normalized: 'easy', planned_distance_km: 4, planned_content: '晨跑', sort_order: 1 },
    { workout_date: '2027-01-07', main_type_raw: 'T1', main_type_normalized: 'tempo', planned_distance_km: 8, planned_content: '晚跑', sort_order: 2 },
  ], '2027-01-04', '2027-01-10')
  expect(grouped.weeks[0].trainingDayCount).toBe(1)
  expect(grouped.weeks[0].trainingSessionCount).toBe(2)
  expect(grouped.weeks[0].days[3].dayKind).toBe('double')

  const details = extractStructuredWorkoutDetails({
    workout_date: '2027-01-05',
    planned_content: '4x400',
    structured_workout: {
      name: '短间歇',
      steps: [
        { kind: 'WARMUP', end: { kind: 'DISTANCE', meters: 1500 } },
        {
          kind: 'REPEAT',
          iterations: 4,
          steps: [
            { kind: 'RUN', end: { kind: 'DISTANCE', meters: 400 }, intensity_zone: 'R' },
            { kind: 'REST', end: { kind: 'TIME', seconds: 90 } },
          ],
        },
      ],
    },
  })
  expect(details.warmup[0]).toBe('1.5 km')
  expect(details.intervals[0].workText).toBe('0.4 km（400 m）')
  expect(details.recovery[0]).toContain('1 分 30 秒休息')
})
