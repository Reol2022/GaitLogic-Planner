import { computed, ref } from 'vue'
import { onShow } from '@dcloudio/uni-app'

export interface AccentPreset {
  key: string
  name: string
  shortName: string
  color: string
  ink: string
}

export const accents: AccentPreset[] = [
  { key: 'orange', name: '竞速橙', shortName: '橙色', color: '#ff732c', ink: '#b33d04' },
  { key: 'teal', name: '科技青', shortName: '青色', color: '#00bebf', ink: '#006d70' },
  { key: 'blue', name: '湖水蓝', shortName: '蓝色', color: '#3b82db', ink: '#175eaa' },
  { key: 'green', name: '松林绿', shortName: '绿色', color: '#438360', ink: '#276744' },
  { key: 'violet', name: '浆果紫', shortName: '紫色', color: '#9467b2', ink: '#704394' },
]

export const modes = [
  { key: 'light', name: '浅色' },
  { key: 'dark', name: '深色' },
  { key: 'auto', name: '跟随系统' },
] as const

export type ThemeMode = (typeof modes)[number]['key']

export interface AppearanceOptions {
  mode: ThemeMode
  accent: string
  customColor?: string
  reduced: boolean
}

const STORAGE_KEY = 'gaitlogic.unified.appearance.v71'
const HEX_RE = /^#[0-9a-fA-F]{6}$/

const defaults: AppearanceOptions = {
  mode: 'light',
  accent: 'orange',
  customColor: undefined,
  reduced: false,
}

export const appearance = ref<AppearanceOptions>({ ...defaults })
const systemDark = ref(false)
let restored = false
let themeTransitionTimer: ReturnType<typeof setTimeout> | null = null

export function isValidHex(value: unknown): value is string {
  return typeof value === 'string' && HEX_RE.test(value.trim())
}

function parseHex(hex: string): [number, number, number] {
  const clean = isValidHex(hex) ? hex.trim().slice(1) : 'ff732c'
  return [
    parseInt(clean.slice(0, 2), 16),
    parseInt(clean.slice(2, 4), 16),
    parseInt(clean.slice(4, 6), 16),
  ]
}

function toHex([r, g, b]: [number, number, number]): string {
  const clamp = (n: number) => Math.max(0, Math.min(255, Math.round(n)))
  return (
    '#' +
    clamp(r).toString(16).padStart(2, '0') +
    clamp(g).toString(16).padStart(2, '0') +
    clamp(b).toString(16).padStart(2, '0')
  )
}

function mixRgb(
  a: [number, number, number],
  b: [number, number, number],
  weightA: number,
): [number, number, number] {
  const w = Math.max(0, Math.min(1, weightA))
  return [
    a[0] * w + b[0] * (1 - w),
    a[1] * w + b[1] * (1 - w),
    a[2] * w + b[2] * (1 - w),
  ]
}

function rgba([r, g, b]: [number, number, number], alpha: number): string {
  return `rgba(${Math.round(r)}, ${Math.round(g)}, ${Math.round(b)}, ${alpha})`
}

export function relativeLuminance([r, g, b]: [number, number, number]): number {
  const channel = (x: number) => {
    const s = x / 255
    return s <= 0.03928 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4)
  }
  return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)
}

