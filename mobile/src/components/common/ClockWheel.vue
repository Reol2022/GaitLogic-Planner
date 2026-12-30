<template>
  <view class="cw-wrap">
    <!-- #ifdef H5 -->
    <view :class="['wheel-grid', hours ? 'cols-3' : 'cols-2']">
      <view class="wheel-band" />
      <view
        v-for="col in columns"
        :key="col.key"
        class="wheel-col"
        @wheel.prevent="onWheel(col.key, col.min, col.max, $event)"
      >
        <text class="wheel-label">{{ col.label }}</text>
        <button class="wheel-item" @click="step(col.key, -1, col.min, col.max)">{{ pad(wrap(col.value - 1, col.min, col.max)) }}</button>
        <text class="wheel-item mid">{{ pad(col.value) }}</text>
        <button class="wheel-item" @click="step(col.key, 1, col.min, col.max)">{{ pad(wrap(col.value + 1, col.min, col.max)) }}</button>
      </view>
    </view>
    <view :class="['direct-row', hours ? 'cols-3' : 'cols-2']">
      <label v-for="col in columns" :key="'in-' + col.key" class="direct-cell">
        <text class="direct-label">{{ col.label }}</text>
        <input
          type="number"
          class="direct-input"
          :min="col.min"
          :max="col.max"
          :value="String(col.value)"
          @input="onDirectInput(col.key, col.min, col.max, $event)"
        />
      </label>
    </view>
    <!-- #endif -->

    <!-- #ifdef MP-WEIXIN -->
    <view class="mp-labels">
      <text v-if="hours" class="label mp-label">小时</text>
      <text class="label mp-label">分钟</text>
      <text class="label mp-label">秒</text>
    </view>
    <picker-view class="clock-wheel" :value="indexes" @change="change">
      <picker-view-column v-if="hours">
        <view v-for="hour in hourItems" :key="hour" class="clock-item"><text>{{ hour }}</text></view>
      </picker-view-column>
      <picker-view-column>
        <view v-for="minute in minuteItems" :key="minute" class="clock-item"><text>{{ minute }}</text></view>
      </picker-view-column>
      <picker-view-column>
        <view v-for="second in secondItems" :key="second" class="clock-item"><text>{{ second }}</text></view>
      </picker-view-column>
    </picker-view>
    <!-- #endif -->
  </view>
</template>

<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{ seconds: number; hours: boolean }>()
const emit = defineEmits<{ (event: 'update', seconds: number): void }>()

const hourItems = Array.from({ length: 24 }, (_, index) => index)
const minuteItems = Array.from({ length: 60 }, (_, index) => index)
const secondItems = Array.from({ length: 60 }, (_, index) => index)

const h = computed(() => Math.floor(Math.max(0, props.seconds) / 3600))
const m = computed(() => (props.hours ? Math.floor(Math.max(0, props.seconds) / 60) % 60 : Math.floor(Math.max(0, props.seconds) / 60)))
const s = computed(() => Math.floor(Math.max(0, props.seconds)) % 60)

const indexes = computed(() => (props.hours ? [Math.min(23, h.value), m.value, s.value] : [Math.min(59, m.value), s.value]))

const columns = computed(() =>
  props.hours
    ? [
        { key: 'h' as const, label: '时', value: h.value, min: 0, max: 23 },
        { key: 'm' as const, label: '分', value: m.value, min: 0, max: 59 },
        { key: 's' as const, label: '秒', value: s.value, min: 0, max: 59 },
      ]
    : [
        { key: 'm' as const, label: '分', value: m.value, min: 0, max: 59 },
        { key: 's' as const, label: '秒', value: s.value, min: 0, max: 59 },
      ],
)

