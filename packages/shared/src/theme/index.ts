/**
 * GaitLogic V7.1 Dynamic Theme Engine (Platform-agnostic TypeScript)
 * Luminance-calibrated seed palettes with full light/dark parity,
 * glass material tokens, ambient glow tokens, and 7-zone VDOT colors.
 */

export interface AccentPreset {
  key: 'orange' | 'teal' | 'blue' | 'green' | 'violet'
  name: string
  shortName: string
  hex: string
}

export const ACCENT_PRESETS: readonly AccentPreset[] = [
  { key: 'orange', name: '竞速橙', shortName: '橙色', hex: '#ff732c' },
  { key: 'teal', name: '科技青', shortName: '青色', hex: '#00bebf' },
  { key: 'blue', name: '湖水蓝', shortName: '蓝色', hex: '#3b82db' },
  { key: 'green', name: '松林绿', shortName: '绿色', hex: '#438360' },
  { key: 'violet', name: '浆果紫', shortName: '紫色', hex: '#9467b2' },
] as const

export type ThemeMode = 'light' | 'dark' | 'auto'
export type GlassTier = 'frosted' | 'liquid' | 'liquid-refract'

export const THEME_MODES: readonly { key: ThemeMode; label: string }[] = [
  { key: 'light', label: '浅色' },
  { key: 'dark', label: '深色' },
  { key: 'auto', label: '跟随系统' },
] as const

export const GLASS_TIERS: readonly { key: GlassTier; label: string; description: string }[] = [
  { key: 'frosted', label: '基础毛玻璃', description: '实时模糊 + 半透明边缘高光' },
  { key: 'liquid', label: '液态玻璃', description: '多层镜面高光 + 动态饱和度 + 交互光晕' },
  { key: 'liquid-refract', label: '光学折射', description: '液态玻璃 + SVG 微量折射边缘滤镜' },
] as const

export const INTENSITY_ZONES = {
  REC: '#38bdf8',
  E: '#10b981',
  M: '#3b82db',
  T1: '#f59e0b',
  T2: '#f97316',
  I: '#e11d48',
  R: '#8b5cf6',
} as const

export interface ThemePreference {
  mode: ThemeMode
  accent: AccentPreset['key'] | 'custom'
  customHex?: string
  glassTier: GlassTier
  reducedMotion: boolean
}

export const DEFAULT_THEME_PREFERENCE: ThemePreference = {
  mode: 'light',
  accent: 'orange',
  customHex: undefined,
  glassTier: 'liquid',
  reducedMotion: false,
}

const HEX_RE = /^#[0-9a-fA-F]{6}$/

export function isValidHex(value: unknown): value is string {
  return typeof value === 'string' && HEX_RE.test(value.trim())
}

export function resolveSeedHex(pref: Pick<ThemePreference, 'accent' | 'customHex'>): string {
  if (pref.accent === 'custom' && isValidHex(pref.customHex)) {
    return pref.customHex.trim().toLowerCase()
  }
  return ACCENT_PRESETS.find((item) => item.key === pref.accent)?.hex ?? ACCENT_PRESETS[0].hex
}

type RgbTuple = [number, number, number]

function parseHex(hex: string): RgbTuple {
  const clean = isValidHex(hex) ? hex.trim().slice(1) : 'ff732c'
  return [
    parseInt(clean.slice(0, 2), 16),
    parseInt(clean.slice(2, 4), 16),
    parseInt(clean.slice(4, 6), 16),
  ]
}

function toHex([r, g, b]: RgbTuple): string {
  const clamp = (n: number) => Math.max(0, Math.min(255, Math.round(n)))
  return (
    '#' +
    clamp(r).toString(16).padStart(2, '0') +
    clamp(g).toString(16).padStart(2, '0') +
    clamp(b).toString(16).padStart(2, '0')
  )
}

function mixRgb(a: RgbTuple, b: RgbTuple, weightA: number): RgbTuple {
  const w = Math.max(0, Math.min(1, weightA))
  return [
    a[0] * w + b[0] * (1 - w),
    a[1] * w + b[1] * (1 - w),
    a[2] * w + b[2] * (1 - w),
  ]
}

