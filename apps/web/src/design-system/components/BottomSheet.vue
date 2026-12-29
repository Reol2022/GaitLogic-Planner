<template>
  <Teleport to="body">
    <Transition name="gl-sheet-modal">
      <div
        v-if="modelValue"
        class="gl-sheet-overlay"
        :class="{ 'is-dragging': isDragging }"
        role="presentation"
        @click.self="onBackdropClick"
      >
        <div
          ref="boxRef"
          class="gl-sheet-box gl-glass"
          :class="`gl-glass--${preference.glassTier}`"
          :style="dragStyle"
          role="dialog"
          aria-modal="true"
          :aria-label="title"
        >
          <div
            class="gl-sheet-head"
            @pointerdown="onDragStart"
            @pointermove="onDragMove"
            @pointerup="onDragEnd"
            @pointercancel="onDragEnd"
          >
            <span class="gl-sheet-grabber" aria-hidden="true" />
            <h2 class="gl-sheet-title">{{ title }}</h2>
            <button
              type="button"
              class="gl-sheet-close"
              aria-label="关闭抽屉"
              @pointerdown.stop
              @click="close"
            >
              <AppIcon name="x" :size="17" />
            </button>
          </div>
          <div class="gl-sheet-body">
            <slot />
          </div>
          <footer v-if="$slots.footer" class="gl-sheet-foot">
            <slot name="footer" />
          </footer>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { GESTURE_THRESHOLDS } from '@gaitlogic/shared'
import { useTheme } from '../composables/useTheme'
import AppIcon from './AppIcon.vue'

const props = withDefaults(
  defineProps<{
    modelValue: boolean
    title?: string
    closeOnEsc?: boolean
    closeOnBackdrop?: boolean
  }>(),
  {
    title: '',
    closeOnEsc: true,
    closeOnBackdrop: true,
  },
)

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  close: []
}>()

const { preference } = useTheme()
const boxRef = ref<HTMLElement | null>(null)
const dragOffsetY = ref(0)
const isDragging = ref(false)
let startY = 0
let startTime = 0
let activePointerId: number | null = null
let previouslyFocused: HTMLElement | null = null

const dragStyle = computed(() => {
  if (dragOffsetY.value === 0) return undefined
  return {
    transform: `translateY(${dragOffsetY.value.toFixed(1)}px)`,
    transition: isDragging.value ? 'none' : 'transform 320ms cubic-bezier(0.32, 1.28, 0.52, 1)',
  }
})

function setSheetDragDepth(dragging: boolean, dy = 0) {
  if (typeof document === 'undefined') return
  const root = document.documentElement
  root.classList.toggle('gl-sheet-dragging', dragging)
  const p = Math.max(0, Math.min(1, 1 - Math.max(0, dy) / 280))
  root.style.setProperty('--sheet-drag-p', p.toFixed(3))
}

function resetSheetRootState() {
  if (typeof document === 'undefined') return
  const root = document.documentElement
  root.classList.remove('gl-sheet-is-open', 'gl-sheet-dragging')
  root.style.removeProperty('--sheet-drag-p')
}

function onBackdropClick() {
  if (props.closeOnBackdrop) close()
}

function close() {
  dragOffsetY.value = 0
  isDragging.value = false
  setSheetDragDepth(false, 0)
  emit('update:modelValue', false)
  emit('close')
}

function onDragStart(event: PointerEvent) {
  if (event.button !== 0 && event.pointerType === 'mouse') return
  activePointerId = event.pointerId
  startY = event.clientY
  startTime = performance.now()
  isDragging.value = true
  setSheetDragDepth(true, 0)
  ;(event.currentTarget as HTMLElement)?.setPointerCapture?.(event.pointerId)
}

function onDragMove(event: PointerEvent) {
  if (!isDragging.value || event.pointerId !== activePointerId) return
  const dy = event.clientY - startY
  // Rubber-band resistance when pulling upward above resting position
  dragOffsetY.value = dy < 0 ? dy * GESTURE_THRESHOLDS.sheetRubberBandFactor : dy
  setSheetDragDepth(true, dy)
}

