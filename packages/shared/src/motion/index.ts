/**
 * GaitLogic V7.1 Motion Tokens (Platform-agnostic)
 * Shared by Web CSS/Vue transitions and Uni-App / MP-WEIXIN WXSS timing curves.
 * Keep values lightweight and free of platform-specific APIs.
 */

export const MOTION_DURATIONS = {
  micro: 110,
  instant: 120,
  fast: 180,
  base: 240,
  page: 260,
  sheet: 320,
  chart: 320,
  chartUpdate: 260,
  theme: 240,
  slow: 340,
  spring: 360,
  number: 460,
  laneDraw: 920,
  confirmGlow: 1200,
} as const

export const MOTION_EASINGS = {
  standard: 'cubic-bezier(0.2, 0, 0, 1)',
  curve: 'cubic-bezier(0.22, 0.68, 0.2, 1)',
  spring: 'cubic-bezier(0.32, 1.28, 0.52, 1)',
  springSnappy: 'cubic-bezier(0.28, 1.18, 0.46, 1)',
  decelerate: 'cubic-bezier(0.0, 0.0, 0.2, 1)',
  accelerate: 'cubic-bezier(0.4, 0.0, 1, 1)',
} as const

export const MOTION_TRANSFORMS = {
  pressScale: 0.97,
  pressScaleTight: 0.94,
  pressScaleCard: 0.985,
  hoverLiftY: -1.5,
  enterOffsetY: 10,
  routePeerOffsetY: 6,
  routeSlideX: 16,
  dialogScaleFrom: 0.95,
  popoverOffsetY: -8,
} as const

export const MOTION_OPACITY = {
  enterFrom: 0,
  refreshMuted: 0.74,
  disabled: 0.52,
} as const

export const REDUCED_MOTION_POLICY = {
  /** Keep a brief opacity fade so state changes remain legible without abrupt flashes. */
  fadeDurationMs: 100,
  disableTranslate: true,
  disableScaleBounce: true,
  disableAmbientParallax: true,
  disableShimmer: true,
} as const

export const PERF_DEGRADATION_POLICY = {
  lowCpuCoreThreshold: 4,
  lowTierBlurPx: 10,
  disableSvgRefraction: true,
  disableLargeOrbBlur: true,
  /** Core micro-interactions (press, tab indicator, dialog fade) stay enabled. */
  preserveCoreInteractions: true,
} as const

export const HAPTIC_EVENTS = {
  selection: { minIntervalMs: 120, style: 'light' },
  light: { minIntervalMs: 140, style: 'light' },
  medium: { minIntervalMs: 180, style: 'medium' },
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
