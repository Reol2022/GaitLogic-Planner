import { afterEach, expect, it, vi } from 'vitest'

afterEach(() => { vi.unstubAllGlobals(); vi.resetModules() })

it('defaults to progress, restores both saved modes and keeps the active mode if storage fails', async () => {
  let saved: string | undefined
  const set = vi.fn((_key: string, value: string) => { saved = value })
  vi.stubGlobal('uni', { getStorageSync: () => saved, setStorageSync: set })
  const first = await import('../../services/today-layout')
  first.restoreTodayLayout()
  expect(first.activityFirst.value).toBe(false)
  expect(first.setActivityFirst(true)).toBe(true)
  expect(set).toHaveBeenLastCalledWith('gaitlogic.mobile.today-layout.v1', 'activities')

  vi.resetModules()
  const next = await import('../../services/today-layout')
  next.restoreTodayLayout()
  expect(next.activityFirst.value).toBe(true)
  set.mockImplementationOnce(() => { throw new Error('storage unavailable') })
  expect(next.setActivityFirst(false)).toBe(false)
  expect(next.activityFirst.value).toBe(true)
  expect(next.setActivityFirst(false)).toBe(true)
  expect(set).toHaveBeenLastCalledWith('gaitlogic.mobile.today-layout.v1', 'progress')
  vi.resetModules()
  const last = await import('../../services/today-layout')
  last.restoreTodayLayout()
  expect(last.activityFirst.value).toBe(false)
})