function onDragEnd(event: PointerEvent) {
  if (!isDragging.value || event.pointerId !== activePointerId) return
  const dy = event.clientY - startY
  const dt = Math.max(1, performance.now() - startTime)
  const velocity = dy / dt
  isDragging.value = false
  activePointerId = null
  setSheetDragDepth(false, 0)
  if (
    dy > GESTURE_THRESHOLDS.sheetDismissDistancePx ||
    (dy > 32 && velocity > GESTURE_THRESHOLDS.sheetDismissVelocityPxPerMs)
  ) {
    close()
  } else {
    dragOffsetY.value = 0
  }
}

function onKeydown(event: KeyboardEvent) {
  if (props.closeOnEsc && event.key === 'Escape' && props.modelValue) close()
}

watch(
  () => props.modelValue,
  (open) => {
    if (typeof document === 'undefined') return
    if (open) {
      previouslyFocused = document.activeElement instanceof HTMLElement ? document.activeElement : null
      document.documentElement.classList.add('gl-sheet-is-open')
      document.documentElement.style.setProperty('--sheet-drag-p', '1')
      dragOffsetY.value = 0
      window.addEventListener('keydown', onKeydown)
    } else {
      resetSheetRootState()
      window.removeEventListener('keydown', onKeydown)
      const prev = previouslyFocused
      previouslyFocused = null
      if (prev && typeof prev.focus === 'function') {
        window.requestAnimationFrame(() => prev.focus({ preventScroll: true }))
      }
    }
  },
  { immediate: true },
)

onBeforeUnmount(() => {
  resetSheetRootState()
  if (typeof window !== 'undefined') window.removeEventListener('keydown', onKeydown)
})
</script>

<style scoped>
.gl-sheet-overlay {
  position: fixed;
  inset: 0;
  z-index: var(--z-sheet);
  background: color-mix(in srgb, var(--backdrop) calc(35% + var(--sheet-drag-p, 1) * 65%), transparent);
  backdrop-filter: blur(calc(var(--sheet-drag-p, 1) * 5px));
  -webkit-backdrop-filter: blur(calc(var(--sheet-drag-p, 1) * 5px));
  display: flex;
  align-items: flex-end;
  justify-content: center;
}

.gl-sheet-box {
  width: 100%;
  max-width: 640px;
  max-height: 86dvh;
  display: flex;
  flex-direction: column;
  background-color: var(--sheet);
  border-radius: 28px 28px 0 0;
  border-bottom: 0;
  box-shadow: inset 0 1px 1px var(--hi), 0 -14px 48px rgba(0, 0, 0, 0.28);
  will-change: transform;
}

.gl-sheet-head {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 20px 18px 12px;
  touch-action: none;
  cursor: grab;
  flex-shrink: 0;
}

.gl-sheet-head:active {
  cursor: grabbing;
}

.gl-sheet-grabber {
  position: absolute;
  top: 8px;
  left: 50%;
  transform: translateX(-50%);
  width: 38px;
  height: 4px;
  border-radius: 99px;
  background: var(--field-line);
}

.gl-sheet-title {
  margin: 0;
  font-size: 16.5px;
  font-weight: 720;
  color: var(--ink);
}

.gl-sheet-close {
  width: 32px;
  height: 32px;
  border-radius: 50%;
  border: 0;
  background: var(--wash);
  color: var(--mut);
  display: grid;
  place-items: center;
  cursor: pointer;
}

.gl-sheet-close:hover {
  background: var(--tint);
  color: var(--ink);
}

.gl-sheet-body {
  padding: 0 18px calc(22px + var(--safe-bottom));
  overflow: auto;
  flex: 1;
  min-height: 0;
  overscroll-behavior: contain;
}

.gl-sheet-foot {
  padding: 12px 18px calc(16px + var(--safe-bottom));
  border-top: 1px solid var(--rule);
  display: flex;
  gap: 8px;
  justify-content: flex-end;
  flex-shrink: 0;
}
</style>
