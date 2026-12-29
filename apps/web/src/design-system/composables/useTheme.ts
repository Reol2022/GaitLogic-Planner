import { computed, ref } from 'vue'
import {
  ACCENT_PRESETS,
  DEFAULT_THEME_PREFERENCE,
  GLASS_TIERS,
  THEME_MODES,
  computeThemeTokens,
  isValidHex,
  resolveSeedHex,
  type GlassTier,
  type ThemeMode,
  type ThemePreference,
} from '@gaitlogic/shared'

const STORAGE_KEY = 'gaitlogic.web.appearance.v71'

const preference = ref<ThemePreference>({ ...DEFAULT_THEME_PREFERENCE })
const systemDark = ref(false)
export const lowPerfMode = ref(false)
let initialized = false
let transitionTimer: number | undefined

function detectLowPerfDevice(): boolean {
  if (typeof window === 'undefined' || typeof navigator === 'undefined') return false
  try {
    const conn = (navigator as Navigator & { connection?: { saveData?: boolean } }).connection
    if (conn?.saveData) return true
    if (window.matchMedia?.('(prefers-reduced-transparency: reduce)').matches) return true
    const cores = navigator.hardwareConcurrency
    if (typeof cores === 'number' && cores > 0 && cores <= 4) return true
  } catch {
    /* ignore unsupported browser APIs */
  }
  return false
}

function loadPreference(): ThemePreference {
  if (typeof window === 'undefined' || !window.localStorage) return { ...DEFAULT_THEME_PREFERENCE }
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY)
    if (!raw) return { ...DEFAULT_THEME_PREFERENCE }
    const parsed = JSON.parse(raw) as Partial<ThemePreference>
    const validCustom = isValidHex(parsed.customHex) ? parsed.customHex.trim().toLowerCase() : undefined
    const mode: ThemeMode = THEME_MODES.some((m) => m.key === parsed.mode)
      ? (parsed.mode as ThemeMode)
      : 'light'
    const accent =
      parsed.accent === 'custom' && validCustom
        ? 'custom'
        : ACCENT_PRESETS.find((p) => p.key === parsed.accent)?.key ?? 'orange'
    const glassTier: GlassTier = GLASS_TIERS.some((t) => t.key === parsed.glassTier)
      ? (parsed.glassTier as GlassTier)
      : 'liquid'
    return {
      mode,
      accent,
      customHex: validCustom,
      glassTier,
      reducedMotion: parsed.reducedMotion === true,
    }
  } catch {
    return { ...DEFAULT_THEME_PREFERENCE }
  }
}

function savePreference(next: ThemePreference): void {
  if (typeof window === 'undefined' || !window.localStorage) return
  try {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(next))
  } catch {
    /* ignore storage quota or privacy-mode errors */
  }
}

export const isDarkTheme = computed(() =>
  preference.value.mode === 'auto' ? systemDark.value : preference.value.mode === 'dark',
)

export const activeSeedHex = computed(() => resolveSeedHex(preference.value))

export const themeTokens = computed(() => computeThemeTokens(activeSeedHex.value, isDarkTheme.value))

export function applyThemeToDocument(animate = false): void {
  if (typeof document === 'undefined') return
  const root = document.documentElement
  const dark = isDarkTheme.value
  const tokens = themeTokens.value

  if (animate && !preference.value.reducedMotion) {
    root.classList.add('theme-transitioning')
    if (transitionTimer) window.clearTimeout(transitionTimer)
    transitionTimer = window.setTimeout(() => {
      root.classList.remove('theme-transitioning')
    }, 320)
  }

  root.classList.toggle('theme-dark', dark)
  root.classList.toggle('theme-light', !dark)
  root.classList.toggle('dark', dark)
  root.classList.toggle('is-reduced-motion', preference.value.reducedMotion)
  root.classList.toggle('is-perf-reduced', lowPerfMode.value)
  root.dataset.theme = dark ? 'dark' : 'light'
  root.dataset.glassTier = preference.value.glassTier
  root.dataset.fxTier = lowPerfMode.value ? 'low' : 'high'
  root.style.colorScheme = dark ? 'dark' : 'light'

  for (const [key, value] of Object.entries(tokens)) {
    root.style.setProperty(key, value)
  }
}

export function initTheme(): void {
  if (initialized) return
  initialized = true
  preference.value = loadPreference()
  lowPerfMode.value = detectLowPerfDevice()
  if (typeof window !== 'undefined' && typeof window.matchMedia === 'function') {
    const media = window.matchMedia('(prefers-color-scheme: dark)')
    systemDark.value = media.matches
    const onChange = (event: MediaQueryListEvent) => {
      systemDark.value = event.matches
      if (preference.value.mode === 'auto') {
        applyThemeToDocument(true)
      }
    }
    media.addEventListener?.('change', onChange)
  }
  applyThemeToDocument(false)
}

export function updateTheme(patch: Partial<ThemePreference>): void {
  const nextCustom =
    patch.customHex !== undefined
      ? isValidHex(patch.customHex)
        ? patch.customHex.trim().toLowerCase()
        : undefined
      : preference.value.customHex
  const next: ThemePreference = {
    ...preference.value,
    ...patch,
    customHex: nextCustom,
  }
  if (next.accent === 'custom' && !isValidHex(next.customHex)) {
    next.accent = 'orange'
  }
  preference.value = next
  savePreference(next)
  applyThemeToDocument(true)
}

export function useTheme() {
  initTheme()
  return {
    preference,
    isDarkTheme,
    lowPerfMode,
    activeSeedHex,
    themeTokens,
    accentPresets: ACCENT_PRESETS,
    themeModes: THEME_MODES,
    glassTiers: GLASS_TIERS,
    updateTheme,
    toggleMode: () => updateTheme({ mode: isDarkTheme.value ? 'light' : 'dark' }),
  }
}
