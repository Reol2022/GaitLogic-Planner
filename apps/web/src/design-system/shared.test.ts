import { describe, expect, it } from 'vitest'
import {
  ACCENT_PRESETS,
  computeThemeTokens,
  convertPace,
  formatClock,
  formatDurationSeconds,
  formatPaceSeconds,
  isValidHex,
  relativeLuminance,
  resolveTodayHeroMode,
  SseProbe,
} from '@gaitlogic/shared'

describe('@gaitlogic/shared theme engine', () => {
  it('generates distinct light and dark tokens with full accent calibration', () => {
    for (const preset of ACCENT_PRESETS) {
      const light = computeThemeTokens(preset.hex, false)
      const dark = computeThemeTokens(preset.hex, true)
      expect(light['--seed']).toBe(preset.hex)
      expect(dark['--seed']).toBe(preset.hex)
      expect(light['--bg']).not.toBe(dark['--bg'])
      expect(light['--a']).not.toBe('#ebedf0')
      expect(dark['--a']).not.toBe('#ebedf0')
      expect(light['--glass']).toContain('rgba(')
      expect(dark['--glass']).toContain('rgba(')
      expect(light['--z-E']).toBe('#10b981')
    }
  })

  it('validates custom hex strings and computes relative luminance', () => {
    expect(isValidHex('#00bebf')).toBe(true)
    expect(isValidHex('#12345')).toBe(false)
    expect(isValidHex('blue')).toBe(false)
    expect(relativeLuminance([0, 0, 0])).toBeCloseTo(0, 4)
    expect(relativeLuminance([255, 255, 255])).toBeCloseTo(1, 4)
  })
})

describe('@gaitlogic/shared domain helpers', () => {
  it('converts pace/time/distance/lap accurately', () => {
    const res = convertPace('pace', 10, 2400, 0, 0)
    expect(res?.pace).toBeCloseTo(240, 2)
    expect(res?.lap).toBeCloseTo(96, 2)
    expect(formatClock(2400)).toBe('40:00')
    expect(formatClock(5400, true)).toBe('01:30:00')
    expect(formatPaceSeconds(275)).toBe('4′35″')
    expect(formatDurationSeconds(3665)).toBe('1:01:05')
  })

  it('resolves Today hero modes honestly from onboarding status', () => {
    expect(resolveTodayHeroMode(null, false, false)).toBe('default')
    expect(
      resolveTodayHeroMode(
        {
          should_show_welcome: true,
          has_training_cycle: false,
          has_accepted_ai_plan: false,
          has_excel_import: false,
          lifecycle_stage: 'no_records_no_plan',
        },
        false,
        false,
      ),
    ).toBe('welcome')
  })

  it('parses chunked UTF-8 SSE frames without corrupting multibyte chars', () => {
    const probe = new SseProbe()
    const payload = new TextEncoder().encode('event: answer\ndata: {"content":"你好跑者"}\n\n')
    const part1 = payload.slice(0, 30).buffer
    const part2 = payload.slice(30).buffer
    const events = [...probe.push(part1), ...probe.push(part2)]
    expect(events).toEqual([{ type: 'answer', data: '{"content":"你好跑者"}' }])
  })
})
