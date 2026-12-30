import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'

const mobileRoot = resolve(__dirname, '..')

describe('MP-WEIXIN V7.1 floating tab bar & glass tokens', () => {
  it('keeps tokens-mp.css, FloatingTabBar.vue, and AmbientBackdrop.vue WXSS-safe', () => {
    const files = [
      'src/styles/tokens-mp.css',
      'src/components/common/FloatingTabBar.vue',
      'src/components/common/AmbientBackdrop.vue',
    ]
    for (const rel of files) {
      const content = readFileSync(resolve(mobileRoot, rel), 'utf8')
      expect(content, `${rel} should not use :root`).not.toContain(':root')
      expect(content, `${rel} should not use color-mix(`).not.toContain('color-mix(')
      expect(content, `${rel} should not use :has(`).not.toContain(':has(')
    }

    const tokensMp = readFileSync(resolve(mobileRoot, 'src/styles/tokens-mp.css'), 'utf8')
    expect(tokensMp).toContain('backdrop-filter:')
    expect(tokensMp).toContain('.reduced-motion')
  })

  it('matches all 5 pages.json tabBar paths inside FloatingTabBar.vue', () => {
    const pagesJson = JSON.parse(readFileSync(resolve(mobileRoot, 'src/pages.json'), 'utf8')) as {
      tabBar: { list: Array<{ pagePath: string }> }
    }
    const tabBarSource = readFileSync(
      resolve(mobileRoot, 'src/components/common/FloatingTabBar.vue'),
      'utf8',
    )
    expect(pagesJson.tabBar.list).toHaveLength(5)
    for (const item of pagesJson.tabBar.list) {
      expect(tabBarSource).toContain(`'/${item.pagePath}'`)
    }
  })
})