function adjustLuminance(
  rgb: [number, number, number],
  lo: number,
  hi: number,
): [number, number, number] {
  let c: [number, number, number] = [rgb[0], rgb[1], rgb[2]]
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

export function activeSeedHex(opts: AppearanceOptions = appearance.value): string {
  if (opts.accent === 'custom' && isValidHex(opts.customColor)) {
    return opts.customColor.trim().toLowerCase()
  }
  const preset = accents.find((item) => item.key === opts.accent) || accents[0]
  return preset.color
}

export function computeThemeTokens(seedHex: string, dark: boolean): Record<string, string> {
  const seed = parseHex(seedHex)
  const seedNorm = toHex(seed)

  // Luminance-calibrated accent tokens matching V7.1 spec
  const aRgb = dark ? adjustLuminance(seed, 0.44, 0.84) : adjustLuminance(seed, 0.04, 0.14)
  const vividRgb = dark ? adjustLuminance(seed, 0.34, 0.72) : adjustLuminance(seed, 0.20, 0.35)
  const onColor = relativeLuminance(vividRgb) > 0.22 ? '#101216' : '#ffffff'
  const numLgRgb = dark ? vividRgb : mixRgb(vividRgb, [18, 19, 22], 0.86)

  const baseBg: [number, number, number] = dark ? [12, 14, 19] : [243, 245, 248]
  const basePaper: [number, number, number] = dark ? [22, 26, 33] : [255, 255, 255]
  const baseInk: [number, number, number] = dark ? [244, 246, 249] : [20, 25, 33]

  const bg = mixRgb(seed, baseBg, dark ? 0.014 : 0.022)
  const paper = dark ? mixRgb(seed, basePaper, 0.022) : basePaper
  const ink = baseInk

  const mut = mixRgb(ink, paper, dark ? 0.68 : 0.64)
  const dim = mixRgb(ink, paper, dark ? 0.50 : 0.48)
  const wash = mixRgb(ink, paper, dark ? 0.08 : 0.048)
  const tint = mixRgb(aRgb, paper, dark ? 0.18 : 0.095)
  const soft = mixRgb(vividRgb, paper, dark ? 0.17 : 0.09)
  const mid = mixRgb(aRgb, paper, dark ? 0.40 : 0.34)
  const heroBg = mixRgb(seed, dark ? [32, 36, 43] : [35, 38, 40], 0.085)
  const heroAccent = mixRgb(seed, [255, 255, 255], dark ? 0.62 : 0.58)
  const heroBar = mixRgb(heroAccent, heroBg, 0.38)
  const heroMuted: [number, number, number] = [196, 200, 202]
  const heroInk: [number, number, number] = [248, 248, 245]
  // Rolling mileage hero card (light warm gradient in light mode, adapted slate in dark mode)
  const mileageBgStart = dark ? toHex(mixRgb(seed, [32, 36, 44], 0.03)) : '#fffcf8'
  const mileageBgEnd = dark ? toHex(mixRgb(seed, [38, 34, 30], 0.07)) : toHex(mixRgb(seed, [255, 244, 232], 0.14))
  const mileageBorder = dark ? 'rgba(255, 255, 255, 0.10)' : rgba(vividRgb, 0.18)
  const mileageInk = dark ? '#f4f6f9' : '#1f242c'
  const mileageMuted = dark ? '#b2b9c4' : '#635b55'
  const mileageBar = dark ? '#3b9e93' : '#6ec5b8'
  const mileageBarActive = vividRgb
  const mileageGrid = dark ? 'rgba(255, 255, 255, 0.12)' : 'rgba(31, 36, 44, 0.10)'
  const mileageSegBg = dark ? 'rgba(255, 255, 255, 0.09)' : 'rgba(31, 36, 44, 0.06)'
  const mileageBadgeBg = dark ? rgba(vividRgb, 0.18) : rgba(vividRgb, 0.12)
  const fieldLine = mixRgb(ink, paper, dark ? 0.22 : 0.16)
  const rule = rgba(ink, dark ? 0.11 : 0.085)
  const edge = dark ? 'rgba(255, 255, 255, 0.09)' : 'rgba(20, 30, 45, 0.075)'
  const hi = dark ? 'rgba(255, 255, 255, 0.22)' : 'rgba(255, 255, 255, 0.92)'
  const glass = dark ? 'rgba(22, 26, 34, 0.68)' : 'rgba(255, 255, 255, 0.70)'
  const sheet = dark ? 'rgba(20, 24, 31, 0.84)' : 'rgba(255, 255, 255, 0.86)'
  const glassHiA = dark ? 'rgba(255, 255, 255, 0.11)' : 'rgba(255, 255, 255, 0.36)'
  const glassHiB = dark ? 'rgba(255, 255, 255, 0.05)' : 'rgba(255, 255, 255, 0.16)'
  const vividGlow = rgba(vividRgb, dark ? 0.30 : 0.24)
  const pillGlass = rgba(vividRgb, dark ? 0.24 : 0.16)
  const bg74 = rgba(bg, 0.74)
  const bg52 = rgba(bg, 0.52)
  const bg78 = rgba(bg, 0.78)
  const orbA = dark ? '0.18' : '0.15'
  const orbB = dark ? '0.12' : '0.10'
  const sh = dark ? '0 8px 24px rgba(0, 0, 0, 0.28)' : '0 4px 18px rgba(15, 26, 42, 0.048)'
  const glow = rgba(vividRgb, dark ? 0.20 : 0.16)
  const orbBColor = rgba(mixRgb(aRgb, vividRgb, 0.72), dark ? 0.14 : 0.11)
  const cardTint = mixRgb(vividRgb, paper, dark ? 0.065 : 0.032)

  const ok = dark ? '#2dd4bf' : '#0d9488'
  const okBg = dark ? '#11302c' : '#ecfdf5'
  const warn = dark ? '#fbbf24' : '#b45309'
  const warnLine = dark ? '#f59e0b' : '#d97706'
  const warnBg = dark ? '#342815' : '#fffbeb'
  const err = dark ? '#fb7185' : '#dc2626'
  const errBg = dark ? '#381e24' : '#fef2f2'
  const info = dark ? '#60a5fa' : '#2563eb'
  const backdrop = dark ? 'rgba(0, 0, 0, 0.62)' : 'rgba(15, 23, 42, 0.38)'

  const aHex = toHex(aRgb)
  const vividHex = toHex(vividRgb)
  const bgHex = toHex(bg)
  const paperHex = toHex(paper)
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
    // V7.1 primary semantic tokens
    '--seed': seedNorm,
    '--a': aHex,
    '--vivid': vividHex,
    '--icon-accent': dark ? aHex : vividHex,
    '--on': onColor,
    '--num-lg-ink': toHex(numLgRgb),
    '--bg': bgHex,
    '--paper': paperHex,
    '--ink': inkHex,
    '--mut': mutHex,
    '--dim': dimHex,
    '--rule': rule,
    '--edge': edge,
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
    '--wash': washHex,
    '--tint': tintHex,
    '--soft': softHex,
    '--mid': midHex,
    '--card-tint': toHex(cardTint),
    '--gl-orange': vividHex,
    '--gl-coffee': heroBgHex,
    '--gl-tint': toHex(cardTint),
    '--gl-glow': glow,
    '--gl-orb-b': orbBColor,
    '--gl-shadow': sh,
    '--sh': sh,
    '--hero-bg': heroBgHex,
    '--hero-ink': toHex(heroInk),
    '--hero-muted': toHex(heroMuted),
    '--hero-accent': heroAccentHex,
    '--hero-bar': heroBarHex,
    '--hero-rule': 'rgba(255, 255, 255, 0.14)',
    '--mileage-hero-bg-start': mileageBgStart,
    '--mileage-hero-bg-end': mileageBgEnd,
    '--mileage-hero-border': mileageBorder,
    '--mileage-hero-ink': mileageInk,
    '--mileage-hero-muted': mileageMuted,
    '--mileage-hero-bar': mileageBar,
    '--mileage-hero-bar-active': toHex(mileageBarActive),
    '--mileage-hero-grid': mileageGrid,
    '--mileage-hero-seg-bg': mileageSegBg,
    '--mileage-hero-badge-bg': mileageBadgeBg,
    '--ok': ok,
    '--warn': warn,
    '--err': err,
    '--info': info,

    // Legacy --tone-* compatibility aliases (mapped directly to V7.1 tokens)
    '--tone-brand': aHex,
    '--tone-brand-strong': dark ? toHex(mixRgb(aRgb, [255, 255, 255], 0.8)) : toHex(mixRgb(aRgb, [0, 0, 0], 0.85)),
    '--tone-primary': vividHex,
    '--tone-primary-ink': aHex,
    '--tone-primary-soft': softHex,
    '--tone-on-primary': onColor,
    '--tone-plan': vividHex,
    '--tone-canvas': bgHex,
    '--tone-surface': paperHex,
    '--tone-soft': washHex,
    '--tone-control': washHex,
    '--tone-blue-soft': tintHex,
    '--tone-line': rule,
    '--tone-field-line': fieldLineHex,
    '--tone-text': inkHex,
    '--tone-text-secondary': mutHex,
    '--tone-muted': dimHex,
    '--tone-accent': aHex,
    '--tone-metric': inkHex,
    '--tone-hero': heroBgHex,
    '--tone-success': ok,
    '--tone-success-bg': okBg,
    '--tone-warning': warn,
    '--tone-warning-bg': warnBg,
    '--tone-warning-line': warnLine,
    '--tone-error': err,
    '--tone-danger-bg': errBg,
    '--tone-purple-bg': tintHex,
    '--tone-purple': aHex,
    '--tone-tab-track': washHex,
    '--tone-active': paperHex,
    '--tone-picker': dark ? toHex(mixRgb(ink, paper, 0.06)) : '#fafafa',
    '--tone-day-selected': softHex,
    '--tone-activity': ok,
    '--tone-backdrop': backdrop,
    '--tone-zone-easy': dark ? '#34d399' : '#059669',
    '--tone-zone-threshold': dark ? '#fbbf24' : '#d97706',
    '--tone-zone-interval': dark ? '#fb7185' : '#e11d48',
    '--tone-zone-long': dark ? '#60a5fa' : '#2563eb',
  }
}

