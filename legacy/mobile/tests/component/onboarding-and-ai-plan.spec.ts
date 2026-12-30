import { beforeEach, afterEach, describe, it, expect, vi } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';
import { reset, showPage, hidePage } from './lifecycle';
import Onboarding from '../../pages/workspace/onboarding.uvue';
import Today from '../../pages/today/index.uvue';
import AIPlan from '../../pages/workspace/ai-plan.uvue';
import RunnerForm from '../../components/common/RunnerForm.uvue';

const mocks = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn(), put: vi.fn(), navigate: vi.fn(), tab: vi.fn(), relaunch: vi.fn(), epoch: 1 }));
vi.mock('../../services/runtime', () => ({
  api: { get: (...args: unknown[]) => mocks.get(...args), post: (...args: unknown[]) => mocks.post(...args), put: (...args: unknown[]) => mocks.put(...args) },
  auth: { state: { user: { id: 1, username: 'synthetic' } }, epoch: () => mocks.epoch },
  requireAuth: async () => true,
  platform: { navigate: (...args: unknown[]) => mocks.navigate(...args), tab: (...args: unknown[]) => mocks.tab(...args), relaunch: (...args: unknown[]) => mocks.relaunch(...args) },
}));

function op<T>(data: T) { return { promise: Promise.resolve(data), cancel: vi.fn() }; }
let wrapper: ReturnType<typeof mount> | null = null;
async function render(component: any, query: Record<string, string> = {}) { reset(query); wrapper = mount(component); await showPage(); await flushPromises(); return wrapper; }
async function click(label: string) { const btn = wrapper!.findAll('button').find(b => b.text().includes(label)); expect(btn, label).toBeTruthy(); await btn!.trigger('click'); await flushPromises(); }

beforeEach(() => { vi.clearAllMocks(); mocks.epoch = 1; mocks.get.mockImplementation(() => op([])); mocks.post.mockImplementation(() => op({})); });
afterEach(() => { hidePage(); wrapper?.unmount(); wrapper = null; vi.useRealTimers(); });

