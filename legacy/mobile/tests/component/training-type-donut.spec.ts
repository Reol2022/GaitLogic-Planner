import { mount } from '@vue/test-utils';
import { expect, it, vi } from 'vitest';
import TrainingTypeDonut from '../../components/charts/TrainingTypeDonut.uvue';
import { dismissChartSelection } from '../../services/chart-selection';

const items = [
  { label: '轻松跑', count: 3, amount: 12.345, missing: 1 },
  { label: '间歇跑', count: 1, amount: 7, missing: 0 },
  { label: '未分类', count: 1, amount: null, missing: 1 },
];

it('opens distance and count from a sector or legend and clears the selected type outside', async () => {
  vi.stubGlobal('uni', { createSelectorQuery() {} });
  const chart = mount(TrainingTypeDonut, { props: { items } });
  try {
    const native = chart.get('gait-bar-chart');
    await native.trigger('chartready');
    await native.trigger('chartselect', { detail: { key: '轻松跑' } });
    expect(chart.get('.selection-value').text()).toBe('轻松跑 · 已知 12.35 公里 · 3 次');
    await chart.findAll('.legend-item')[2].trigger('click');
    expect(chart.get('.selection-value').text()).toBe('未分类 · 距离缺失 · 1 次');
    dismissChartSelection();
    await chart.vm.$nextTick();
    expect(chart.find('.selection-value').exists()).toBe(false);
  } finally { chart.unmount(); vi.unstubAllGlobals(); }
});
