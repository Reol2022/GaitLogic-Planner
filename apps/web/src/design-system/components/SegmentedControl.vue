<template>
  <div
    class="gl-seg"
    :class="{ 'gl-seg--full': full, 'gl-seg--compact': compact, 'gl-seg--on-dark': onDark }"
    role="tablist"
    :style="segStyle"
    @keydown="onKeydown"
  >
    <span class="gl-seg__thumb" aria-hidden="true" />
    <button
      v-for="(item, idx) in options"
      :key="String(item.value)"
      type="button"
      role="tab"
      class="gl-seg__btn"
      :aria-selected="idx === activeIndex"
      :aria-pressed="idx === activeIndex"
      :disabled="item.disabled"
      @click="select(item.value)"
    >
      <slot name="item" :item="item" :active="idx === activeIndex">
        <span>{{ item.label }}</span>
      </slot>
    </button>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'

export interface SegmentedOption {
  value: string | number
  label: string
  disabled?: boolean
}

const props = withDefaults(
  defineProps<{
    modelValue: string | number
    options: SegmentedOption[]
    full?: boolean
    compact?: boolean
    onDark?: boolean
  }>(),
  {
    full: false,
    compact: false,
    onDark: false,
  },
)

const emit = defineEmits<{
  'update:modelValue': [value: string | number]
}>()

const activeIndex = computed(() => {
  const idx = props.options.findIndex((o) => o.value === props.modelValue)
  return idx >= 0 ? idx : 0
})

const segStyle = computed(() => ({
  '--seg-n': String(Math.max(1, props.options.length)),
  '--seg-i': String(activeIndex.value),
}))

function select(value: string | number) {
  if (value !== props.modelValue) emit('update:modelValue', value)
}

function onKeydown(event: KeyboardEvent) {
  if (!['ArrowLeft', 'ArrowRight'].includes(event.key)) return
  const enabled = props.options.filter((o) => !o.disabled)
  if (enabled.length <= 1) return
  event.preventDefault()
  const current = enabled.findIndex((o) => o.value === props.modelValue)
  const dir = event.key === 'ArrowRight' ? 1 : -1
  const next = enabled[(current + dir + enabled.length) % enabled.length]
  if (next) select(next.value)
}
</script>

<style scoped>
.gl-seg {
  position: relative;
  display: inline-flex;
  align-items: stretch;
  padding: 4px;
  border-radius: 14px;
  background: var(--wash);
  border: 1px solid var(--rule);
  --seg-n: 2;
  --seg-i: 0;
}

.gl-seg--full {
  display: flex;
  width: 100%;
}

.gl-seg--compact {
  padding: 3px;
  border-radius: 12px;
}

.gl-seg--on-dark {
  background: rgba(255, 255, 255, 0.10);
  border-color: rgba(255, 255, 255, 0.16);
}

.gl-seg__thumb {
  position: absolute;
  top: 4px;
  bottom: 4px;
  left: 4px;
  width: calc((100% - 8px) / var(--seg-n));
  border-radius: 10px;
  background: var(--paper);
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.10), inset 0 1px 0 var(--hi);
  transform: translateX(calc(var(--seg-i) * 100%));
  transition: transform var(--dur-base) var(--spring);
  pointer-events: none;
}

.gl-seg--compact .gl-seg__thumb {
  top: 3px;
  bottom: 3px;
  left: 3px;
  width: calc((100% - 6px) / var(--seg-n));
  border-radius: 9px;
}

.gl-seg--on-dark .gl-seg__thumb {
  background: rgba(255, 255, 255, 0.92);
  box-shadow: 0 2px 10px rgba(0, 0, 0, 0.25);
}

.gl-seg__btn {
  flex: 1;
  position: relative;
  z-index: 1;
  border: 0;
  background: transparent;
  color: var(--mut);
  font-size: 13px;
  font-weight: 550;
  padding: 6px 13px;
  border-radius: 10px;
  cursor: pointer;
  white-space: nowrap;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 5px;
  transition: color var(--dur-fast) ease, transform var(--dur-instant) var(--curve);
}

.gl-seg--compact .gl-seg__btn {
  font-size: 12px;
  padding: 4px 10px;
  border-radius: 9px;
}

.gl-seg__btn:active:not(:disabled) {
  transform: scale(0.97);
}

.gl-seg__btn[aria-pressed='true'] {
  color: var(--ink);
  font-weight: 680;
}

.gl-seg--on-dark .gl-seg__btn {
  color: rgba(255, 255, 255, 0.72);
}

.gl-seg--on-dark .gl-seg__btn[aria-pressed='true'] {
  color: #141921;
}

.gl-seg__btn:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}
</style>
