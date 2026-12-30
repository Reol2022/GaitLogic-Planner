import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import ToolsHubView from './ToolsHubView.vue'

describe('ToolsHubView', () => {
  it('renders the 4 compact core tools without decorative tags or open-tool labels', () => {
    const wrapper = mount(ToolsHubView, {
      global: {
        stubs: {
          PageHeader: { props: ['title'], template: '<header><h1>{{ title }}</h1></header>' },
          RouterLink: { props: ['to'], template: '<a :data-to="to"><slot /></a>' },
        },
      },
    })

    const coreSection = wrapper.find('[aria-label="核心工具"]')
    const coreLinks = coreSection.findAll('a').map((a) => a.attributes('data-to'))
    expect(coreLinks).toEqual([
      '/ai-plan',
      '/training-readiness',
      '/pace-calculator',
      '/data-management',
    ])
    expect(coreSection.text()).not.toContain('打开工具')
    expect(coreSection.findAll('.gl-core-tag')).toHaveLength(0)

    const moreLinks = wrapper.findAll('[aria-label="更多工具与配置"] a').map((a) => a.attributes('data-to'))
    expect(moreLinks).toEqual([
      '/runner-state',
      '/pace-rules',
      '/data-sync',
      '/adaptive-weekly-review',
      '/cycles',
    ])
  })
})
