import { beforeEach, describe, expect, it, vi } from 'vitest'
import {
  GESTURE_THRESHOLDS,
  HAPTIC_EVENTS,
  MOTION_DURATIONS,
  MOTION_EASINGS,
  MOTION_OPACITY,
  MOTION_TRANSFORMS,
  PERF_DEGRADATION_POLICY,
  REDUCED_MOTION_POLICY,
} from '@gaitlogic/shared'
import { useRouteTransition } from '@/composables/useRouteTransition'
import { applyThemeToDocument, lowPerfMode } from '@/design-system/composables/useTheme'
import request from '@/api/request'
import { getSystemSettings, invalidateSystemSettingsCache } from '@/api/systemSettings'
import { getOnboardingStatus, invalidateOnboardingCache } from '@/api/onboarding'
import { getMobileActivities } from '@/api/mobileTraining'
import rollingHeroRaw from '@/components/training/RollingMileageHeroCard.vue?raw'
import distanceTrendRaw from '@/components/training/DistanceTrendChart.vue?raw'
import trainingLoadRaw from '@/components/training/TrainingLoadChart.vue?raw'
import trainingTypeRaw from '@/components/training/TrainingTypeChart.vue?raw'

describe('Phase 2.3 Motion Tokens & policies', () => {
  beforeEach(() => {
    invalidateSystemSettingsCache()
    invalidateOnboardingCache()
    localStorage.clear()
  })

  it('exports unified timing, easing, transform, reduced-motion and degradation tokens', () => {
    expect(MOTION_DURATIONS.micro).toBeLessThan(MOTION_DURATIONS.fast)
    expect(MOTION_DURATIONS.fast).toBeLessThan(MOTION_DURATIONS.base)
    expect(MOTION_DURATIONS.base).toBeLessThanOrEqual(MOTION_DURATIONS.page)
    expect(MOTION_EASINGS.springSnappy).toContain('cubic-bezier(')
    expect(MOTION_TRANSFORMS.pressScale).toBeLessThan(1)
    expect(MOTION_OPACITY.refreshMuted).toBeGreaterThan(0.5)
    expect(REDUCED_MOTION_POLICY.fadeDurationMs).toBeGreaterThan(0)
    expect(PERF_DEGRADATION_POLICY.preserveCoreInteractions).toBe(true)
    expect(HAPTIC_EVENTS.selection.minIntervalMs).toBeGreaterThanOrEqual(100)
    expect(GESTURE_THRESHOLDS.scrollBlurFullDistancePx).toBeGreaterThan(0)
  })

  it('computes directional route transitions between primary tabs and secondary pages', () => {
    const rt = useRouteTransition()
    rt.updateDirection('/training-calendar', '/today')
    expect(rt.transitionName.value).toBe('gl-route-peer')

    rt.updateDirection('/runner-state', '/training-calendar')
    expect(rt.transitionName.value).toBe('gl-route-forward')

    rt.updateDirection('/training-calendar', '/runner-state')
    expect(rt.transitionName.value).toBe('gl-route-back')
  })

  it('ensures Web training charts do not attach MutationObserver to documentElement style', () => {
    const charts = [
      ['RollingMileageHeroCard.vue', rollingHeroRaw],
      ['DistanceTrendChart.vue', distanceTrendRaw],
      ['TrainingLoadChart.vue', trainingLoadRaw],
      ['TrainingTypeChart.vue', trainingTypeRaw],
    ] as const
    for (const [name, src] of charts) {
      expect(src, `${name} should not observe documentElement style`).not.toContain('MutationObserver')
      expect(src, `${name} should react to isDarkTheme`).toContain('isDarkTheme')
    }
  })

  it('applies data-fx-tier and is-perf-reduced cleanly without disabling core theme classes', () => {
    lowPerfMode.value = true
    applyThemeToDocument(false)
    expect(document.documentElement.dataset.fxTier).toBe('low')
    expect(document.documentElement.classList.contains('is-perf-reduced')).toBe(true)

    lowPerfMode.value = false
    applyThemeToDocument(false)
    expect(document.documentElement.dataset.fxTier).toBe('high')
    expect(document.documentElement.classList.contains('is-perf-reduced')).toBe(false)
  })

  it('caches and deduplicates route-guard API requests with explicit invalidation', async () => {
    const spy = vi.spyOn(request, 'get')
    spy.mockResolvedValueOnce({ auth_entry_mode: 'page' } as never)
    const [s1, s2] = await Promise.all([getSystemSettings(), getSystemSettings()])
    expect(s1.auth_entry_mode).toBe('page')
    expect(s2.auth_entry_mode).toBe('page')
    expect(spy).toHaveBeenCalledTimes(1)

    localStorage.setItem('gaitlogic_access_token', 'tok-a')
    spy.mockResolvedValueOnce({ should_show_welcome: false, onboarding_skipped: false } as never)
    await getOnboardingStatus()
    await getOnboardingStatus()
    expect(spy).toHaveBeenCalledTimes(2)

    invalidateOnboardingCache()
    spy.mockResolvedValueOnce({ should_show_welcome: false, onboarding_skipped: true } as never)
    const o3 = await getOnboardingStatus()
    expect(o3.onboarding_skipped).toBe(true)
    expect(spy).toHaveBeenCalledTimes(3)
    spy.mockRestore()
  })

  it('falls back on 404 in getMobileActivities with limit clamped to 20, expands individual external runs, and still throws on 500', async () => {
    const spy = vi.spyOn(request, 'get')
    spy.mockRejectedValueOnce({ response: { status: 404 } })
    spy.mockResolvedValueOnce({
      as_of: '2026-12-29',
      range_start: '2026-12-23',
      range_end: '2026-12-29',
      items: [
        {
          record_ref: 'workout_log:10',
          date: '2026-12-28',
          distance_km: 12.0,
          duration_seconds: 3600,
          average_pace_seconds_per_km: 300,
          average_heart_rate: 150,
          rpe: 6,
          actual_training_type: 'easy',
          planned_training_type: 'easy',
          source: 'garmin',
        },
        {
          record_ref: 'workout_log:11',
          date: '2026-12-27',
          distance_km: 6.0,
          duration_seconds: 1800,
          average_pace_seconds_per_km: 300,
          average_heart_rate: null,
          rpe: 4,
          actual_training_type: 'recovery',
          planned_training_type: null,
          source: 'manual',
        },
      ],
      summary: {
        total_distance_km: 18.0,
        total_sessions: 2,
        unresolved_activity_count: 1,
      },
      details_complete: true,
      next_cursor: null,
    } as never)
    spy.mockResolvedValueOnce({
      activities: [
        {
          id: 201,
          provider: 'garmin',
          external_activity_id: 'g-201',
          activity_name: '晨间热身跑',
          activity_type: 'running',
          activity_date: '2026-12-28',
          start_time_local: '2026-12-28T06:30:00',
          processing_status: 'applied',
          resolution_status: 'matched',
          apply_status: 'log_created',
          planned_workout_id: 1,
          workout_log_id: 10,
          distance_m: 3000,
          duration_seconds: 960,
          average_pace_seconds_per_km: 320,
          average_heart_rate_bpm: 138,
          data_quality: 'valid',
        },
        {
          id: 202,
          provider: 'garmin',
          external_activity_id: 'g-202',
          activity_name: '主课节奏跑',
          activity_type: 'running',
          activity_date: '2026-12-28',
          start_time_local: '2026-12-28T06:55:00',
          processing_status: 'applied',
          resolution_status: 'matched',
          apply_status: 'log_merged',
          planned_workout_id: 1,
          workout_log_id: 10,
          distance_m: 9000,
          duration_seconds: 2640,
          average_pace_seconds_per_km: 293,
          average_heart_rate_bpm: 156,
          data_quality: 'valid',
        },
        {
          id: 203,
          provider: 'garmin',
          external_activity_id: 'g-203',
          activity_name: '晚间放松跑',
          activity_type: 'running',
          activity_date: '2026-12-28',
          start_time_local: '2026-12-28T19:10:00',
          processing_status: 'needs_review',
          resolution_status: 'needs_review',
          apply_status: 'not_applied',
          planned_workout_id: null,
          workout_log_id: null,
          distance_m: 4200,
          duration_seconds: 1400,
          average_pace_seconds_per_km: 333,
          average_heart_rate_bpm: 134,
          data_quality: 'valid',
        },
      ],
    } as never)

    const fallbackRes = await getMobileActivities({ days: 7, limit: 100 })
    expect(spy).toHaveBeenNthCalledWith(1, '/mobile/activities', { params: { days: 7, limit: 100 }, skipErrorMessage: true })
    expect(spy).toHaveBeenNthCalledWith(2, '/mobile/training', { params: { days: 7, limit: 20 }, skipErrorMessage: true })
    expect(spy).toHaveBeenNthCalledWith(3, '/data-sync/activities', { params: { limit: 200 }, skipErrorMessage: true })

    // 1 merged WorkoutLog (2 linked external runs) + 1 unlinked external run + 1 manual log = 4 independent rows
    expect(fallbackRes.items).toHaveLength(4)
    expect(fallbackRes.items.map((x) => x.title)).toEqual(['晚间放松跑', '主课节奏跑', '晨间热身跑', null])
    expect(fallbackRes.items[0].association_status).toBe('needs_review')
    expect(fallbackRes.items[0].is_unplanned).toBe(true)
    expect(fallbackRes.items[1].activity_ref).toBe('external_activity:202')
    expect(fallbackRes.items[1].distance_km).toBe(9)
    expect(fallbackRes.items[1].rpe).toBeNull()
    expect(fallbackRes.items[2].activity_ref).toBe('external_activity:201')
    expect(fallbackRes.items[2].distance_km).toBe(3)
    expect(fallbackRes.items[3].record_ref).toBe('workout_log:11')
    expect(fallbackRes.items[3].association_status).toBe('unplanned_log')
    expect(fallbackRes.summary).toEqual({
      total_activities: 4,
      completed_workout_logs: 2,
      total_distance_km: 22.2,
      unresolved_activity_count: 1,
      training_days: 2,
      planned_completed_sessions: 2,
      unplanned_sessions: 2,
    })

    // Non-blocking fallback when /data-sync/activities fails
    spy.mockRejectedValueOnce({ response: { status: 404 } })
    spy.mockResolvedValueOnce({
      as_of: '2026-12-29',
      range_start: '2026-12-23',
      range_end: '2026-12-29',
      items: [
        {
          record_ref: 'workout_log:12',
          date: '2026-12-26',
          distance_km: 8,
          duration_seconds: 2400,
          average_pace_seconds_per_km: 300,
          average_heart_rate: 145,
          rpe: 4,
          actual_training_type: 'easy',
          planned_training_type: 'easy',
          source: 'manual',
        },
      ],
      summary: { total_distance_km: 8, total_sessions: 1, unresolved_activity_count: 0 },
      details_complete: true,
      next_cursor: null,
    } as never)
    spy.mockRejectedValueOnce({ response: { status: 403 } })
    const logOnlyRes = await getMobileActivities({ days: 7, limit: 100 })
    expect(logOnlyRes.items).toHaveLength(1)
    expect(logOnlyRes.items[0].record_ref).toBe('workout_log:12')

    const serverErr = { response: { status: 500 } }
    spy.mockRejectedValueOnce(serverErr)
    await expect(getMobileActivities({ days: 7, limit: 100 })).rejects.toBe(serverErr)
    spy.mockRestore()
  })
})
