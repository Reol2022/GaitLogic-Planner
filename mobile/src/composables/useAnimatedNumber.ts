/**
 * Lightweight animated number composable for Uni-App (H5 + MP-WEIXIN).
 * - Preserves null/undefined strictly (never fabricates 0 for missing data).
 * - Respects appearance.reduced preference.
 * - Uses setTimeout fallback if requestAnimationFrame is unavailable.
 */
import { computed, getCurrentInstance, onBeforeUnmount, ref, watch, type Ref } from 'vue'
import { appearance } from '../services/theme'

export function useAnimatedNumber(
  source: Ref<number | null | undefined>,
  decimals = 1,
  durationMs = 420,
) {
  const current = ref<number | null>(
    typeof source.value === 'number' && Number.isFinite(source.value) ? source.value : null,
  )
  let timer: ReturnType<typeof setTimeout> | null = null
  let rafId: number | null = null

  function cancel(): void {
    if (timer !== null) {
      clearTimeout(timer)
      timer = null
    }
    if (rafId !== null && typeof cancelAnimationFrame === 'function') {
      cancelAnimationFrame(rafId)
      rafId = null
    }
  }

  function tweenTo(target: number): void {
    cancel()
    if (appearance.value.reduced || durationMs <= 0) {
      current.value = target
      return
    }
    const start = current.value ?? target * 0.72
    if (Math.abs(target - start) < 0.01) {
      current.value = target
      return
    }
    const startedAt = Date.now()
    const step = () => {
      const progress = Math.min(1, (Date.now() - startedAt) / durationMs)
      const eased = 1 - Math.pow(1 - progress, 3)
      current.value = start + (target - start) * eased
      if (progress < 1) {
        if (typeof requestAnimationFrame === 'function') {
          rafId = requestAnimationFrame(step)
        } else {
          timer = setTimeout(step, 16)
        }
      } else {
        current.value = target
        rafId = null
        timer = null
      }
    }
    if (typeof requestAnimationFrame === 'function') {
      rafId = requestAnimationFrame(step)
    } else {
      timer = setTimeout(step, 16)
    }
  }

  watch(
    source,
    (next) => {
      if (typeof next === 'number' && Number.isFinite(next)) {
        tweenTo(next)
      } else {
        cancel()
        current.value = null
      }
    },
    { immediate: true },
  )

  if (getCurrentInstance()) onBeforeUnmount(cancel)

  const display = computed(() => {
    if (current.value === null || !Number.isFinite(current.value)) return '—'
    return Number(current.value.toFixed(decimals)).toString()
  })

  return { current, display }
}
