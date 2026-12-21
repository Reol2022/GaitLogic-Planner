import { mount } from '@vue/test-utils';
import { expect, it, vi } from 'vitest';
import { h } from 'vue';
import SeriesBars from '../../components/charts/SeriesBars.uvue';
import { dismissChartSelection } from '../../services/chart-selection';

it('does not leave an empty axis when all values are absent', () => {
  const chart = mount(SeriesBars, { props: { items: [{ date: '2026-11-30', distance_km: null }] } });
  try {
    expect(chart.text()).toContain('暂无可绘制的跑量数据');
    expect(chart.find('.chart-axis').exists()).toBe(false);
    expect(chart.find('gait-bar-chart').exists()).toBe(false);
  } finally { chart.unmount(); }
});

it('restores usable bars when the WeChat image cannot load', async () => {
  vi.stubGlobal('uni', { createSelectorQuery() {} });
  const chart = mount(SeriesBars, { props: { items: [{ date: '2026-11-30', distance_km: 7 }] } });
  try {
    await chart.get('gait-bar-chart').trigger('unavailable');
    expect(chart.find('gait-bar-chart').exists()).toBe(false);
    await chart.get('.bar-column').trigger('click');
    expect(chart.get('.chart-selection').text()).toBe('7 公里');
  } finally { chart.unmount(); vi.unstubAllGlobals(); }
});

it('clears the value and highlight on outside taps and when a different chart is selected', async () => {
  const page = mount({
    render: () => h('div', { onClick: dismissChartSelection }, [
      h('button', 'Outside chart'),
      h(SeriesBars, { items: [{ date: '2026-11-29', distance_km: 7 }] }),
      h(SeriesBars, { items: [{ date: '2026-11-30', distance_km: 9 }] }),
    ]),
  });
  try {
    const [first, second] = page.findAll('.bar-column');
    await first.trigger('click');
    expect(page.get('.chart-selection').text()).toBe('7 公里');
    await second.trigger('click');
    expect(page.get('.chart-selection').text()).toBe('9 公里');
    expect(first.classes()).not.toContain('bar-selected');
    await page.get('button').trigger('click');
    expect(page.find('.bar-selected').exists()).toBe(false);
    expect(page.find('.chart-selection').exists()).toBe(false);
    await first.trigger('click');
    await page.findAll('.chart-reading')[0].trigger('click');
    expect(page.find('.bar-selected').exists()).toBe(false);
  } finally { page.unmount(); }
});
