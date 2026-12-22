const { test } = require('node:test');
const assert = require('node:assert/strict');
const { resolveTodayHeroMode, planEmptyLabel } = require('../.test-build/domain/today-state');
const { planPayload } = require('../.test-build/domain/plan-form');
const { ApiClient } = require('../.test-build/services/api/client');

test('today hero mode cleanly distinguishes all lifecycle states', () => {
  assert.equal(resolveTodayHeroMode(null, false, false), 'default');
  assert.equal(resolveTodayHeroMode({ should_show_welcome: true, has_training_cycle: false, has_accepted_ai_plan: false, has_excel_import: false, lifecycle_stage: 'not_initialized' }, false, false), 'welcome');
  assert.equal(resolveTodayHeroMode({ should_show_welcome: false, has_training_cycle: false, has_accepted_ai_plan: false, has_excel_import: false, lifecycle_stage: 'skipped', has_training_records: false }, false, false), 'welcome');
  assert.equal(resolveTodayHeroMode({ should_show_welcome: false, has_training_cycle: false, has_accepted_ai_plan: false, has_excel_import: false, lifecycle_stage: 'has_records_no_plan', has_training_records: true }, false, false), 'has_records_no_plan');
  assert.equal(resolveTodayHeroMode({ should_show_welcome: false, has_training_cycle: false, has_accepted_ai_plan: false, has_excel_import: false, lifecycle_stage: 'pending_draft' }, false, false), 'pending_draft');
  assert.equal(resolveTodayHeroMode({ should_show_welcome: false, has_training_cycle: true, has_accepted_ai_plan: true, has_excel_import: false, lifecycle_stage: 'active_cycle' }, false, false), 'active_cycle');
  assert.equal(resolveTodayHeroMode({ should_show_welcome: false, has_training_cycle: true, has_accepted_ai_plan: true, has_excel_import: false, lifecycle_stage: 'completed_cycle' }, false, false), 'completed_cycle');

  assert.match(planEmptyLabel('active_cycle', false, true), /不代表休息日/);
  assert.match(planEmptyLabel('welcome', false, false), /选择开始方式/);
  assert.match(planEmptyLabel('completed_cycle', false, true), /上一周期已完成/);
});

test('regular_training plan payload omits target_distance cleanly while race mode requires it', () => {
  const regular = planPayload({
    training_goal_type: 'regular_training',
    goal_description: '每周健康跑',
    runner_level: 'beginner',
    current_weekly_mileage_km: '15',
    recent_4w_avg_mileage_km: '12',
    available_training_days_per_week: '3',
    target_distance: '',
    plan_start_date: '2026-12-23',
    plan_weeks: '6',
    intensity_style: 'conservative',
    can_double_run: 'false',
  }, {});
  assert.equal(regular.training_goal_type, 'regular_training');
  assert.equal(regular.target_distance, null);
  assert.equal(regular.goal_description, '每周健康跑');

  assert.throws(() => planPayload({
    training_goal_type: 'race',
    runner_level: 'beginner',
    current_weekly_mileage_km: '15',
    recent_4w_avg_mileage_km: '12',
    available_training_days_per_week: '3',
    target_distance: '',
    plan_start_date: '2026-12-23',
    plan_weeks: '6',
    intensity_style: 'conservative',
    can_double_run: 'false',
  }, {}), /目标距离/);
});

test('ApiClient surfaces safe server message on 400/409/429/503 without leaking secrets or stack traces', async () => {
  const safeClient = new ApiClient(
    { request() { return { promise: Promise.resolve({ status: 409, data: { message: '当前已有正在生成的计划任务，请等待完成后再提交。' } }), cancel() {} }; } },
    () => 'https://synthetic.invalid/api',
    { token: () => 'synthetic', epoch: () => 1, invalidate() {} },
  );
  await assert.rejects(safeClient.post('/ai-plan/jobs', {}).promise, err => {
    assert.equal(err.message, '当前已有正在生成的计划任务，请等待完成后再提交。');
    return true;
  });

  const leakyClient = new ApiClient(
    { request() { return { promise: Promise.resolve({ status: 503, data: { message: 'Traceback sk-secret123 https://internal' } }), cancel() {} }; } },
    () => 'https://synthetic.invalid/api',
    { token: () => 'synthetic', epoch: () => 1, invalidate() {} },
  );
  await assert.rejects(leakyClient.post('/ai-plan/jobs', {}).promise, err => {
    assert.equal(err.message, '服务暂不可用，请稍后重试');
    assert.doesNotMatch(err.message, /secret|Traceback|internal/);
    return true;
  });
});
