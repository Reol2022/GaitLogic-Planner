import { ref } from 'vue'

const storageKey = 'gaitlogic.mobile.today-layout.v1'
export const activityFirst = ref(false)
let restored = false

export function restoreTodayLayout(): void {
  if (restored || typeof uni === 'undefined') return
  try {
    activityFirst.value = uni.getStorageSync(storageKey) === 'activities'
    restored = true
  } catch { /* Preserve the existing progress-first default. */ }
}

export function setActivityFirst(enabled: boolean): boolean {
  try { uni.setStorageSync(storageKey, enabled ? 'activities' : 'progress') }
  catch { return false }
  activityFirst.value = enabled
  restored = true
  return true
}
