import { mount, flushPromises } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import NativeLoadPanel from '../../components/charts/NativeLoadPanel.uvue'

const get = vi.hoisted(() => vi.fn())
vi.mock('../../services/runtime', () => ({
  api: { get }, auth: { epoch: () => 1 },
}))

it('uses separate activity points, distinguishing a recorded zero from missing load', async () => {
  const date = '2026-07-02'
  get.mockReturnValue({ cancel: vi.fn(), promise: Promise.resolve({ truncated: false, items: [
    { activity_ref: 'external_activity:2', activity_date: date, exercise_load: 0, aerobic_effect: 2 },
    { activity_ref: 'external_activity:1', activity_date: date, exercise_load: null, aerobic_effect: 3 },
  ] }) })
  const wrapper = mount(NativeLoadPanel, { props: { asOf: date } })
  try {
    await flushPromises()
    expect(get).toHaveBeenCalledWith('/training-load/native?source=garmin_epoc&days=28&end_date=' + date)
    expect(wrapper.findAll('.line-dot')).toHaveLength(1)
    expect(wrapper.findAll('.line-connector')).toHaveLength(0)
    expect(wrapper.text()).toContain('不绘制绿色区域')
    await wrapper.findAll('.bar-column')[0]!.trigger('click')
    expect(wrapper.get('.chart-selection').text()).toBe('负荷暂无')
    await wrapper.findAll('.bar-column')[1]!.trigger('click')
    expect(wrapper.findAll('.bar-selected')).toHaveLength(1)
    expect(wrapper.get('.chart-selection').text()).toBe('0 分')
    await wrapper.findAll('button').find(item => item.text() === '90 天')!.trigger('click')
    expect(get).toHaveBeenLastCalledWith('/training-load/native?source=garmin_epoc&days=90&end_date=' + date)
  } finally {
    wrapper.unmount()
  }
})

it('draws only supplied Garmin bounds and breaks the line across a missing day', async () => {
  const snapshot = { source: 'garmin_epoc', device_ref: 'synthetic-device' }
  get.mockReturnValue({ cancel: vi.fn(), promise: Promise.resolve({ items: [], daily_snapshots: [
    { ...snapshot, snapshot_date: '2026-07-01', acute_load: 220, optimal_lower: 150, optimal_upper: 300 },
    { ...snapshot, snapshot_date: '2026-07-02', acute_load: 240, optimal_lower: 170, optimal_upper: 310 },
    { ...snapshot, snapshot_date: '2026-07-04', acute_load: 260, optimal_lower: 500, optimal_upper: 220 },
  ] }) })
  const wrapper = mount(NativeLoadPanel, { props: { asOf: '2026-07-04' } })
  try {
    await flushPromises()
    expect(wrapper.text()).toContain('Garmin 急性负荷')
    expect(wrapper.text()).toContain('Garmin 最佳负荷区间')
    expect(wrapper.findAll('.line-band')).toHaveLength(2)
    expect(wrapper.findAll('.line-connector')).toHaveLength(1)
    expect(wrapper.findAll('.bar-missing')).toHaveLength(1)
    expect(wrapper.findAll('.line-dot')).toHaveLength(3)
  } finally { wrapper.unmount() }
})
