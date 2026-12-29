<template>
  <Teleport to="body">
    <Transition name="gl-dialog-modal">
      <div
        v-if="modelValue"
        class="gl-dialog-overlay"
        role="presentation"
        @click.self="onOverlayClick"
      >
        <GlassSurface
          class="gl-dialog-panel"
          :style="{ maxWidth: width }"
          role="dialog"
          aria-modal="true"
          :aria-label="title"
        >
          <header v-if="title || $slots.header" class="gl-dialog-head">
            <slot name="header">
              <h2 class="gl-dialog-title">{{ title }}</h2>
            </slot>
            <button type="button" class="gl-dialog-close" aria-label="关闭弹窗" @click="close">
              <AppIcon name="x" :size="17" />
            </button>
          </header>
          <div class="gl-dialog-body">
            <slot />
          </div>
          <footer v-if="$slots.footer" class="gl-dialog-foot">
            <slot name="footer" />
          </footer>
        </GlassSurface>
      </div>
    </Transition>
  </Teleport>
</template>

<script setup lang="ts">
import { onBeforeUnmount, watch } from 'vue'
import GlassSurface from './GlassSurface.vue'
import AppIcon from './AppIcon.vue'

const props = withDefaults(
  defineProps<{
    modelValue: boolean
    title?: string
    width?: string
    closeOnEsc?: boolean
    closeOnOverlay?: boolean
  }>(),
  {
    title: '',
    width: '540px',
    closeOnEsc: true,
    closeOnOverlay: true,
  },
)

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  close: []
}>()

let previouslyFocused: HTMLElement | null = null

function onOverlayClick() {
  if (props.closeOnOverlay) close()
}

function close() {
  emit('update:modelValue', false)
  emit('close')
}

function onKeydown(event: KeyboardEvent) {
  if (props.closeOnEsc && event.key === 'Escape' && props.modelValue) {
    close()
  }
}

watch(
  () => props.modelValue,
  (open) => {
    if (typeof window === 'undefined') return
    if (open) {
      previouslyFocused = document.activeElement instanceof HTMLElement ? document.activeElement : null
      window.addEventListener('keydown', onKeydown)
    } else {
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
  if (typeof window !== 'undefined') window.removeEventListener('keydown', onKeydown)
})
</script>

<style scoped>
.gl-dialog-overlay {
  position: fixed;
  inset: 0;
  z-index: var(--z-modal);
  background: var(--backdrop);
  backdrop-filter: blur(6px);
  -webkit-backdrop-filter: blur(6px);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 20px;
}

.gl-dialog-panel {
  width: 100%;
  max-height: 86dvh;
  display: flex;
  flex-direction: column;
  border-radius: var(--radius-xl);
  overflow: hidden;
  background-color: var(--sheet);
}

.gl-dialog-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 16px 20px 14px;
  border-bottom: 1px solid var(--rule);
  flex-shrink: 0;
}

.gl-dialog-title {
  margin: 0;
  font-size: 16.5px;
  font-weight: 720;
  color: var(--ink);
  letter-spacing: -0.015em;
}

.gl-dialog-close {
  width: 32px;
  height: 32px;
  border-radius: 50%;
  border: 0;
  background: var(--wash);
  color: var(--mut);
  display: grid;
  place-items: center;
  cursor: pointer;
  transition: background-color var(--dur-fast) ease, color var(--dur-fast) ease, transform var(--dur-instant) var(--curve);
}

.gl-dialog-close:hover {
  background: var(--tint);
  color: var(--ink);
}

.gl-dialog-close:active {
  transform: scale(0.94);
}

.gl-dialog-body {
  padding: 16px 20px 20px;
  overflow: auto;
  flex: 1;
  min-height: 0;
}

.gl-dialog-foot {
  padding: 12px 20px 16px;
  border-top: 1px solid var(--rule);
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  flex-shrink: 0;
}
</style>
