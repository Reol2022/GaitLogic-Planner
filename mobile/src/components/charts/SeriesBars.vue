<template>
  <view>
    <!-- #ifdef MP-WEIXIN -->
    <view v-if="useNativeChart" @touchstart.stop="holdChartGesture" @click.stop="holdChartGesture">
      <gait-bar-chart
        :mode="line ? 'line' : 'bar'"
        :points="points"
        :dark="darkTheme"
        :unit="unit"
        :load="isLoad"
        :clear-epoch="clearEpoch"
        @chartready="chartReady"
        @unavailable="nativeSupported = false"
        @chartselect="markActive"
        @chartdismiss="releaseFocus"
      />
    </view>
    <!-- #endif -->
    <view v-if="!useNativeChart && hasNumbers" @click.stop="dismissChartSelection">
      <view :class="['chart-reading', { 'chart-reading-active': selectedDay != null }]" aria-live="polite">
        <text :class="['reading-date', { 'reading-date-active': selectedDay != null }]">
          {{ selectedDay != null ? selectedDay.date : line ? '点按数据点查看负荷' : '点按柱子查看单日' }}
        </text>
        <text :class="selectedDay != null ? 'chart-selection' : 'bar-unit'">
          {{ selectedDay != null ? reading(selectedDay) : unit }}
        </text>
      </view>
      <view class="chart-layout">
        <view class="chart-grid">
          <view class="grid-line" />
          <view class="grid-line" />
          <view class="grid-line" />
        </view>
        <view class="chart-axis">
          <text class="axis-tick">{{ maxDistance }}</text>
          <text class="axis-tick">{{ maxDistance / 2 }}</text>
          <text class="axis-tick">0</text>
        </view>
        <view v-if="compact && !line" class="compact-chart" @touchstart.stop="holdChartGesture">
          <SeriesBarColumns :points="points" :selected-key="selectedKey" :load="isLoad" compact @select="select" />
        </view>
        <scroll-view v-else scroll-x class="chart-scroll" @touchstart.stop="holdChartGesture">
          <SeriesBarColumns :points="points" :selected-key="selectedKey" :load="isLoad" :line="line" @select="select" />
        </scroll-view>
      </view>
    </view>
    <text v-if="!hasNumbers" class="bar-unit">暂无可绘制的{{ isLoad ? '负荷' : '跑量' }}数据。</text>
  </view>
</template>

<script setup lang="ts">
import { computed, onUnmounted, ref, watch } from 'vue'
import { darkTheme } from '../../services/theme'
import { activeChart, dismissChartSelection, nextChartId } from '../../services/chart-selection'
import SeriesBarColumns from './SeriesBarColumns.vue'

interface SeriesDay {
  date: string
  id?: string
  distance_km?: number | null
  srpe_load_au?: number | null
  device_load?: number | null
  optimal_lower?: number | null
  optimal_upper?: number | null
  session_count?: number
}
interface PlotPoint {
  key: string
  date: string
  value: string
  reading: string
  height: number | null
  amount: number | null
  lower: number | null
  upper: number | null
  bandHeight: number
  bandTop: number
}

const props = defineProps<{ items: SeriesDay[]; compact?: boolean; line?: boolean; measure?: 'distance' | 'load' | 'device' }>()
const unit = computed(() => (props.measure === 'device' ? '设备负荷分' : props.measure === 'load' ? 'sRPE · AU' : '公里'))
const isLoad = computed(() => props.measure === 'load' || props.measure === 'device')

const selectedKey = ref('')
const chartId = nextChartId()
const clearEpoch = ref(0)
watch(activeChart, (next, previous) => {
  if (previous === chartId && next !== chartId) {
    selectedKey.value = ''
    clearEpoch.value += 1
  }
}, { flush: 'sync' })

const nativeSupported = ref(false)
// #ifdef MP-WEIXIN
if (typeof uni !== 'undefined' && typeof uni.createSelectorQuery === 'function') nativeSupported.value = true
// #endif
const hasNumbers = computed(() => props.items.some((day) => barValue(day) != null))
const useNativeChart = computed(() => nativeSupported.value && hasNumbers.value)

