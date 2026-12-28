/**
 * GaitLogic V7.1 Motion Tokens (Platform-agnostic)
 * Used across Web CSS/Vue transitions, future Capacitor WebView, and WXSS timing curves.
 */

export const MOTION_DURATIONS = {
  instant: 120,
  fast: 180,
  base: 260,
  slow: 360,
  spring: 380,
  number: 520,
  laneDraw: 920,
  confirmGlow: 1200,
} as const

export const MOTION_EASINGS = {
  curve: 'cubic-bezier(0.22, 0.68, 0.2, 1)',
  spring: 'cubic-bezier(0.32, 1.28, 0.52, 1)',
  decelerate: 'cubic-bezier(0.0, 0.0, 0.2, 1)',
  accelerate: 'cubic-bezier(0.4, 0.0, 1, 1)',
} as const

export const GESTURE_THRESHOLDS = {
  sheetDismissDistancePx: 96,
  sheetDismissVelocityPxPerMs: 0.45,
  sheetRubberBandFactor: 0.22,
  dockStretchDurationMs: 260,
  scrollBlurFullDistancePx: 48,
} as const

export const BREAKPOINTS = {
  mobileMax: 767,
  tabletMin: 768,
  tabletMax: 1023,
  desktopCompactMin: 1024,
  desktopCompactMax: 1439,
  desktopStandardMin: 1440,
  desktopStandardMax: 1919,
  desktopWideMin: 1920,
} as const
