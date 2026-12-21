import { describe, expect, it } from 'vitest';
import { mount } from '@vue/test-utils';
import MarkdownMessage from '../../components/coach/MarkdownMessage.uvue';
import CoachStructuredResponse from '../../components/coach/CoachStructuredResponse.uvue';
import type { CoachPresentation, TermAnnotation } from '../../utils/coachPresentation';

const term: TermAnnotation = {
  term_id: 'lt_mobile',
  name_zh: '乳酸阈值',
  name_en: 'Lactate Threshold',
  aliases: ['乳酸阈值'],
  category: 'physiology',
  definition: '乳酸生成与清除达到动态平衡的临界强度。',
  applicability: '适合作为耐力巡航核心区间。',
  common_misconceptions: '并非全力冲刺配速。',
  source_ids: ['Daniels Running Formula'],
  version: '1.2',
  status: 'active',
};

const presentation: CoachPresentation = {
  schema_version: '1.0',
  blocks: [
    {
      id: 'blk-1',
      type: 'training_volume_chart',
      title: '近期跑量分布',
      evidence_ref: 'e1',
      source_kind: 'garmin',
      source_label: 'Garmin 活动',
      range_start: '2026-12-15',
      range_end: '2026-12-21',
      rows: [{ label: '12-20 长距离', metrics: [{ label: '距离', value: 18.2, unit: 'km' }] }],
      detail: '长距离占比合理。',
    },
  ],
  term_annotations: [term],
  suggested_questions: [{ id: 'sq-1', question: '下周如何安排减量？' }],
  actions: [{ type: 'open_adaptive_proposal', proposal_id: 701 }],
};

describe('Mobile Gilo parity components', () => {
  it('opens touch Bottom Sheet for term annotations with full structured metadata', async () => {
    const wrapper = mount(MarkdownMessage, {
      props: { content: '今日核心为乳酸阈值巡航。', annotations: [term] },
    });
    const trigger = wrapper.get('.term-link');
    expect(trigger.text()).toBe('乳酸阈值');
    await trigger.trigger('click');
    expect(wrapper.find('.term-sheet').exists()).toBe(true);
    expect(wrapper.text()).toContain('运动生理');
    expect(wrapper.text()).toContain('适用条件');
    expect(wrapper.text()).toContain('常见误解');
    expect(wrapper.text()).toContain('Daniels Running Formula');
    await wrapper.get('.close-term').trigger('click');
    expect(wrapper.find('.term-sheet').exists()).toBe(false);
  });

  it('renders structured cards, confirmation boundary proposal card, and follow-up actions', async () => {
    const wrapper = mount(CoachStructuredResponse, {
      props: { presentation },
    });
    expect(wrapper.text()).toContain('跑量分布');
    expect(wrapper.text()).toContain('18.2 km');
    expect(wrapper.text()).toContain('训练计划草案 · 需确认');
    await wrapper.get('.proposal-button').trigger('click');
    expect(wrapper.emitted('proposal')?.[0]).toEqual([701]);
    await wrapper.get('.suggestion').trigger('click');
    expect(wrapper.emitted('question')?.[0]?.[0]).toEqual(presentation.suggested_questions[0]);
  });
});