function pad(n: number): string {
  return String(Math.max(0, Math.floor(n))).padStart(2, '0')
}
function wrap(val: number, min: number, max: number): number {
  if (val < min) return max
  if (val > max) return min
  return val
}
function emitParts(nextH: number, nextM: number, nextS: number): void {
  const total = props.hours ? nextH * 3600 + nextM * 60 + nextS : nextM * 60 + nextS
  emit('update', Math.max(0, total))
}
function step(key: 'h' | 'm' | 's', delta: number, min: number, max: number): void {
  if (key === 'h') emitParts(wrap(h.value + delta, min, max), m.value, s.value)
  else if (key === 'm') emitParts(h.value, wrap(m.value + delta, min, max), s.value)
  else emitParts(h.value, m.value, wrap(s.value + delta, min, max))
}
function onWheel(key: 'h' | 'm' | 's', min: number, max: number, e: WheelEvent): void {
  step(key, e.deltaY > 0 ? 1 : -1, min, max)
}
function onDirectInput(key: 'h' | 'm' | 's', min: number, max: number, e: Event): void {
  const raw = Number((e.target as HTMLInputElement | null)?.value)
  if (!Number.isFinite(raw)) return
  const clamped = Math.max(min, Math.min(max, Math.floor(raw)))
  if (key === 'h') emitParts(clamped, m.value, s.value)
  else if (key === 'm') emitParts(h.value, clamped, s.value)
  else emitParts(h.value, m.value, clamped)
}
function change(event: { detail: { value: number[] } }): void {
  const values = event.detail.value
  emit('update', props.hours ? values[0] * 3600 + values[1] * 60 + values[2] : values[0] * 60 + values[1])
}
</script>

<style scoped>
.cw-wrap {
  margin-top: 8px;
}
.wheel-grid {
  position: relative;
  display: grid;
  gap: 8px;
  padding: 12px 8px;
  border-radius: 16px;
  background-color: var(--wash);
  border: 1px solid var(--rule);
}
.cols-3 { grid-template-columns: repeat(3, minmax(0, 1fr)); }
.cols-2 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
.wheel-band {
  position: absolute;
  left: 8px;
  right: 8px;
  top: calc(50% + 10px);
  height: 36px;
  transform: translateY(-50%);
  border-radius: 10px;
  background-color: var(--tint);
  border: 1px solid var(--mid);
  pointer-events: none;
}
.wheel-col {
  position: relative;
  z-index: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  user-select: none;
}
.wheel-label {
  font-size: 11px;
  font-weight: 600;
  color: var(--dim);
  margin-bottom: 4px;
}
.wheel-item {
  width: 100%;
  height: 30px;
  line-height: 30px;
  margin: 0;
  padding: 0;
  border: 0;
  background: transparent;
  text-align: center;
  font-family: var(--gl-number);
  font-size: 16px;
  font-weight: 650;
  color: var(--dim);
  opacity: 0.52;
  font-variant-numeric: tabular-nums;
}
.wheel-item.mid {
  height: 36px;
  line-height: 36px;
  font-size: 24px;
  font-weight: 800;
  color: var(--a);
  opacity: 1;
}
.direct-row {
  display: grid;
  gap: 8px;
  margin-top: 10px;
}
.direct-cell {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.direct-label {
  font-size: 11.5px;
  color: var(--dim);
  font-weight: 550;
}
.direct-input {
  width: 100%;
  height: 38px;
  padding: 0 10px;
  border-radius: 11px;
  background-color: var(--wash);
  border: 1px solid var(--rule);
  color: var(--ink);
  font-family: var(--gl-number);
  font-size: 15px;
  font-weight: 700;
  text-align: center;
  box-sizing: border-box;
  font-variant-numeric: tabular-nums;
}
.mp-labels {
  display: flex;
  flex-direction: row;
  justify-content: space-around;
}
.mp-label {
  flex: 1;
  text-align: center;
}
.clock-wheel { height: 144px; width: 100%; }
.clock-item { display: flex; align-items: center; justify-content: center; height: 40px; color: var(--a); font-size: 22px; font-weight: 700; }
</style>
