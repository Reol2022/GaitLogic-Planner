import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import {
  BottomSheet,
  ChatComposer,
  Dialog,
  GlassSurface,
  MetricDisplay,
  SegmentedControl,
  TrainingCard,
} from './index'

describe('V7.1 Design System core components', () => {
  it('renders GlassSurface tiers and interactive glow attributes', async () => {
    const wrapper = mount(GlassSurface, {
      props: { tier: 'liquid-refract', interactive: true, radius: '22px' },
      slots: { default: '<span>Glass</span>' },
    })
    expect(wrapper.classes()).toContain('gl-glass--liquid-refract')
    expect(wrapper.classes()).toContain('gl-glass-interactive')
    expect(wrapper.attributes('style')).toContain('border-radius: 22px')
  })

  it('switches SegmentedControl value and updates sliding index', async () => {
    const wrapper = mount(SegmentedControl, {
      props: {
        modelValue: '7d',
        options: [
          { value: '7d', label: '7 天' },
          { value: '28d', label: '28 天' },
        ],
      },
    })
    const buttons = wrapper.findAll('button')
    expect(buttons[0].attributes('aria-pressed')).toBe('true')
    await buttons[1].trigger('click')
    expect(wrapper.emitted('update:modelValue')).toEqual([['28d']])
  })

  it('formats MetricDisplay values and honest missing placeholder', () => {
    const numWrapper = mount(MetricDisplay, {
      props: { value: 12.345, decimals: 1, unit: 'km', animate: false },
    })
    expect(numWrapper.text()).toContain('12.3')
    expect(numWrapper.text()).toContain('km')

    const emptyWrapper = mount(MetricDisplay, {
      props: { value: null, unit: 'km', animate: false },
    })
    expect(emptyWrapper.text()).toBe('—')
  })

  it('renders TrainingCard hero track SVG when enabled', () => {
    const wrapper = mount(TrainingCard, {
      props: { variant: 'hero', showTrack: true },
      slots: { default: '<p>Workout</p>' },
    })
    expect(wrapper.classes()).toContain('gl-training-card--hero')
    expect(wrapper.find('svg.gl-training-card__track').exists()).toBe(true)
  })

  it('emits submit and chip selection from ChatComposer', async () => {
    const wrapper = mount(ChatComposer, {
      props: { modelValue: '今天跑什么？', chips: ['负荷总结'] },
    })
    await wrapper.find('.gl-chip').trigger('click')
    expect(wrapper.emitted('selectChip')).toEqual([['负荷总结']])
    await wrapper.find('form').trigger('submit')
    expect(wrapper.emitted('submit')).toHaveLength(1)
  })

  it('closes Dialog and BottomSheet on close button click', async () => {
    const dialog = mount(Dialog, {
      props: { modelValue: true, title: '测试弹窗' },
      global: { stubs: { teleport: true } },
    })
    await dialog.find('.gl-dialog-close').trigger('click')
    expect(dialog.emitted('update:modelValue')).toEqual([[false]])

    const sheet = mount(BottomSheet, {
      props: { modelValue: true, title: '测试抽屉' },
      global: { stubs: { teleport: true } },
    })
    await sheet.find('.gl-sheet-close').trigger('click')
    expect(sheet.emitted('update:modelValue')).toEqual([[false]])
  })
})
