/**
 * Selective tactile feedback helper for Uni-App / MP-WEIXIN.
 * - Throttled per event type so rapid taps never buzz repeatedly.
 * - Silenced automatically when user enables reduced-motion mode.
 * - Safe no-op on unsupported platforms (e.g. desktop H5 / tests).
 */
import { appearance } from '../services/theme'

export type HapticKind = 'selection' | 'light' | 'medium'

const MIN_INTERVAL_MS: Record<HapticKind, number> = {
  selection: 120,
  light: 140,
  medium: 180,
}

const lastTriggeredAt: Record<HapticKind, number> = {
  selection: 0,
  light: 0,
  medium: 0,
}

export const HAPTICS_ENABLED = false

export function triggerHaptic(kind: HapticKind = 'selection', now = Date.now()): boolean {
  if (!HAPTICS_ENABLED) return false
  if (appearance.value.reduced) return false
  if (now - lastTriggeredAt[kind] < MIN_INTERVAL_MS[kind]) return false
  if (typeof uni === 'undefined' || typeof uni.vibrateShort !== 'function') return false
  lastTriggeredAt[kind] = now
  try {
    uni.vibrateShort({
      type: kind === 'medium' ? 'medium' : 'light',
      fail: () => {},
    })
    return true
  } catch {
    return false
  }
}

export function resetHapticThrottle(): void {
  lastTriggeredAt.selection = 0
  lastTriggeredAt.light = 0
  lastTriggeredAt.medium = 0
}
