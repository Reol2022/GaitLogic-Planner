<template>
  <view class="type-chart">
    <!-- #ifdef MP-WEIXIN -->
    <view v-if="showNative" @click.stop="holdGesture" @touchstart.stop="holdGesture">
      <gait-bar-chart :mode="stacked ? 'stack' : 'donut'" :points="chartPoints" :dark="darkTheme" :selected-slice="selectedKey"
        @chartready="chartReady" @unavailable="disableNative" @chartselect="selectSlice" @chartdismiss="clear" />
    </view>
    <!-- #endif -->
    <!-- #ifdef H5 -->
    <view v-if="hasDistance && !stacked" class="ring" :style="{background:ring}">
      <view class="ring-center"><text class="selection-value">{{ distance(total) }} km</text><text class="chart-hint">已知跑量</text></view>
    </view>
    <view v-else-if="hasDistance" class="stacks">
      <view v-for="bucket in stacks" :key="bucket.key" class="stack" @click.stop="select(bucket.key)">
        <view v-for="part in bucket.parts" :key="part.key" :style="{width: (part.amount || 0) * 100 / maximum + '%',backgroundColor:part.color}" />
      </view>
    </view>
    <!-- #endif -->
    <text v-if="!hasDistance" class="chart-hint">暂无可绘制的正跑量。</text>
    <view v-if="stacked" class="selection-line">
      <text v-if="selectedBucket == null && hasDistance" class="chart-hint">点按{{ showNative ? '柱子' : '分组' }}查看各类型跑量</text>
      <view v-if="selectedBucket != null" class="bucket-reading">
        <text class="selection-value">{{ selectedBucket.label }} · {{ distance(selectedBucket.amount) }} 公里</text>
        <text class="chart-hint bucket-breakdown">{{ breakdown(selectedBucket) }}</text>
      </view>
      <view v-if="!showNative" class="type-legend">
        <button v-for="bucket in buckets" :key="bucket.key" class="bucket-button" @click.stop="select(bucket.key)">{{ bucket.label }}</button>
      </view>
    </view>
    <view v-else-if="hasDistance" class="selection-line">
      <text v-if="selected == null" class="chart-hint">{{ showNative ? '点按扇区查看公里数和次数' : '点按图例查看公里数和次数' }}</text>
      <text v-else class="selection-value">{{ selected.key }} · {{ selected.reading }}</text>
    </view>
    <view class="type-legend">
      <view v-for="point in points" :key="point.key" class="legend-item" :role="stacked ? undefined : 'button'"
        :aria-pressed="stacked ? undefined : point.key === selectedKey"
        :aria-label="stacked ? point.key : point.key + '，' + point.reading" @click.stop="selectLegend(point.key)">
        <view class="legend-dot" :style="{ backgroundColor: point.color }" />
        <text :class="point.key === selectedKey ? 'legend-label selected-label' : 'legend-label'">{{ point.key }}</text>
        <text v-if="!showNative && !stacked" class="chart-hint legend-reading">{{ point.reading }}</text>
      </view>
    </view>
  </view>
</template>
<script setup lang="ts">
import { computed, onUnmounted, ref, watch } from 'vue'
import { darkTheme } from '../../services/theme'
import { activeChart, dismissChartSelection, nextChartId } from '../../services/chart-selection'
import type { TypeBucket, TypeEntry } from '../../domain/training-type-distribution'

interface SlicePoint { key: string; color: string; amount: number | null; reading: string }
interface StackPoint { key: string; label: string; amount: number; parts: SlicePoint[] }
const props = defineProps<{ items: TypeEntry[]; buckets?: TypeBucket[] }>()
const palette = ['#1976d2', '#1f7a68', '#e38315', '#7b68aa', '#bc4b4b', '#5f8d4e', '#8293a4', '#ac528d', '#946c44']
const stacked = computed(() => props.buckets != null)
function distance(value: number): number { return Number(value.toFixed(2)) }
const points = computed((): SlicePoint[] => props.items.map((item: TypeEntry, index: number): SlicePoint => {
  const distance = item.amount == null ? '距离缺失' :
    (item.missing > 0 ? '已知 ' : '') + Number(item.amount.toFixed(2)) + ' 公里'
  return { key: item.label, amount: item.amount, color: palette[index % palette.length], reading: distance + ' · ' + item.count + ' 次' }
}))
const chartPoints = computed((): (SlicePoint | StackPoint)[] => props.buckets == null ? points.value :
  props.buckets.map((bucket: TypeBucket): StackPoint => ({
    key: bucket.key, label: bucket.label, amount: bucket.amount,
    parts: points.value.map((point: SlicePoint): SlicePoint => ({
      ...point,
      amount: bucket.values.find((entry: TypeEntry): boolean => entry.label === point.key)?.amount ?? 0,
    })),
  })))
