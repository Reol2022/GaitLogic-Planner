import { describe, expect, it } from 'vitest'
import { formatSecondsToInput, parseFlexibleDuration } from './durationFormat'

describe('parseFlexibleDuration', () => {
  it('parses standard HH:mm:ss and mm:ss formats', () => {
    expect(parseFlexibleDuration('01:45:30')).toEqual({
      seconds: 6330,
      normalized: '01:45:30',
      label: '1 小时 45 分 30 秒',
      error: '',
    })
    expect(parseFlexibleDuration('32:02')).toEqual({
      seconds: 1922,
      normalized: '00:32:02',
      label: '32 分 02 秒',
      error: '',
    })
    expect(parseFlexibleDuration('1:5:3')).toEqual({
      seconds: 3903,
      normalized: '01:05:03',
      label: '1 小时 05 分 03 秒',
      error: '',
    })
  })

  it('accepts full-width colon, apostrophe, dot, Chinese, and shorthand', () => {
    expect(parseFlexibleDuration('32：02').seconds).toBe(1922)
    expect(parseFlexibleDuration("32'02\"").seconds).toBe(1922)
    expect(parseFlexibleDuration('32.02').seconds).toBe(1922)
    expect(parseFlexibleDuration('1小时45分30秒').seconds).toBe(6330)
    expect(parseFlexibleDuration('32分02秒').seconds).toBe(1922)
    expect(parseFlexibleDuration('45分').seconds).toBe(2700)
    expect(parseFlexibleDuration('1h45m').seconds).toBe(6300)
    expect(parseFlexibleDuration('45m').seconds).toBe(2700)
    expect(parseFlexibleDuration('32m02s').seconds).toBe(1922)
  })

  it('accepts compact digits and plain integer minutes', () => {
    expect(parseFlexibleDuration('3202').normalized).toBe('00:32:02')
    expect(parseFlexibleDuration('014530').normalized).toBe('01:45:30')
    expect(parseFlexibleDuration('45').seconds).toBe(2700)
  })

  it('returns clear errors on invalid values instead of silent null', () => {
    expect(parseFlexibleDuration('-10:00').error).toBeTruthy()
    expect(parseFlexibleDuration('32:75').error).toBeTruthy()
    expect(parseFlexibleDuration('abc').error).toBeTruthy()
    expect(parseFlexibleDuration('25:00:00').error).toBeTruthy()
    expect(parseFlexibleDuration('')).toEqual({ seconds: null, normalized: '', label: '', error: '' })
  })

  it('formats seconds back into concise user-friendly text', () => {
    expect(formatSecondsToInput(1922)).toBe('32:02')
    expect(formatSecondsToInput(6330)).toBe('1:45:30')
    expect(formatSecondsToInput(null)).toBe('')
    expect(formatSecondsToInput(0)).toBe('')
  })
})
