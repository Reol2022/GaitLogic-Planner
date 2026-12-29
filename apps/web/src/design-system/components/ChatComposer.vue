<template>
  <div class="gl-composer">
    <div v-if="chips.length" class="gl-composer__chips">
      <button
        v-for="chip in chips"
        :key="chip"
        type="button"
        class="gl-chip gl-glass gl-glass--frosted"
        :disabled="disabled || sending"
        @click="$emit('selectChip', chip)"
      >
        {{ chip }}
      </button>
    </div>

    <GlassSurface as="form" tier="liquid" interactive radius="26px" class="gl-composer__bar" @submit.prevent="onSubmit">
      <textarea
        ref="textareaRef"
        :value="modelValue"
        class="gl-composer__input"
        rows="1"
        :maxlength="maxlength"
        :disabled="disabled"
        :placeholder="placeholder"
        aria-label="发送给 AI 教练的消息"
        @input="onInput"
        @keydown="onKeydown"
      />
      <div class="gl-composer__actions">
        <button
          v-if="showStop"
          type="button"
          class="gl-composer__stop"
          :disabled="cancelling"
          aria-label="停止本轮"
          title="停止生成"
          @click="$emit('stop')"
        >
          <AppIcon name="stop" :size="13" />
        </button>

        <button
          type="submit"
          class="gl-composer__send"
          :disabled="sendDisabled"
          aria-label="发送消息"
        >
          <AppIcon v-if="!sending" name="up" :size="17" :stroke-width="2.2" />
          <AppIcon v-else name="refresh" :size="16" class="gl-spin" />
        </button>
      </div>
    </GlassSurface>

    <div v-if="$slots.footer" class="gl-composer__foot">
      <slot name="footer" />
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import GlassSurface from './GlassSurface.vue'
import AppIcon from './AppIcon.vue'

const props = withDefaults(
  defineProps<{
    modelValue: string
    placeholder?: string
    disabled?: boolean
    sending?: boolean
    showStop?: boolean
    cancelling?: boolean
    maxlength?: number
    chips?: string[]
  }>(),
  {
    placeholder: '询问训练记录、配速、计划或恢复…',
    disabled: false,
    sending: false,
    showStop: false,
    cancelling: false,
    maxlength: 4000,
    chips: () => [],
  },
)

const emit = defineEmits<{
  'update:modelValue': [value: string]
  submit: []
  stop: []
  selectChip: [text: string]
  keydown: [event: KeyboardEvent]
}>()

const textareaRef = ref<HTMLTextAreaElement | null>(null)

const sendDisabled = computed(
  () => props.disabled || props.sending || !props.modelValue.trim(),
)

function autoResize() {
  const el = textareaRef.value
  if (!el) return
  el.style.height = 'auto'
  el.style.height = `${Math.min(128, Math.max(24, el.scrollHeight))}px`
}

function onInput(event: Event) {
  const value = (event.target as HTMLTextAreaElement).value
  emit('update:modelValue', value)
  nextTick(autoResize)
}

function onKeydown(event: KeyboardEvent) {
  emit('keydown', event)
}

function onSubmit() {
  if (!sendDisabled.value) emit('submit')
}

watch(
  () => props.modelValue,
  () => nextTick(autoResize),
)
</script>

<style scoped>
.gl-composer {
  display: flex;
  flex-direction: column;
  gap: 6px;
  width: 100%;
}

.gl-composer__chips {
  display: flex;
  gap: 7px;
  overflow-x: auto;
  scrollbar-width: none;
  padding: 2px 10px 4px;
  mask-image: linear-gradient(90deg, transparent 0%, #000 14px, #000 calc(100% - 14px), transparent 100%);
  -webkit-mask-image: linear-gradient(90deg, transparent 0%, #000 14px, #000 calc(100% - 14px), transparent 100%);
}

.gl-composer__chips::-webkit-scrollbar {
  display: none;
}

.gl-chip {
  flex-shrink: 0;
  padding: 6px 12px;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 560;
  color: var(--ink);
  cursor: pointer;
  white-space: nowrap;
  transition: transform var(--dur-instant) var(--curve), border-color var(--dur-fast) ease, color var(--dur-fast) ease;
}

.gl-chip:hover:not(:disabled) {
  border-color: var(--mid);
  color: var(--a);
  transform: translateY(-1px);
}

.gl-chip:active:not(:disabled) {
  transform: scale(0.96);
}

.gl-chip:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.gl-composer__bar {
  display: flex;
  align-items: flex-end;
  gap: 8px;
  padding: 8px 8px 8px 16px;
  background-color: var(--sheet);
  transition: border-color var(--dur-fast) ease, box-shadow var(--dur-base) var(--curve);
}

.gl-composer__bar:focus-within {
  border-color: color-mix(in srgb, var(--vivid) 42%, var(--edge));
  box-shadow:
    inset 0 1px 1px var(--hi),
    0 0 0 3px var(--vivid-glow),
    0 12px 32px rgba(8, 14, 24, 0.16);
}

.gl-composer__input {
  flex: 1;
  position: relative;
  z-index: 1;
  min-width: 0;
  min-height: 24px;
  max-height: 128px;
  border: 0;
  outline: 0;
  resize: none;
  background: transparent;
  color: var(--ink);
  font-size: 14.5px;
  line-height: 24px;
  padding: 4px 0;
}

.gl-composer__input::placeholder {
  color: var(--dim);
}

.gl-composer__actions {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
}

.gl-composer__send,
.gl-composer__stop {
  width: 36px;
  height: 36px;
  border-radius: 50%;
  border: 0;
  display: grid;
  place-items: center;
  cursor: pointer;
  transition: transform var(--dur-instant) var(--spring), background-color var(--dur-fast) ease, opacity var(--dur-fast) ease;
}

.gl-composer__send {
  background: var(--vivid);
  color: var(--on);
  box-shadow: inset 0 1px 1px rgba(255, 255, 255, 0.28), 0 4px 12px var(--vivid-glow);
}

.gl-composer__send:hover:not(:disabled) {
  transform: scale(1.05);
}

.gl-composer__send:active:not(:disabled) {
  transform: scale(0.92);
}

.gl-composer__send:disabled {
  background: var(--wash);
  color: var(--dim);
  box-shadow: none;
  cursor: not-allowed;
}

.gl-composer__stop {
  background: var(--err-bg);
  color: var(--err);
  border: 1px solid color-mix(in srgb, var(--err) 30%, transparent);
}

.gl-composer__stop:hover:not(:disabled) {
  background: var(--err);
  color: #fff;
}

.gl-composer__foot {
  text-align: center;
}

.gl-composer__note {
  font-size: 11px;
  color: var(--dim);
}
</style>
