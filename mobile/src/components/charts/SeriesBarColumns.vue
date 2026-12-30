<template>
  <view class="bars" :style="{ width: compact ? '100%' : (points.length * 48) + 'px' }">
    <view
      v-for="(point, index) in points"
      :key="point.key"
      role="button"
      :aria-label="point.date + '，' + point.reading"
      :aria-pressed="point.key === selectedKey"
      :class="['bar-column', compact ? 'compact-column' : '', point.key === selectedKey ? 'bar-selected' : '']"
      @touchstart="start(point.key, $event)"
      @touchmove="move"
      @touchend="end(point.key, $event)"
      @touchcancel="cancel"
      @click.stop="click(point.key)"
    >
      <view class="bar-value">
        <text v-if="point.key === selectedKey" class="bar-value-pill">{{ point.value }}</text>
      </view>
      <view v-if="line" class="line-track">
        <view v-if="(point.bandHeight ?? 0) > 0" class="line-band" :style="{ top: (point.bandTop ?? 0) + 'px', height: (point.bandHeight ?? 0) + 'px' }" />
        <view v-if="connectors[index] != null" class="line-connector" :style="connectors[index]!" />
        <view v-if="point.height != null" :class="point.key === selectedKey ? 'line-dot line-dot-active' : 'line-dot'" :style="{ top: (109 - point.height) + 'px' }" />
        <view v-else class="bar-missing" />
      </view>
      <view v-else class="bar-track">
        <view
          v-if="point.height != null && point.height > 0"
          :class="[
            'bar-fill',
            load ? 'load-fill' : '',
            index === points.length - 1 ? 'bar-fill-latest' : '',
            point.key === selectedKey ? 'bar-fill-selected' : '',
            hasSelection && point.key !== selectedKey ? 'bar-fill-muted' : '',
          ]"
          :style="{ height: Math.max(4, point.height) + 'px' }"
        />
        <view v-else-if="point.height === 0" :class="['bar-fill', 'bar-zero', point.key === selectedKey ? 'bar-fill-selected' : '']" />
        <view v-else class="bar-missing" />
      </view>
      <text :class="point.key === selectedKey ? 'bar-date bar-date-selected' : 'bar-date'">
        {{ point.date.slice(5).replace('-', '/') }}
      </text>
    </view>
  </view>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import type { TouchInput } from '../../utils/swipe'

interface PlotPoint {
  key: string
  date: string
  value: string
  reading: string
  height: number | null
  bandHeight?: number
  bandTop?: number
}

const props = defineProps<{ points: PlotPoint[]; selectedKey: string; compact?: boolean; load?: boolean; line?: boolean }>()
const emit = defineEmits<{ (event: 'select', key: string): void }>()
const hasSelection = computed(() => props.points.some((point) => point.key === props.selectedKey))
const connectors = computed(() =>
  props.line
    ? props.points.map((point, index) => {
        const after = props.points[index + 1]?.height
        if (point.height == null || after == null) return null
        const delta = point.height - after
        return {
          top: 112 - point.height + 'px',
          width: Math.hypot(48, delta) + 'px',
          transform: 'rotate(' + (Math.atan2(delta, 48) * 180) / Math.PI + 'deg)',
        }
      })
    : [],
)

interface TouchStart { key: string; x: number; y: number }
let touchStart: TouchStart | null = null
let suppressClickUntil = 0
function start(key: string, event: TouchInput): void {
  const pointer = event.touches?.[0]
  touchStart = event.touches?.length === 1 && pointer ? { key, x: pointer.clientX, y: pointer.clientY } : null
  suppressClickUntil = touchStart == null ? Date.now() + 350 : 0
}
function closeToStart(pointer: { clientX: number; clientY: number }): boolean {
  const origin = touchStart
  return origin != null && Math.abs(pointer.clientX - origin.x) <= 10 && Math.abs(pointer.clientY - origin.y) <= 10
}
function move(event: TouchInput): void {
  const pointer = event.touches?.[0]
  if (event.touches?.length !== 1 || !pointer || !closeToStart(pointer)) cancel()
}
function end(key: string, event: TouchInput): void {
  const pointer = event.changedTouches?.[0]
  const isTap =
    touchStart?.key === key &&
    event.touches?.length === 0 &&
    event.changedTouches?.length === 1 &&
    pointer != null &&
    closeToStart(pointer)
  cancel()
  if (isTap) emit('select', key)
}
function cancel(): void { touchStart = null; suppressClickUntil = Date.now() + 350 }
function click(key: string): void { if (Date.now() >= suppressClickUntil) emit('select', key) }
</script>

<style scoped>
.bars { display: flex; flex-direction: row; align-items: flex-end; }
.bar-column { display: flex; flex-direction: column; width: 48px; flex-shrink: 0; align-items: center; box-sizing: border-box; padding: 4px 0; cursor: pointer; }
.compact-column { flex: 1; width: 0; min-width: 0; }
.bar-value { height: 21px; width: 100%; display: flex; align-items: center; justify-content: center; }
.bar-value-pill { font-size: 10px; line-height: 16px; padding: 0 5px; border-radius: 999px; color: var(--on); background-color: var(--chart-accent, var(--vivid)); font-weight: 700; font-variant-numeric: tabular-nums; animation: mpPopIn 0.18s var(--gl-spring-snappy) both; }
.bar-track { display: flex; flex-direction: column; align-items: center; height: 112px; width: 24px; justify-content: flex-end; }
.bar-fill { width: 18px; background-color: var(--chart-bar, var(--mid)); border-radius: 5px 5px 2px 2px; transition: height 0.28s var(--gl-curve), transform 0.22s var(--gl-spring-snappy), opacity 0.16s ease, background-color 0.18s ease; }
.load-fill { background-color: var(--chart-bar, var(--mid)); }
.bar-fill-latest { background-color: var(--chart-accent, var(--vivid)); }
.bar-fill-muted { opacity: 0.38; }
.bar-fill-selected { width: 20px; background-color: var(--chart-accent, var(--vivid)); opacity: 1; }
.bar-zero { height: 0; }
.bar-missing { height: 3px; width: 16px; border-radius: 2px; border: 1px dashed var(--chart-muted, var(--dim)); opacity: 0.5; }
.line-track { position: relative; width: 48px; height: 112px; align-items: center; justify-content: flex-end; }
.line-band { position: absolute; left: 0; right: 0; background-color: rgba(16, 185, 129, 0.22); }
.line-connector { position: absolute; left: 24px; height: 2px; background-color: var(--vivid); transform-origin: left center; z-index: 1; }
.line-dot { position: absolute; left: 21px; width: 6px; height: 6px; border-radius: 50%; background-color: var(--vivid); border: 1.5px solid var(--paper); z-index: 2; }
.line-dot-active { width: 8px; height: 8px; left: 20px; background-color: var(--a); }
.bar-date { font-size: 10.5px; color: var(--chart-muted, var(--dim)); margin-top: 7px; font-variant-numeric: tabular-nums; }
.bar-date-selected { color: var(--chart-accent, var(--a)); font-weight: 700; }
</style>