const total = computed(() => points.value.reduce((sum,point) => sum + Math.max(0,point.amount ?? 0),0))
const ring = computed(() => {
  let start=0
  const stops = points.value.map(point => {
    const from = start
    start += Math.max(0,point.amount ?? 0)*100/(total.value || 1)
    return point.color + ' ' + from + '% ' + start + '%'
  })
  return 'conic-gradient('+stops.join(',')+')'
})
const stacks = computed(() => chartPoints.value.filter((item): item is StackPoint => 'parts' in item))
const maximum = computed(() => Math.max(1,...stacks.value.map(item=>item.amount)))
const hasDistance = computed(() => points.value.some((point: SlicePoint): boolean => (point.amount ?? 0) > 0))
const nativeSupported = ref(false)
// #ifdef MP-WEIXIN
if (typeof uni !== 'undefined' && typeof uni.createSelectorQuery === 'function') nativeSupported.value = true
// #endif
const showNative = computed(() => nativeSupported.value && hasDistance.value)
const chartId = nextChartId()
const selectedKey = ref('')
const selected = computed(() => points.value.find((point: SlicePoint): boolean => point.key === selectedKey.value) ?? null)
const selectedBucket = computed(() => props.buckets?.find((bucket: TypeBucket): boolean => bucket.key === selectedKey.value) ?? null)
function breakdown(bucket: TypeBucket): string {
  return bucket.values.map((entry: TypeEntry): string => entry.label + ' ' + distance(entry.amount ?? 0) + ' 公里').join(' · ')
}
watch(activeChart, (next, previous) => { if (previous === chartId && next !== chartId) selectedKey.value = '' }, { flush: 'sync' })
function select(key: string): void {
  if (!chartPoints.value.some((point: SlicePoint | StackPoint): boolean => point.key === key)) return
  activeChart.value = chartId
  selectedKey.value = key
}
function selectLegend(key: string): void { if (stacked.value) clear(); else select(key) }
function selectSlice(event: { detail: { key: string } }): void { select(event.detail.key) }
function clear(): void { if (activeChart.value === chartId) dismissChartSelection() }
function holdGesture(): void {}
let readyTimer: ReturnType<typeof setTimeout> | null = null
function chartReady(): void {
  if (readyTimer != null) { clearTimeout(readyTimer); readyTimer = null }
}
function disableNative(): void { nativeSupported.value = false }
watch(showNative, (visible) => {
  chartReady()
  if (visible) readyTimer = setTimeout(disableNative, 1800)
}, { immediate: true })
onUnmounted(() => { chartReady(); clear() })
</script>
<style scoped>
.type-chart { margin-top:5px; }
.ring,.ring-center {display:flex;align-items:center;justify-content:center;border-radius:50%}
.ring {width:126px;height:126px;margin:12px auto}
.ring-center {flex-direction:column;width:90px;height:90px;background-color:var(--tone-surface)}
.stack {display:flex;height:17px;border-radius:4px;overflow:hidden;margin-top:5px;background-color:var(--tone-soft)}
.legend-item,.selection-line,.type-legend {display:flex}
.legend-item,.stack {cursor:pointer}
.selection-line { min-height:22px; justify-content:center; align-items:center; }
.chart-hint { color:var(--tone-muted); font-size:12px; line-height:18px; }
.selection-value { color:var(--tone-text); font-size:13px; font-weight:700; text-align:center; }
.type-legend { flex-direction:row; flex-wrap:wrap; justify-content:center; margin-top:5px; }
.legend-item { flex-direction:row; align-items:center; min-height:34px; padding:2px 8px; }
.legend-dot { width:9px; height:9px; border-radius:3px; margin-right:5px; }
.legend-label { color:var(--tone-muted); font-size:12px; }
.selected-label { color:var(--tone-primary-ink); font-weight:700; }
.legend-reading { margin-left:5px; }
.bucket-reading { align-items:center; }
.bucket-breakdown { text-align:center; }
.bucket-button { min-height:34px; line-height:34px; margin:3px; padding:0 8px; font-size:12px; color:var(--tone-text); background-color:var(--tone-control); }
.bucket-button::after { border:none; }
</style>