export const darkTheme = computed(() =>
  appearance.value.mode === 'auto' ? systemDark.value : appearance.value.mode === 'dark',
)

export const activeSeed = computed(() => activeSeedHex(appearance.value))

export const themeTokens = computed(() => computeThemeTokens(activeSeed.value, darkTheme.value))

export const themeStyle = computed<Record<string, string>>(() => themeTokens.value)

export const activeAccentHex = computed(() => themeTokens.value['--vivid'])
export const activeAccentInkHex = computed(() => themeTokens.value['--a'])

export const themeClass = computed(() =>
  [
    darkTheme.value ? 'theme-dark' : 'theme-light',
    'accent-' + appearance.value.accent,
    appearance.value.reduced ? 'reduced-motion' : '',
  ]
    .filter(Boolean)
    .join(' '),
)

function syncDocumentTheme(animate = false): void {
  // #ifdef H5
  if (typeof document === 'undefined') return
  const root = document.documentElement
  const dark = darkTheme.value
  const tokens = themeTokens.value
  if (animate && !appearance.value.reduced) {
    root.classList.add('theme-transitioning')
    if (themeTransitionTimer) clearTimeout(themeTransitionTimer)
    themeTransitionTimer = setTimeout(() => {
      root.classList.remove('theme-transitioning')
      themeTransitionTimer = null
    }, 280)
  }
  root.classList.toggle('theme-dark', dark)
  root.classList.toggle('theme-light', !dark)
  root.classList.toggle('reduced-motion', appearance.value.reduced)
  root.style.colorScheme = dark ? 'dark' : 'light'
  for (const [prop, val] of Object.entries(tokens)) {
    root.style.setProperty(prop, val)
  }
  if (document.body) {
    document.body.classList.toggle('theme-dark', dark)
    document.body.classList.toggle('theme-light', !dark)
    document.body.style.backgroundColor = tokens['--bg']
    document.body.style.color = tokens['--ink']
    for (const [prop, val] of Object.entries(tokens)) {
      document.body.style.setProperty(prop, val)
    }
  }
  // #endif
}

