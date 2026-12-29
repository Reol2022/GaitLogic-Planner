import { onBeforeUnmount, ref, watch, type Ref } from 'vue'
import { GESTURE_THRESHOLDS } from '@gaitlogic/shared'

/**
 * Tracks scroll offset on the active scroll container and writes --scroll-p (0..1)
 * and --scroll-y (px) onto the target host element via requestAnimationFrame.
 */
export function useScrollProgress(
  scrollEl: Ref<HTMLElement | null>,
  hostEl?: Ref<HTMLElement | null>,
) {
  const scrollY = ref(0)
  const scrollProgress = ref(0)
  let rafId = 0
  let currentTarget: HTMLElement | null = null

  const commit = () => {
    rafId = 0
    const y = Math.max(0, currentTarget?.scrollTop ?? 0)
    const p = Math.min(1, y / GESTURE_THRESHOLDS.scrollBlurFullDistancePx)
    scrollY.value = y
    scrollProgress.value = p
    const target = hostEl?.value || null
    if (target) {
      target.style.setProperty('--scroll-p', p.toFixed(3))
      target.style.setProperty('--scroll-y', Math.min(600, y).toFixed(1))
    }
    if (typeof document !== 'undefined') {
      document.documentElement.style.setProperty('--scroll-p', p.toFixed(3))
      document.documentElement.style.setProperty('--scroll-y', Math.min(600, y).toFixed(1))
    }
  }

  const onScroll = () => {
    if (!rafId && typeof window !== 'undefined') {
      rafId = window.requestAnimationFrame(commit)
    }
  }

  const bind = (el: HTMLElement | null) => {
    if (currentTarget === el) return
    currentTarget?.removeEventListener('scroll', onScroll)
    currentTarget = el
    if (currentTarget) {
      currentTarget.addEventListener('scroll', onScroll, { passive: true })
      commit()
    }
  }

  watch(scrollEl, (el) => bind(el), { immediate: true })

  const reset = () => {
    scrollY.value = 0
    scrollProgress.value = 0
    const target = hostEl?.value || null
    if (target) {
      target.style.setProperty('--scroll-p', '0')
      target.style.setProperty('--scroll-y', '0')
    }
    if (typeof document !== 'undefined') {
      document.documentElement.style.setProperty('--scroll-p', '0')
      document.documentElement.style.setProperty('--scroll-y', '0')
    }
  }

  const sync = () => {
    commit()
  }

  onBeforeUnmount(() => {
    currentTarget?.removeEventListener('scroll', onScroll)
    if (rafId && typeof window !== 'undefined') window.cancelAnimationFrame(rafId)
  })

  return {
    scrollY,
    scrollProgress,
    reset,
    sync,
  }
}
