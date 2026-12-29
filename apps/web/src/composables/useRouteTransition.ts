import { ref } from 'vue'

export const PRIMARY_TAB_PATHS = new Set([
  '/today',
  '/training-calendar',
  '/coach',
  '/tools',
  '/my',
])

export type RouteTransitionName = 'gl-route-peer' | 'gl-route-forward' | 'gl-route-back'

/**
 * Tracks directional navigation intent so primary tab switches feel calm and peer-like
 * while drilling into secondary pages slides forward and returning slides back.
 */
export function useRouteTransition() {
  const transitionName = ref<RouteTransitionName>('gl-route-peer')
  const isReturning = ref(false)
  let lastHistoryPos: number | null =
    typeof window !== 'undefined' && typeof window.history?.state?.position === 'number'
      ? window.history.state.position
      : null

  function updateDirection(toPath: string, fromPath?: string) {
    const pos =
      typeof window !== 'undefined' && typeof window.history?.state?.position === 'number'
        ? window.history.state.position
        : null
    const wentBack = pos !== null && lastHistoryPos !== null && pos < lastHistoryPos
    lastHistoryPos = pos

    const toIsPrimary = PRIMARY_TAB_PATHS.has(toPath)
    const fromIsPrimary = fromPath ? PRIMARY_TAB_PATHS.has(fromPath) : true

    if (toIsPrimary && fromIsPrimary) {
      transitionName.value = 'gl-route-peer'
      isReturning.value = true
      return
    }
    if (wentBack || (toIsPrimary && !fromIsPrimary)) {
      transitionName.value = 'gl-route-back'
      isReturning.value = true
      return
    }
    transitionName.value = 'gl-route-forward'
    isReturning.value = false
  }

  return {
    transitionName,
    isReturning,
    updateDirection,
  }
}