function systemChange(dark: boolean): void {
  systemDark.value = dark
  syncDocumentTheme()
  if (appearance.value.mode === 'auto') syncChrome(true)
}

function restore(): void {
  if (restored || typeof uni === 'undefined') return
  restored = true
  try {
    const saved = uni.getStorageSync(STORAGE_KEY) as Partial<AppearanceOptions> | undefined
    const previous = uni.getStorageSync('gaitlogic.mobile.appearance.v1')
    const validCustom = isValidHex(saved?.customColor) ? saved!.customColor!.trim().toLowerCase() : undefined
    const savedAccent =
      saved?.accent === 'custom' && validCustom
        ? 'custom'
        : accents.find((c) => c.key === saved?.accent)?.key || defaults.accent
    appearance.value = {
      mode: modes.find((m) => m.key === saved?.mode)?.key || (previous === 'dark' ? 'dark' : 'light'),
      accent: savedAccent,
      customColor: validCustom,
      reduced: saved?.reduced === true,
    }
  } catch {
    /* Keep default appearance when storage is unavailable. */
  }
  // #ifdef H5
  if (typeof window !== 'undefined' && window.matchMedia) {
    const media = window.matchMedia('(prefers-color-scheme: dark)')
    systemDark.value = media.matches
    media.addEventListener?.('change', (event) => systemChange(event.matches))
  }
  // #endif
  // #ifdef MP-WEIXIN
  try {
    systemDark.value = uni.getSystemInfoSync().theme === 'dark'
    uni.onThemeChange?.((event) => systemChange(event.theme === 'dark'))
  } catch {
    /* Ignore system theme fallback failure. */
  }
  // #endif
  syncDocumentTheme()
}

