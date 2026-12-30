import { readFileSync } from 'node:fs'
import { expect, test } from 'vitest'
import { advancedPlanFields, planKnowledgeNotice, planPayload, racePlanFields } from '../src/domain/plan-form'

const values = {
  training_goal_type: 'race', target_distance: 'half_marathon',
  target_race_name: '  合成目标赛事  ', target_race_date: '2027-03-20', target_result: '1:30:00',
  plan_start_date: '2027-01-04', plan_weeks: '8', runner_level: 'intermediate',
  current_weekly_mileage_km: '25', recent_4w_avg_mileage_km: '20', available_training_days_per_week: '4',
  intensity_style: 'standard', can_double_run: 'false',
}

test('preserves a race name and an explicitly disabled pace choice in the request', () => {
  expect(planPayload({ ...values, include_pace_guidance: 'false' }, {})).toMatchObject({
    target_race_name: '合成目标赛事', include_pace_guidance: false,
  })
  expect(planPayload(values, {}).include_pace_guidance).toBe(true)
})

test('ignores even invalid stale race data after switching to regular training', () => {
  expect(planPayload({ ...values, training_goal_type: 'regular_training', target_race_date: 'invalid-old-date' }, {})).toMatchObject({
    target_distance: null, target_race_name: null, target_race_date: null, target_result: null,
  })
})

test('the wizard exposes the pace choice and binds race name and knowledge status in draft preview', () => {
  const page = readFileSync(new URL('../src/pages/workspace/ai-plan.vue', import.meta.url), 'utf8')
  expect(advancedPlanFields.find((field) => field.key === 'include_pace_guidance')?.options).toEqual(['true', 'false'])
  expect(racePlanFields.some((field) => field.key === 'target_race_name')).toBe(true)
  expect(page.includes('...racePlanFields, ...advancedPlanFields')).toBe(true)
  expect(page.includes('draft.target_race_name')).toBe(true)
  expect(page.includes('planKnowledgeNotice(draft.value?.knowledge_retrieval_status)')).toBe(true)
  expect(page.includes('{{ knowledgeNotice }}')).toBe(true)
})

test('shows separate notices for unavailable and empty retrieval without guessing old draft status', () => {
  expect(planKnowledgeNotice('UNAVAILABLE')).toContain('训练知识暂时不可用')
  expect(planKnowledgeNotice('EMPTY')).toContain('未找到适用的训练知识')
  expect(planKnowledgeNotice('USED')).toBeNull()
  expect(planKnowledgeNotice(undefined)).toBeNull()
})

test('uses unified natural-week preview component and removes fake progress percentages', () => {
  const page = readFileSync(new URL('../src/pages/workspace/ai-plan.vue', import.meta.url), 'utf8')
  const preview = readFileSync(new URL('../src/components/training/AiPlanSchedulePreview.vue', import.meta.url), 'utf8')
  expect(page).toContain('AiPlanSchedulePreview')
  expect(page).not.toContain('jobProgressPercent')
  expect(page).not.toContain('{{ jobProgressPercent }}%')
  expect(preview).toContain('groupPlanByNaturalWeeks')
  expect(preview).toContain('extractStructuredWorkoutDetails')
  expect(preview).toContain('不在计划范围内')
  expect(preview).toContain('展开全部')
  expect(preview).toContain('折叠全部')
  expect(preview).toContain('间歇组数与距离')
})

test('wires stage 3 apply preview, approval token, receipt recovery, and version guards', () => {
  const page = readFileSync(new URL('../src/pages/workspace/ai-plan.vue', import.meta.url), 'utf8')
  const preview = readFileSync(new URL('../src/components/training/AiPlanSchedulePreview.vue', import.meta.url), 'utf8')
  expect(page).toContain('/apply-preview')
  expect(page).toContain('approval_token')
  expect(page).toContain('/apply-receipt')
  expect(page).toContain('is_current_version')
  expect(page).toContain('applicationPreview.value = null')
  expect(preview).toContain('is_current_version')
})
