import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { BREAKPOINTS } from '@gaitlogic/shared'

export type BreakpointBand =
  | 'mobile'
  | 'tablet'
  | 'desktop-compact'
  | 'desktop-standard'
  | 'desktop-wide'

const sharedWidth = ref(typeof window !== 'undefined' ? window.innerWidth : 1440)
let listenerCount = 0
let resizeHandler: (() => void) | null = null

export function useBreakpoints() {
  const attach = () => {
    if (typeof window === 'undefined') return
    sharedWidth.value = window.innerWidth
    if (listenerCount === 0) {
      resizeHandler = () => {
        sharedWidth.value = window.innerWidth
      }
      window.addEventListener('resize', resizeHandler, { passive: true })
    }
    listenerCount++
  }

  const detach = () => {
    listenerCount = Math.max(0, listenerCount - 1)
    if (listenerCount === 0 && resizeHandler && typeof window !== 'undefined') {
      window.removeEventListener('resize', resizeHandler)
      resizeHandler = null
    }
  }

  onMounted(attach)
  onBeforeUnmount(detach)

  const band = computed<BreakpointBand>(() => {
    const w = sharedWidth.value
    if (w <= BREAKPOINTS.mobileMax) return 'mobile'
    if (w <= BREAKPOINTS.tabletMax) return 'tablet'
    if (w <= BREAKPOINTS.desktopCompactMax) return 'desktop-compact'
    if (w <= BREAKPOINTS.desktopStandardMax) return 'desktop-standard'
    return 'desktop-wide'
  })

  const isMobile = computed(() => sharedWidth.value <= BREAKPOINTS.mobileMax)
  const isTablet = computed(() => sharedWidth.value > BREAKPOINTS.mobileMax && sharedWidth.value <= BREAKPOINTS.tabletMax)
  const isCompactNav = computed(() => sharedWidth.value < BREAKPOINTS.desktopCompactMin)
  const isDesktop = computed(() => sharedWidth.value >= BREAKPOINTS.desktopCompactMin)
  const isWideDesktop = computed(() => sharedWidth.value >= BREAKPOINTS.desktopStandardMin)

  return {
    width: sharedWidth,
    band,
    isMobile,
    isTablet,
    isCompactNav,
    isDesktop,
    isWideDesktop,
  }
}