function swallow(result: unknown): void {
  if (result && typeof (result as Promise<unknown>).catch === 'function') {
    ;(result as Promise<unknown>).catch(() => {})
  }
}

function syncChrome(tab: boolean, animate = false): void {
  syncDocumentTheme(animate)
  const dark = darkTheme.value
  const tokens = themeTokens.value
  // #ifdef MP-WEIXIN
  try {
    swallow(
      uni.setNavigationBarColor?.({
        frontColor: dark ? '#ffffff' : '#000000',
        backgroundColor: tokens['--bg'],
        ...(animate && !appearance.value.reduced
          ? { animation: { duration: 220, timingFunc: 'easeInOut' } }
          : {}),
        fail: () => {},
      }),
    )
  } catch { /* ignore unsupported bar color */ }
  // #endif
  if (tab) {
    // #ifdef MP-WEIXIN
    try {
      swallow(uni.hideTabBar?.({ animation: false, fail: () => {} }))
    } catch { /* ignore unsupported hideTabBar */ }
    // #endif
    // #ifdef H5
    try {
      swallow(
        uni.setTabBarStyle?.({
          color: tokens['--dim'],
          selectedColor: tokens['--a'],
          backgroundColor: tokens['--paper'],
          borderStyle: dark ? 'black' : 'white',
          fail: () => {},
        }),
      )
    } catch { /* ignore non-tab route rejection on H5 */ }
    // #endif
  }
}

export function initTheme(): void {
  restore()
  syncDocumentTheme()
}

export function useTheme(tab = false) {
  restore()
  onShow(() => syncChrome(tab))
  return themeClass
}

export function updateAppearance(change: Partial<AppearanceOptions>, tab = false): boolean {
  const nextCustom =
    change.customColor !== undefined
      ? isValidHex(change.customColor)
        ? change.customColor.trim().toLowerCase()
        : undefined
      : appearance.value.customColor
  const next: AppearanceOptions = {
    mode: modes.find((m) => m.key === (change.mode ?? appearance.value.mode))?.key ?? appearance.value.mode,
    accent: change.accent ?? appearance.value.accent,
    customColor: nextCustom,
    reduced: change.reduced ?? appearance.value.reduced,
  }
  if (next.accent === 'custom' && !isValidHex(next.customColor)) {
    next.accent = 'orange'
  }
  try {
    uni.setStorageSync(STORAGE_KEY, next)
  } catch {
    return false
  }
  appearance.value = next
  syncChrome(tab, true)
  return true
}
