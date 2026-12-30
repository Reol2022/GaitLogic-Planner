import { mount, flushPromises } from '@vue/test-utils';
import { describe, it, expect, vi } from 'vitest';
import request from '@/api/request';
import Panel from './GiloAutomationPanel.vue';

vi.mock('@/api/request', () => ({ default: { get: vi.fn(), put: vi.fn(), post: vi.fn() } }));

describe('Gilo 授权', () => {
  it('续期时不扩大已有的新增权限和批次上限', async () => {
    const grant = { plan_actions_available: true, active_cycle_id: 1, grant_version: 3, plan_mode: 'REQUIRE_APPROVAL',
      through_date: '2026-12-17', allow_create: true, allow_update: false, max_operations: 2 };
    vi.mocked(request.get).mockResolvedValue(grant);
    vi.mocked(request.put).mockResolvedValue(grant);
    const view = mount(Panel, { global: { stubs: { RouterLink: true } } });
    try {
      await flushPromises();
      const form = view.get('fieldset');
      const boxes = form.findAll<HTMLInputElement>('input[type=checkbox]');
      expect(boxes.map(box => box.element.checked)).toEqual([true, false, false]);
      await boxes[2].setValue(true);
      await form.get('button').trigger('click');
      await flushPromises();
      expect(request.put).toHaveBeenCalledWith('/coach/automation', expect.objectContaining({
        allow_create: true, allow_update: false, max_operations: 2, confirm_plan_scope: true, expected_grant_version: 3,
      }));
      expect(boxes[2].element.checked).toBe(false);
    } finally {
      view.unmount();
    }
  });
});
