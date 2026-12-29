<template>
  <span class="gl-metric" :class="[`gl-metric--${size}`, { 'gl-metric--accent': accent, 'gl-metric--italic': italic }]">
    <span class="gl-metric__value">{{ displayText }}</span>
    <span v-if="unit && value != null" class="gl-metric__unit">{{ unit }}</span>
  </span>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useTheme } from '../composables/useTheme'

const props = withDefaults(
  defineProps<{
    value: number | string | null | undefined
    unit?: string
    decimals?: number
    size?: 'sm' | 'md' | 'lg' | 'xl'
    accent?: boolean
    italic?: boolean
    placeholder?: string
    animate?: boolean
    showSign?: boolean
  }>(),
  {
    unit: '',
    decimals: 0,
    size: 'md',
    accent: false,
    italic: false,
    placeholder: '—',
    animate: true,
    showSign: false,
  },
)

const { preference } = useTheme()
const animatedNum = ref<number | null>(null)
let rafId = 0

function shouldReduceMotion(): boolean {
  if (preference.value.reducedMotion) return true
  if (typeof window !== 'undefined' && typeof window.matchMedia === 'function') {
    return window.matchMedia('(prefers-reduced-motion: reduce)').matches
  }
  return false
}

function runTween(target: number) {
  if (rafId && typeof window !== 'undefined') window.cancelAnimationFrame(rafId)
  if (!props.animate || shouldReduceMotion() || typeof window === 'undefined' || typeof performance === 'undefined') {
    animatedNum.value = target
    return
  }
  const start = animatedNum.value ?? target * 0.65
  if (Math.abs(target - start) < 0.001) {
    animatedNum.value = target
    return
  }
  const duration = 480
  const t0 = performance.now()
  const tick = (now: number) => {
    const progress = Math.max(0, Math.min(1, (now - t0) / duration))
    // Cubic ease-out matching V7.1 curve feel
    const eased = 1 - Math.pow(1 - progress, 3)
    animatedNum.value = start + (target - start) * eased
    if (progress < 1) {
      rafId = window.requestAnimationFrame(tick)
    } else {
      animatedNum.value = target
      rafId = 0
    }
  }
  rafId = window.requestAnimationFrame(tick)
}

watch(
  () => props.value,
  (next) => {
    if (typeof next === 'number' && Number.isFinite(next)) {
      runTween(next)
    } else if (typeof next === 'string' && next.trim() !== '' && Number.isFinite(Number(next))) {
      runTween(Number(next))
    } else {
      animatedNum.value = null
    }
  },
  { immediate: true },
)

onBeforeUnmount(() => {
  if (rafId && typeof window !== 'undefined') window.cancelAnimationFrame(rafId)
})

const displayText = computed(() => {
  if (props.value == null || props.value === '') return props.placeholder
  if (typeof props.value === 'string' && !Number.isFinite(Number(props.value))) {
    return props.value
  }
  const num = animatedNum.value ?? Number(props.value)
  if (!Number.isFinite(num)) return props.placeholder
  const prefix = props.showSign && num > 0 ? '+' : ''
  return `${prefix}${num.toFixed(props.decimals)}`
})
</script>

<style scoped>
.gl-metric {
  display: inline-flex;
  align-items: baseline;
  font-family: var(--font-num);
  font-variant-numeric: tabular-nums;
  line-height: 1.05;
  color: var(--ink);
}

.gl-metric__value {
  font-weight: 800;
  letter-spacing: -0.03em;
}

.gl-metric__unit {
  font-family: var(--font-sans);
  font-weight: 500;
  font-style: normal;
  font-size: 0.34em;
  color: var(--mut);
  margin-left: 4px;
  letter-spacing: 0;
}

.gl-metric--italic .gl-metric__value {
  font-style: italic;
}

.gl-metric--accent .gl-metric__value {
  color: var(--num-lg-ink);
}

.gl-metric--sm { font-size: 19px; }
.gl-metric--md { font-size: 26px; }
.gl-metric--lg { font-size: 40px; }
.gl-metric--xl { font-size: clamp(48px, 6vw, 68px); }
.gl-metric--sm .gl-metric__unit { font-size: 11px; }
.gl-metric--md .gl-metric__unit { font-size: 12px; }
.gl-metric--lg .gl-metric__unit { font-size: 14px; }
.gl-metric--xl .gl-metric__unit { font-size: 17px; }
</style>
