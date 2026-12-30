import { expect, test } from 'vitest'
import { accents, computeThemeTokens, isValidHex, relativeLuminance } from '../src/services/theme'

function hexToRgb(hex: string): [number, number, number] {
  const clean = hex.slice(1)
  return [
    parseInt(clean.slice(0, 2), 16),
    parseInt(clean.slice(2, 4), 16),
    parseInt(clean.slice(4, 6), 16),
  ]
}

test('validates custom hex seeds strictly', () => {
  expect(isValidHex('#ff732c')).toBe(true)
  expect(isValidHex('#00BEBF')).toBe(true)
  expect(isValidHex('#123')).toBe(false)
  expect(isValidHex('ff732c')).toBe(false)
  expect(isValidHex('not-a-color')).toBe(false)
})

test('all 5 preset accents stay distinct and contrast-calibrated in light and dark mode', () => {
  const darkAccents = new Set<string>()
  const lightAccents = new Set<string>()

  for (const preset of accents) {
    const light = computeThemeTokens(preset.color, false)
    const dark = computeThemeTokens(preset.color, true)

    lightAccents.add(light['--a'])
    darkAccents.add(dark['--a'])

    // Dark-mode text accent must remain high-luminance and legible against dark paper
    expect(relativeLuminance(hexToRgb(dark['--a']))).toBeGreaterThanOrEqual(0.42)
    // Light-mode text accent must remain dark enough for legible text on white paper
    expect(relativeLuminance(hexToRgb(light['--a']))).toBeLessThanOrEqual(0.16)
    // Foreground on vivid fill must be explicitly chosen light or dark ink
    expect(['#101216', '#ffffff']).toContain(light['--on'])
    expect(['#101216', '#ffffff']).toContain(dark['--on'])
    // Legacy aliases must resolve directly to V7.1 calibrated values
    expect(dark['--tone-brand']).toBe(dark['--a'])
    expect(light['--tone-primary']).toBe(light['--vivid'])
  }

  expect(lightAccents.size).toBe(accents.length)
  expect(darkAccents.size).toBe(accents.length)
})

test('custom seed color generates valid pre-blended tokens without color-mix', () => {
  const tokens = computeThemeTokens('#00897b', true)
  expect(tokens['--seed']).toBe('#00897b')
  for (const val of Object.values(tokens)) {
    expect(val).not.toContain('color-mix(')
  }
  expect(isValidHex(tokens['--bg'])).toBe(true)
  expect(isValidHex(tokens['--paper'])).toBe(true)
  expect(isValidHex(tokens['--soft'])).toBe(true)
})

test('mileage hero tokens provide light warm gradient and dark adaptation', () => {
  const light = computeThemeTokens('#ff732c', false)
  const dark = computeThemeTokens('#ff732c', true)

  // Light mode must be airy warm white/orange with dark ink
  expect(relativeLuminance(hexToRgb(light['--mileage-hero-bg-start']))).toBeGreaterThan(0.85)
  expect(relativeLuminance(hexToRgb(light['--mileage-hero-bg-end']))).toBeGreaterThan(0.8)
  expect(relativeLuminance(hexToRgb(light['--mileage-hero-ink']))).toBeLessThan(0.05)

  // Dark mode must adapt independently with light ink
  expect(relativeLuminance(hexToRgb(dark['--mileage-hero-bg-start']))).toBeLessThan(0.05)
  expect(relativeLuminance(hexToRgb(dark['--mileage-hero-ink']))).toBeGreaterThan(0.85)

  // Teal bar + brand active contrast
  expect(light['--mileage-hero-bar']).toBe('#6ec5b8')
  expect(dark['--mileage-hero-bar']).toBe('#3b9e93')
  expect(light['--mileage-hero-bar-active']).toBe(light['--vivid'])
  expect(dark['--mileage-hero-bar-active']).toBe(dark['--vivid'])
})