let readyTimer: ReturnType<typeof setTimeout> | null = null
function chartReady(): void {
  if (readyTimer != null) { clearTimeout(readyTimer); readyTimer = null }
}
watch(useNativeChart, (visible) => {
  chartReady()
  if (visible) readyTimer = setTimeout(() => { nativeSupported.value = false }, 1800)
}, { immediate: true })
onUnmounted(() => { chartReady(); releaseFocus() })

function markActive(): void { activeChart.value = chartId }
function releaseFocus(): void { if (activeChart.value === chartId) dismissChartSelection() }
function select(key: string): void { markActive(); selectedKey.value = key }
const selectedIndex = computed(() => props.items.findIndex((item) => (item.id ?? item.date) === selectedKey.value))
const selectedDay = computed(() => (selectedIndex.value < 0 ? null : props.items[selectedIndex.value]))
function holdChartGesture(): void {}

const maxDistance = computed(() => {
  const max = Math.max(0, ...props.items.map((day) => Math.max(barValue(day) ?? 0, props.line ? day.optimal_upper ?? 0 : 0)))
  const step = max > 200 ? 100 : max > 20 ? 10 : 2
  return Math.max(2, Math.ceil(max / step) * step)
})
function barHeight(value: number): number { return Math.max(0, (value / maxDistance.value) * 112) }
function barValue(day: SeriesDay): number | null {
  const value = props.measure === 'device' ? day.device_load : props.measure === 'load' ? day.srpe_load_au : day.distance_km
  return typeof value === 'number' && Number.isFinite(value) && value >= 0 ? value : null
}
function barLabel(day: SeriesDay): string {
  const value = barValue(day)
  if (value == null) return '缺失'
  return Number(value.toFixed(2)).toString()
}
function reading(day: SeriesDay): string {
  if (barValue(day) == null) return props.measure === 'load' || props.measure === 'device' ? '负荷暂无' : '距离缺失'
  if (props.measure !== 'load' && props.measure !== 'device' && day.session_count === 0) return '无已归档训练'
  return barLabel(day) + (props.measure === 'device' ? ' 分' : props.measure === 'load' ? ' AU' : ' km')
}

const points = computed((): PlotPoint[] =>
  props.items.map((day) => {
    const value = barValue(day)
    return {
      key: day.id ?? day.date,
      date: day.date,
      value: barLabel(day),
      amount: value,
      reading: reading(day),
      height: value == null ? null : barHeight(value),
      lower: day.optimal_lower ?? null,
      upper: day.optimal_upper ?? null,
      bandHeight: day.optimal_lower != null && day.optimal_upper != null ? barHeight(day.optimal_upper - day.optimal_lower) : 0,
      bandTop: 112 - barHeight(day.optimal_upper ?? 0),
    }
  }),
)
</script>

<style scoped>
.chart-layout { display: flex; flex-direction: row; position: relative; margin-top: 4px; }
.chart-axis { width: 32px; height: 112px; margin-top: 25px; display: flex; flex-direction: column; justify-content: space-between; }
.axis-tick { color: var(--chart-muted, var(--dim)); font-size: 10px; font-variant-numeric: tabular-nums; }
.chart-grid { position: absolute; left: 32px; right: 0; top: 25px; height: 112px; display: flex; flex-direction: column; justify-content: space-between; }
.grid-line { height: 1px; background-color: var(--chart-rule, var(--rule)); }
.chart-scroll { flex: 1; min-width: 0; height: 168px; }
.compact-chart { flex: 1; min-width: 0; height: 168px; }
.bar-unit { color: var(--chart-muted, var(--dim)); font-size: 12px; }
.chart-reading { display: flex; flex-direction: row; align-items: center; justify-content: space-between; padding: 4px 2px; min-height: 24px; }
.reading-date { color: var(--chart-muted, var(--dim)); font-size: 12px; }
.reading-date-active { color: var(--chart-ink, var(--ink)); font-weight: 700; }
.chart-selection { color: var(--chart-accent, var(--a)); font-size: 13.5px; font-weight: 700; font-variant-numeric: tabular-nums; }
</style>