describe('onboarding, today lifecycle states, 3-step AI plan wizard, and keyboard inputs', () => {
  it('completes 3-step onboarding without forcing device connection and supports skipping', async () => {
    await render(Onboarding);
    expect(wrapper!.text()).toContain('第 1 / 3 步');
    await wrapper!.find('.guide-card-primary').trigger('click');
    await flushPromises();
    expect(wrapper!.text()).toContain('第 2 / 3 步');
    await click('暂不连接，继续');
    expect(wrapper!.text()).toContain('第 3 / 3 步');
    await click('开始制定训练计划');
    expect(mocks.navigate).toHaveBeenCalledWith('/pages/workspace/ai-plan');

    wrapper!.unmount();
    await render(Onboarding);
    await click('暂时跳过，进入今日');
    expect(mocks.post).toHaveBeenCalledWith('/onboarding/skip', {});
    expect(mocks.tab).toHaveBeenCalledWith('/pages/today/index');
  });

  it('shows welcome card for new user, pending draft CTA, and completed cycle summary on Today', async () => {
    const emptyTraining = { as_of: '2026-12-22', items: [], summary: { total_distance_km: 0, total_sessions: 0, unresolved_activity_count: 0 }, details_complete: true };
    mocks.get.mockImplementation((path: string) => {
      if (path === '/onboarding/status') return op({ should_show_welcome: true, has_training_cycle: false, has_accepted_ai_plan: false, has_excel_import: false, lifecycle_stage: 'not_initialized', onboarding_skipped: false });
      if (path.startsWith('/mobile/training')) return op(emptyTraining);
      if (path.startsWith('/mobile/series')) return op({ items: [] });
      if (path.startsWith('/runner-state')) return op({ snapshot: null });
      if (path.startsWith('/integrations/')) return op(null);
      return op([]);
    });
    await render(Today);
    expect(wrapper!.text()).toContain('开始你的第一个训练计划');
    expect(wrapper!.find('.today-summary').exists()).toBe(false);
    wrapper!.unmount();

    mocks.get.mockImplementation((path: string) => {
      if (path === '/onboarding/status') return op({ should_show_welcome: false, has_training_cycle: false, has_accepted_ai_plan: false, has_excel_import: false, lifecycle_stage: 'pending_draft', pending_draft_id: 77, pending_draft_title: '我的草稿计划' });
      if (path.startsWith('/mobile/training')) return op(emptyTraining);
      if (path.startsWith('/mobile/series')) return op({ items: [] });
      if (path.startsWith('/runner-state')) return op({ snapshot: null });
      if (path.startsWith('/integrations/')) return op(null);
      return op([]);
    });
    await render(Today);
    expect(wrapper!.text()).toContain('我的草稿计划');
    await click('预览并启用计划');
    expect(mocks.navigate).toHaveBeenCalledWith('/pages/workspace/ai-plan?draft_id=77');
    wrapper!.unmount();

    mocks.get.mockImplementation((path: string) => {
      if (path === '/onboarding/status') return op({ should_show_welcome: false, has_training_cycle: true, has_accepted_ai_plan: true, has_excel_import: false, lifecycle_stage: 'completed_cycle', latest_completed_cycle_name: '秋季全马周期' });
      if (path.startsWith('/mobile/training')) return op(emptyTraining);
      if (path.startsWith('/mobile/series')) return op({ items: [] });
      if (path.startsWith('/runner-state')) return op({ snapshot: null });
      if (path.startsWith('/integrations/')) return op(null);
      return op([]);
    });
    await render(Today);
    expect(wrapper!.text()).toContain('秋季全马周期 已顺利完成');
    expect(wrapper!.text()).toContain('制定下一周期');
  });

  it('submits async AI plan job, polls real status without fake percentages, and handles failure retry', async () => {
    vi.useFakeTimers();
    let pollCount = 0;
    mocks.get.mockImplementation((path: string) => {
      if (path === '/ai-plan/context') return op({ as_of_date: '2026-12-22', timezone: 'Asia/Shanghai', suggestions: {}, runner_facts: {}, feasibility: [] });
      if (path === '/ai-plan/quota') return op({ remaining_count: 3, can_generate: true });
      if (path === '/ai-plan/jobs/latest') return op(null);
      if (path === '/ai-plan/jobs/501') {
        pollCount++;
        return op(pollCount === 1
          ? { job_id: 501, status: 'running', draft_id: null, error_code: null, error_message: null }
          : { job_id: 501, status: 'failed', draft_id: null, error_code: 'AI_PLAN_TIMEOUT', error_message: 'AI 模型响应超时，请稍后重试。' });
      }
      return op([]);
    });
    mocks.post.mockImplementation((path: string) => {
      if (path === '/ai-plan/context/assess') return op({ feasibility: [] });
      if (path === '/ai-plan/jobs') return op({ job_id: 501, status: 'pending', draft_id: null, error_code: null, error_message: null });
      return op({});
    });

    reset(); wrapper = mount(AIPlan); await showPage(); await vi.advanceTimersByTimeAsync(0);
    await click('规律训练（无比赛）');
    await click('下一步：确认训练基础');
    await wrapper!.get('#field-current_weekly_mileage_km').trigger('input', { detail: { value: '18' } });
    await wrapper!.get('#field-recent_4w_avg_mileage_km').trigger('input', { detail: { value: '16' } });
    await click('下一步：每周安排');
    await click('检查并预览生成请求');
    await click('确认生成草稿');

    expect(wrapper!.text()).toContain('任务已提交 · 排队中');
    expect(wrapper!.text()).not.toContain('%');

    await vi.advanceTimersByTimeAsync(2600);
    expect(wrapper!.text()).toContain('正在生成并校验课表');

    await vi.advanceTimersByTimeAsync(2600);
    expect(wrapper!.text()).toContain('AI 模型响应超时');
    expect(wrapper!.text()).toContain('安全重试');

    const jobCall = mocks.post.mock.calls.find(call => call[0] === '/ai-plan/jobs');
    expect(jobCall).toBeTruthy();
    expect(jobCall![1].training_goal_type).toBe('regular_training');
    expect(jobCall![1].target_distance).toBeNull();
  });

  it('RunnerForm forwards focus, blur, keyboardheightchange, and uses adjust-position=false', async () => {
    wrapper = mount(RunnerForm, {
      props: {
        fields: [{ key: 'note', label: '备注', kind: 'textarea', placeholder: '输入备注' }],
        values: { note: '' },
        disabled: false,
      },
    });
    const area = wrapper.get('#field-note');
    expect(area.attributes('adjust-position')).toBe('false');
    area.element.dispatchEvent(new CustomEvent('focus', { detail: { height: 260 } }));
    area.element.dispatchEvent(new CustomEvent('keyboardheightchange', { detail: { height: 290 } }));
    await area.trigger('input', { detail: { value: '膝盖略紧' } });
    await area.trigger('blur');
    await flushPromises();

    expect(wrapper.emitted('fieldFocus')).toEqual([['field-wrap-note', expect.anything()]]);
    expect(wrapper.emitted('keyboardChange')).toHaveLength(1);
    expect(wrapper.emitted('update')).toEqual([['note', '膝盖略紧']]);
    expect(wrapper.emitted('fieldBlur')).toHaveLength(1);
  });
});
