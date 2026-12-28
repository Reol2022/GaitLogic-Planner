<template>
  <component
    :is="as"
    ref="surfaceRef"
    :class="surfaceClasses"
    :style="radiusStyle"
    @pointermove="onPointerMove"
    @pointerleave="onPointerLeave"
  >
    <slot />
  </component>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import type { GlassTier } from '@gaitlogic/shared'
import { useTheme } from '../composables/useTheme'

const props = withDefaults(
  defineProps<{
    as?: string
    tier?: GlassTier
    interactive?: boolean
    radius?: string
  }>(),
  {
    as: 'div',
    tier: undefined,
    interactive: false,
    radius: undefined,
  },
)

const { preference } = useTheme()
const surfaceRef = ref<HTMLElement | null>(null)

const resolvedTier = computed<GlassTier>(() => props.tier ?? preference.value.glassTier)

const surfaceClasses = computed(() => [
  'gl-glass',
  `gl-glass--${resolvedTier.value}`,
  { 'gl-glass-interactive': props.interactive },
])

const radiusStyle = computed(() => (props.radius ? { borderRadius: props.radius } : undefined))

function onPointerMove(event: PointerEvent) {
  if (!props.interactive || !surfaceRef.value) return
  const rect = surfaceRef.value.getBoundingClientRect()
  if (!rect.width || !rect.height) return
  surfaceRef.value.style.setProperty('--mx', `${(event.clientX - rect.left).toFixed(1)}px`)
  surfaceRef.value.style.setProperty('--my', `${(event.clientY - rect.top).toFixed(1)}px`)
  surfaceRef.value.style.setProperty('--glow', '1')
}

function onPointerLeave() {
  if (!props.interactive || !surfaceRef.value) return
  surfaceRef.value.style.setProperty('--glow', '0')
}
</script>
