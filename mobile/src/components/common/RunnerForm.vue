<template>
  <view>
    <view v-for="field in fields" :key="field.key" :id="'field-wrap-' + field.key" class="field-wrap">
      <text class="field-label">{{ field.label }}{{ field.required ? ' *' : '' }}</text>
      <FieldPicker v-if="field.kind === 'date'" mode="date" :label="field.label" :value="values[field.key]" :disabled="disabled" @change="setValue(field.key, $event.detail.value)"><view class="input picker-field"><text class="picker-value">{{ values[field.key] || field.placeholder || '选择日期' }}</text><text class="picker-caret">›</text></view></FieldPicker>
      <FieldPicker v-else-if="field.kind === 'choice'" :value="field.options?.indexOf(values[field.key]) ?? -1" :label="field.label" :range="field.labels || field.options || []" :disabled="disabled" @change="choose(field, $event.detail.value)"><view class="input picker-field"><text class="picker-value">{{ choiceLabel(field) }}</text><text class="picker-caret">›</text></view></FieldPicker>
      <textarea
        v-else-if="field.kind === 'textarea'"
        :id="'field-' + field.key"
        class="textarea-input"
        :value="displayValue(field.key)"
        :disabled="disabled"
        :placeholder="field.placeholder || ''"
        :adjust-position="adjustPosition"
        :always-embed="true"
        :cursor-spacing="28"
        :maxlength="1000"
        auto-height
        @input="onInput(field.key, inputValue($event))"
        @focus="onFocus(field.key, $event)"
        @blur="onBlur"
        @keyboardheightchange="onKeyboardChange"
      />
      <input
        v-else
        :id="'field-' + field.key"
        class="input"
        :value="displayValue(field.key)"
        :disabled="disabled"
        :type="field.kind === 'number' ? 'digit' : 'text'"
        :placeholder="field.placeholder || ''"
        :adjust-position="adjustPosition"
        :always-embed="true"
        :cursor-spacing="28"
        :maxlength="2000"
        @input="onInput(field.key, inputValue($event))"
        @focus="onFocus(field.key, $event)"
        @blur="onBlur"
        @keyboardheightchange="onKeyboardChange"
      />
      <text v-if="field.hint" class="field-hint">{{ field.hint }}</text>
    </view>
  </view>
</template>
<script setup lang="ts">
import FieldPicker from '../../components/common/FieldPicker.vue'
import { watch } from 'vue'
import type { FormField } from '../../domain/runner-workspace'
import type { KeyboardEventLike } from '../../services/keyboard'
function inputValue(event: Event) {
  const value = (event as CustomEvent<{value:string}>).detail?.value
  return value ?? (event.target as HTMLInputElement).value
}
const props = withDefaults(defineProps<{
  fields: FormField[]
  values: Record<string, string>
  disabled: boolean
  adjustPosition?: boolean
}>(), { adjustPosition: false })
const emit = defineEmits<{
  (event: 'update', key: string, value: string): void
  (event: 'fieldFocus', anchorId: string, payload?: KeyboardEventLike): void
  (event: 'fieldBlur'): void
  (event: 'keyboardChange', payload?: KeyboardEventLike): void
}>()
// Track last value emitted during typing so native WeChat input cursor never thrashes
// while external programmatic updates (e.g. autofill/reset) still flow through.
const lastEmitted: Record<string, string> = {}
watch(() => props.values, (next) => {
  for (const key of Object.keys(lastEmitted)) {
    if (next[key] !== lastEmitted[key]) delete lastEmitted[key]
  }
}, { deep: true })
function displayValue(key: string): string {
  return props.values[key] ?? ''
}
function onInput(key: string, value: string): void {
  const next = typeof value === 'string' ? value : String(value ?? '')
  lastEmitted[key] = next
  emit('update', key, next)
}
function setValue(key: string, value: string): void {
  lastEmitted[key] = value
  emit('update', key, value)
}
function onFocus(key: string, event?: KeyboardEventLike): void { emit('fieldFocus', 'field-wrap-' + key, event) }
function onBlur(): void { emit('fieldBlur') }
function onKeyboardChange(event?: KeyboardEventLike): void { emit('keyboardChange', event) }
function choose(field: FormField, value: string): void { const selected = field.options?.[Number(value)]; if (selected != null) setValue(field.key, selected) }
function choiceLabel(field: FormField): string { const index = field.options?.indexOf(props.values[field.key]) ?? -1; return index < 0 ? '请选择' : field.labels?.[index] || props.values[field.key] }
</script>

<style scoped>
.picker-field { display:flex; flex-direction:row; align-items:center; justify-content:space-between; }
.picker-value { color:var(--tone-text); font-size:15px; }
.picker-caret { color:var(--tone-muted); font-size:20px; }
</style>