function rgba([r, g, b]: RgbTuple, alpha: number): string {
  return `rgba(${Math.round(r)}, ${Math.round(g)}, ${Math.round(b)}, ${alpha})`
}

export function relativeLuminance([r, g, b]: RgbTuple): number {
  const channel = (x: number) => {
    const s = x / 255
    return s <= 0.03928 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4)
  }
  return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)
}

function adjustLuminance(rgb: RgbTuple, lo: number, hi: number): RgbTuple {
  let c: RgbTuple = [rgb[0], rgb[1], rgb[2]]
  for (let n = 0; n < 80; n++) {
    const l = relativeLuminance(c)
    if (l >= lo && l <= hi) break
    if (l < lo) {
      c = [
        c[0] + (255 - c[0]) * 0.05,
        c[1] + (255 - c[1]) * 0.05,
        c[2] + (255 - c[2]) * 0.05,
      ]
    } else {
      c = [c[0] * 0.945, c[1] * 0.945, c[2] * 0.945]
    }
  }
  return c
}

/**
 * Computes the complete V7.1 Design Token map plus backward-compatible --gl-* aliases
 * so legacy views automatically stay cohesive in both light and dark modes.
 */
export function computeThemeTokens(seedHex: string, dark: boolean): Record<string, string> {
  const seed = parseHex(seedHex)
  const seedNorm = toHex(seed)

  // Luminance-calibrated accent tokens matching V7.1 prototypes
  const aRgb = dark ? adjustLuminance(seed, 0.44, 0.84) : adjustLuminance(seed, 0.04, 0.14)
  const vividRgb = dark ? adjustLuminance(seed, 0.34, 0.72) : adjustLuminance(seed, 0.2, 0.35)
  const onColor = relativeLuminance(vividRgb) > 0.22 ? '#101216' : '#ffffff'
  const numLgRgb = dark ? vividRgb : mixRgb(vividRgb, [18, 19, 22], 0.86)

  const baseBg: RgbTuple = dark ? [12, 14, 19] : [243, 246, 249]
  const basePaper: RgbTuple = dark ? [22, 26, 33] : [255, 255, 255]
  const baseInk: RgbTuple = dark ? [244, 246, 249] : [20, 25, 33]

  const bg = mixRgb(seed, baseBg, dark ? 0.015 : 0.025)
  const paper = dark ? mixRgb(seed, basePaper, 0.02) : basePaper
  const subtle = mixRgb(baseInk, paper, dark ? 0.04 : 0.025)
  const ink = baseInk

  const mut = mixRgb(ink, paper, dark ? 0.68 : 0.63)
  const dim = mixRgb(ink, paper, dark ? 0.5 : 0.47)
  const wash = mixRgb(ink, paper, dark ? 0.085 : 0.05)
  const tint = mixRgb(aRgb, paper, dark ? 0.18 : 0.1)
  const soft = mixRgb(vividRgb, paper, dark ? 0.17 : 0.095)
  const mid = mixRgb(aRgb, paper, dark ? 0.42 : 0.35)
  const cardTint = mixRgb(vividRgb, paper, dark ? 0.065 : 0.035)
  const fieldLine = mixRgb(ink, paper, dark ? 0.22 : 0.15)

  const heroBg = mixRgb(seed, dark ? [32, 36, 43] : [35, 38, 40], 0.085)
  const heroAccent = mixRgb(seed, [255, 255, 255], dark ? 0.64 : 0.6)
  const heroBar = mixRgb(heroAccent, heroBg, 0.38)
  const mileageBgStart = dark ? toHex(mixRgb(seed, [32, 36, 44], 0.03)) : '#fffcf8'
  const mileageBgEnd = dark ? toHex(mixRgb(seed, [38, 34, 30], 0.07)) : toHex(mixRgb(seed, [255, 244, 232], 0.14))
  const mileageBorder = dark ? 'rgba(255, 255, 255, 0.10)' : rgba(vividRgb, 0.18)
  const mileageInk = dark ? '#f4f6f9' : '#1f242c'
  const mileageMuted = dark ? '#b2b9c4' : '#635b55'
  const mileageBar = dark ? '#3b9e93' : '#6ec5b8'
  const mileageGrid = dark ? 'rgba(255, 255, 255, 0.12)' : 'rgba(31, 36, 44, 0.10)'
  const mileageSegBg = dark ? 'rgba(255, 255, 255, 0.09)' : 'rgba(31, 36, 44, 0.06)'
  const mileageBadgeBg = dark ? rgba(vividRgb, 0.18) : rgba(vividRgb, 0.12)

  const rule = rgba(ink, dark ? 0.105 : 0.09)
  const edge = dark ? 'rgba(255, 255, 255, 0.095)' : 'rgba(20, 30, 45, 0.08)'
  const hi = dark ? 'rgba(255, 255, 255, 0.22)' : 'rgba(255, 255, 255, 0.92)'
  const glass = dark ? 'rgba(22, 26, 34, 0.66)' : 'rgba(255, 255, 255, 0.68)'
  const sheet = dark ? 'rgba(20, 24, 31, 0.84)' : 'rgba(255, 255, 255, 0.86)'
  const glassHiA = dark ? 'rgba(255, 255, 255, 0.13)' : 'rgba(255, 255, 255, 0.42)'
  const glassHiB = dark ? 'rgba(255, 255, 255, 0.06)' : 'rgba(255, 255, 255, 0.18)'
  const vividGlow = rgba(vividRgb, dark ? 0.32 : 0.25)
  const pillGlass = rgba(vividRgb, dark ? 0.24 : 0.16)
  const bg74 = rgba(bg, 0.74)
  const bg52 = rgba(bg, 0.52)
  const bg78 = rgba(bg, 0.78)
  const orbA = dark ? '0.18' : '0.15'
  const orbB = dark ? '0.12' : '0.10'
  const sh = dark ? '0 8px 26px rgba(0, 0, 0, 0.30)' : '0 4px 18px rgba(15, 26, 42, 0.052)'
  const shPop = dark ? '0 20px 56px rgba(0, 0, 0, 0.46)' : '0 16px 44px rgba(15, 23, 42, 0.14)'

  const ok = dark ? '#2dd4bf' : '#0d9488'
  const okBg = dark ? 'rgba(45, 212, 191, 0.14)' : 'rgba(13, 148, 136, 0.11)'
  const warn = dark ? '#fbbf24' : '#b45309'
  const warnBg = dark ? 'rgba(251, 191, 36, 0.14)' : 'rgba(217, 119, 6, 0.11)'
  const warnBorder = dark ? 'rgba(251, 191, 36, 0.34)' : 'rgba(217, 119, 6, 0.30)'
  const err = dark ? '#fb7185' : '#e11d48'
  const errBg = dark ? 'rgba(251, 113, 133, 0.14)' : 'rgba(225, 29, 72, 0.10)'
  const info = dark ? '#60a5fa' : '#2563eb'
  const infoBg = dark ? 'rgba(96, 165, 250, 0.14)' : 'rgba(37, 99, 235, 0.10)'
  const backdrop = dark ? 'rgba(4, 6, 10, 0.58)' : 'rgba(10, 16, 26, 0.38)'

  const aHex = toHex(aRgb)
  const vividHex = toHex(vividRgb)
  const bgHex = toHex(bg)
  const paperHex = toHex(paper)
  const subtleHex = toHex(subtle)
  const inkHex = toHex(ink)
  const mutHex = toHex(mut)
  const dimHex = toHex(dim)
  const washHex = toHex(wash)
  const tintHex = toHex(tint)
  const softHex = toHex(soft)
  const midHex = toHex(mid)
  const heroBgHex = toHex(heroBg)
  const heroAccentHex = toHex(heroAccent)
  const heroBarHex = toHex(heroBar)
  const fieldLineHex = toHex(fieldLine)

  return {
    // Core V7.1 Design Tokens
    '--seed': seedNorm,
    '--a': aHex,
    '--vivid': vividHex,
    '--icon-accent': dark ? aHex : vividHex,
    '--on': onColor,
    '--num-lg-ink': toHex(numLgRgb),
    '--bg': bgHex,
    '--paper': paperHex,
    '--subtle': subtleHex,
    '--ink': inkHex,
    '--mut': mutHex,
    '--dim': dimHex,
    '--wash': washHex,
    '--tint': tintHex,
    '--soft': softHex,
    '--mid': midHex,
    '--card-tint': toHex(cardTint),
    '--rule': rule,
    '--edge': edge,
    '--field-line': fieldLineHex,
    '--hi': hi,
    '--glass': glass,
    '--sheet': sheet,
    '--glass-hi-a': glassHiA,
    '--glass-hi-b': glassHiB,
    '--vivid-glow': vividGlow,
    '--pill-glass': pillGlass,
    '--bg-74': bg74,
    '--bg-52': bg52,
    '--bg-78': bg78,
    '--orb-a': orbA,
    '--orb-b': orbB,
    '--sh': sh,
    '--sh-pop': shPop,
    '--backdrop': backdrop,

    // Dark Hero surface (Training Progress / Profile Cycle Card)
    '--hero-bg': heroBgHex,
    '--hero-ink': '#f8f8f5',
    '--hero-muted': '#c4c8ca',
    '--hero-accent': heroAccentHex,
    '--hero-bar': heroBarHex,
    '--hero-rule': 'rgba(255, 255, 255, 0.15)',
    '--mileage-hero-bg-start': mileageBgStart,
    '--mileage-hero-bg-end': mileageBgEnd,
    '--mileage-hero-border': mileageBorder,
    '--mileage-hero-ink': mileageInk,
    '--mileage-hero-muted': mileageMuted,
    '--mileage-hero-bar': mileageBar,
    '--mileage-hero-bar-active': vividHex,
    '--mileage-hero-grid': mileageGrid,
    '--mileage-hero-seg-bg': mileageSegBg,
    '--mileage-hero-badge-bg': mileageBadgeBg,

    // Training Status Semantics
    '--ok': ok,
    '--ok-bg': okBg,
    '--warn': warn,
    '--warn-bg': warnBg,
    '--warn-border': warnBorder,
    '--err': err,
    '--err-bg': errBg,
    '--info': info,
    '--info-bg': infoBg,

    // 7-Zone VDOT Intensity Palette
    '--z-REC': INTENSITY_ZONES.REC,
    '--z-E': INTENSITY_ZONES.E,
    '--z-M': INTENSITY_ZONES.M,
    '--z-T1': INTENSITY_ZONES.T1,
    '--z-T2': INTENSITY_ZONES.T2,
    '--z-I': INTENSITY_ZONES.I,
    '--z-R': INTENSITY_ZONES.R,

    // Backward-compatible legacy --gl-* aliases (so unmigrated pages harmonize seamlessly)
    '--gl-brand': vividHex,
    '--gl-brand-strong': aHex,
    '--gl-brand-deep': dark ? '#f8fafc' : toHex(mixRgb(aRgb, [0, 0, 0], 0.85)),
    '--gl-brand-soft': softHex,
    '--gl-brand-border': midHex,
    '--gl-primary': ok,
    '--gl-primary-soft': okBg,
    '--gl-accent': warn,
    '--gl-accent-soft': warnBg,
    '--gl-bg-canvas': bgHex,
    '--gl-bg-surface': paperHex,
    '--gl-bg-subtle': subtleHex,
    '--gl-bg-muted': washHex,
    '--gl-bg-control': washHex,
    '--gl-bg-hover': washHex,
    '--gl-text-primary': inkHex,
    '--gl-text-secondary': mutHex,
    '--gl-text-muted': mutHex,
    '--gl-text-faint': dimHex,
    '--gl-border': edge,
    '--gl-border-subtle': rule,
    '--gl-border-strong': fieldLineHex,
    '--gl-border-focus': vividHex,
    '--gl-success': ok,
    '--gl-success-text': ok,
    '--gl-success-bg': okBg,
    '--gl-warning': warn,
    '--gl-warning-text': warn,
    '--gl-warning-bg': warnBg,
    '--gl-warning-border': warnBorder,
    '--gl-danger': err,
    '--gl-danger-text': err,
    '--gl-danger-bg': errBg,
    '--gl-info': info,
    '--gl-info-text': info,
    '--gl-info-bg': infoBg,
    '--gl-shadow-xs': sh,
    '--gl-shadow-sm': sh,
    '--gl-shadow-pop': shPop,
  }
}
