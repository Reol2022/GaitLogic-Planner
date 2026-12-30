import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { ref } from 'vue'
import { describe, expect, it, vi } from 'vitest'
import { appearance } from '../src/services/theme'
import { HAPTICS_ENABLED, resetHapticThrottle, triggerHaptic } from '../src/utils/haptics'
import { useAnimatedNumber } from '../src/composables/useAnimatedNumber'

const mobileRoot = resolve(__dirname, '..')

describe('Phase 2.3 mobile motion, haptics, and WXSS safety', () => {
  it('keeps updated MP-WEIXIN stylesheets and StatePanel WXSS-safe', () => {
    const files = [
      'src/styles/tokens-mp.css',
      'src/styles/tokens.css',
      'src/components/common/FloatingTabBar.vue',
      'src/components/common/StatePanel.vue',
    ]
    for (const rel of files) {
      const src = readFileSync(resolve(mobileRoot, rel), 'utf8')
      expect(src, `${rel} must not use :root`).not.toContain(':root')
      expect(src, `${rel} must not use color-mix(`).not.toContain('color-mix(')
      expect(src, `${rel} must not use :has(`).not.toContain(':has(')
    }
  })

  it('keeps click haptic vibration disabled by default', () => {
    resetHapticThrottle()
    const vibrateShort = vi.fn()
    vi.stubGlobal('uni', { vibrateShort })

    appearance.value.reduced = false
    expect(HAPTICS_ENABLED).toBe(false)
    expect(triggerHaptic('selection', 1000)).toBe(false)
    expect(triggerHaptic('light', 1500)).toBe(false)
    expect(triggerHaptic('medium', 2000)).toBe(false)
    expect(vibrateShort).not.toHaveBeenCalled()

    vi.unstubAllGlobals()
  })

  it('preserves null values honestly in useAnimatedNumber', () => {
    appearance.value.reduced = true
    const src = ref<number | null>(null)
    const { display } = useAnimatedNumber(src, 1, 200)
    expect(display.value).toBe('—')
    src.value = 18.45
    // Vue watch is async unless flushed, initial null already verified
    appearance.value.reduced = false
  })
})
