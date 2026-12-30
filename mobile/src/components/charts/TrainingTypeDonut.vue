<template>
  <view class="type-chart">
    <view v-if="isAllUnclassified" class="type-unclassified">
      <view class="tu-head">
        <text class="tu-badge">全部未分类</text>
        <text class="tu-stat">{{ distance(total) }} km · {{ unclassifiedCount }} 条</text>
      </view>
      <text class="tu-copy">所选周期内记录均未标注训练类型，暂不展示占比圆环图。补充训练类型后将自动统计强度分布。</text>
    </view>
    <template v-else>
    <!-- #ifdef MP-WEIXIN -->
    <view v-if="showNative" @click.stop="holdGesture" @touchstart.stop="holdGesture">
      <gait-bar-chart
        :mode="stacked ? 'stack' : 'donut'"
        :points="chartPoints"
        :dark="darkTheme"
        :selected-slice="selectedKey"
        @chartready="chartReady"
        @unavailable="disableNative"
        @chartselect="selectSlice"
        @chartdismiss="clear"
      />
    </view>
    <!-- #endif -->

    <!-- #ifdef H5 -->
    <view v-if="hasDistance && !stacked" class="cycle-dist">
      <view class="stack-bar-h5">
        <view
          v-for="point in points"
          :key="'b' + point.key"
          class="stack-seg"
          :style="{ width: segPct(point.amount) + '%', backgroundColor: point.color, opacity: !selectedKey || selectedKey === point.key ? 1 : 0.35 }"
          :title="point.key + ' · ' + point.reading"
          @click.stop="selectLegend(point.key)"
        />
      </view>
      <view class="total-strip">
        <text class="total-label">已知累计跑量</text>
        <text class="total-num">{{ distance(total) }}<text class="unit">km</text></text>
      </view>
    </view>
    <view v-else-if="hasDistance" class="stacks">
      <view
        v-for="bucket in stacks"
        :key="bucket.key"
        :class="['stack-row', { 'stack-row-active': bucket.key === selectedKey }]"
        @click.stop="select(bucket.key)"
      >
        <text class="stack-label">{{ bucket.label }}</text>
        <view class="stack">
          <view
            v-for="part in bucket.parts"
            :key="part.key"
            :style="{ width: ((part.amount || 0) * 100) / maximum + '%', backgroundColor: part.color }"
          />
        </view>
        <text class="stack-val">{{ distance(bucket.amount) }}</text>
      </view>
    </view>
    <!-- #endif -->

    <text v-if="!hasDistance" class="chart-hint">暂无可绘制的正跑量。</text>

    <view v-if="stacked && selectedBucket != null" class="bucket-reading">
      <text class="selection-value">{{ selectedBucket.label }} · {{ distance(selectedBucket.amount) }} km</text>
      <text class="chart-hint bucket-breakdown">{{ breakdown(selectedBucket) }}</text>
    </view>
    <view v-else-if="hasDistance && !stacked && selected != null" class="selection-line">
      <text class="selection-value">{{ selected.key }} · {{ selected.reading }}</text>
    </view>

    <view class="type-legend-grid">
      <view
        v-for="point in points"
        :key="point.key"
        :class="['legend-chip', { 'legend-chip-active': point.key === selectedKey }]"
        :role="stacked ? undefined : 'button'"
        :aria-pressed="stacked ? undefined : point.key === selectedKey"
        @click.stop="selectLegend(point.key)"
      >
        <view class="legend-dot" :style="{ backgroundColor: point.color }" />
        <view class="legend-copy">
          <text class="legend-label">{{ point.key }}</text>
          <text v-if="!showNative && !stacked" class="legend-pct">{{ pctLabel(point.amount) }} · {{ point.reading }}</text>
        </view>
      </view>
    </view>
    </template>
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

// V7.1 semantic endurance intensity palette
const palette = ['#10b981', '#3b82db', '#f59e0b', '#e11d48', '#8b5cf6', '#38bdf8', '#f97316', '#64748b']
const stacked = computed(() => props.buckets != null)

function distance(value: number): number {
  return Number(value.toFixed(2))
}

function colorFor(label: string, index: number): string {
  if (/轻松|恢复|有氧/.test(label)) return '#10b981'
  if (/长距离|马拉松|稳态/.test(label)) return '#3b82db'
  if (/节奏|阈值/.test(label)) return '#f59e0b'
  if (/间歇|速度/.test(label)) return '#e11d48'
  if (/重复|冲刺/.test(label)) return '#8b5cf6'
  return palette[index % palette.length]
}

const points = computed((): SlicePoint[] =>
  props.items.map((item, index) => {
    const dist =
      item.amount == null
        ? '距离缺失'
        : (item.missing > 0 ? '已知 ' : '') + Number(item.amount.toFixed(1)) + ' km'
    return {
      key: item.label,
      amount: item.amount,
      color: colorFor(item.label, index),
      reading: dist + ' · ' + item.count + ' 次',
    }
  }),
)

const chartPoints = computed((): (SlicePoint | StackPoint)[] =>
  props.buckets == null
    ? points.value
    : props.buckets.map((bucket) => ({
        key: bucket.key,
        label: bucket.label,
        amount: bucket.amount,
        parts: points.value.map((point) => ({
          ...point,
          amount: bucket.values.find((entry) => entry.label === point.key)?.amount ?? 0,
        })),
      })),
)

const total = computed(() => points.value.reduce((sum, point) => sum + Math.max(0, point.amount ?? 0), 0))
function segPct(amount: number | null): number {
  if (!total.value || !amount || amount <= 0) return 0
  return Math.max(2, (amount / total.value) * 100)
}
function pctLabel(amount: number | null): string {
  if (!total.value || amount == null || amount <= 0) return '0%'
  return Math.round((amount / total.value) * 100) + '%'
}

const stacks = computed(() => chartPoints.value.filter((item): item is StackPoint => 'parts' in item))
const maximum = computed(() => Math.max(1, ...stacks.value.map((item) => item.amount)))
const hasDistance = computed(() => points.value.some((point) => (point.amount ?? 0) > 0))
const isAllUnclassified = computed(() => {
  const positive = points.value.filter((point) => (point.amount ?? 0) > 0)
  return positive.length === 1 && /未知|未分类/.test(positive[0].key)
})
const unclassifiedCount = computed(() => props.items.reduce((sum, item) => sum + ((item.amount ?? 0) > 0 ? item.count : 0), 0))

const nativeSupported = ref(false)
// #ifdef MP-WEIXIN
if (typeof uni !== 'undefined' && typeof uni.createSelectorQuery === 'function') nativeSupported.value = true
// #endif
const showNative = computed(() => nativeSupported.value && hasDistance.value && !isAllUnclassified.value)

const chartId = nextChartId()
const selectedKey = ref('')
const selected = computed(() => points.value.find((point) => point.key === selectedKey.value) ?? null)
const selectedBucket = computed(() => props.buckets?.find((bucket) => bucket.key === selectedKey.value) ?? null)

function breakdown(bucket: TypeBucket): string {
  return bucket.values.map((entry) => entry.label + ' ' + distance(entry.amount ?? 0) + ' km').join(' · ')
}

watch(activeChart, (next, previous) => {
  if (previous === chartId && next !== chartId) selectedKey.value = ''
}, { flush: 'sync' })

function select(key: string): void {
  if (!chartPoints.value.some((point) => point.key === key)) return
  activeChart.value = chartId
  selectedKey.value = selectedKey.value === key ? '' : key
}
function selectLegend(key: string): void {
  if (stacked.value) clear()
  else select(key)
}
function selectSlice(event: { detail: { key: string } }): void {
  select(event.detail.key)
}
function clear(): void {
  if (activeChart.value === chartId) dismissChartSelection()
}
function holdGesture(): void {}

let readyTimer: ReturnType<typeof setTimeout> | null = null
function chartReady(): void {
  if (readyTimer != null) { clearTimeout(readyTimer); readyTimer = null }
}
function disableNative(): void {
  nativeSupported.value = false
}
watch(showNative, (visible) => {
  chartReady()
  if (visible) readyTimer = setTimeout(disableNative, 1800)
}, { immediate: true })
onUnmounted(() => { chartReady(); clear() })
</script>

<style scoped>
.type-chart {
  margin-top: 8px;
}
.type-unclassified {
  padding: 14px;
  border-radius: 14px;
  background-color: var(--wash);
  border: 1px dashed var(--rule);
}
.tu-head {
  display: flex;
  flex-direction: row;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 6px;
}
.tu-badge {
  padding: 2px 9px;
  border-radius: 999px;
  background-color: var(--paper);
  color: var(--mut);
  font-size: 11.5px;
  font-weight: 650;
}
.tu-stat {
  font-family: var(--gl-number);
  font-size: 12.5px;
  font-weight: 700;
  color: var(--ink);
}
.tu-copy {
  display: block;
  font-size: 12px;
  line-height: 18px;
  color: var(--mut);
}
.cycle-dist {
  margin: 10px 0 12px;
}
.stack-bar-h5 {
  display: flex;
  flex-direction: row;
  height: 12px;
  border-radius: 999px;
  overflow: hidden;
  gap: 2px;
  background-color: var(--wash);
}
.stack-seg {
  height: 100%;
  cursor: pointer;
  transition: opacity 0.18s ease;
}
.total-strip {
  display: flex;
  flex-direction: row;
  align-items: baseline;
  justify-content: space-between;
  margin-top: 10px;
}
.total-label {
  font-size: 12px;
  color: var(--dim);
}
.total-num {
  font-family: var(--gl-number);
  font-size: 24px;
  font-weight: 800;
  color: var(--ink);
  font-variant-numeric: tabular-nums;
}
.stacks {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin: 10px 0;
}
.stack-row {
  display: flex;
  flex-direction: row;
  align-items: center;
  gap: 8px;
  padding: 4px 6px;
  border-radius: 10px;
  cursor: pointer;
}
.stack-row-active {
  background-color: var(--soft);
}
.stack-label {
  width: 64px;
  flex-shrink: 0;
  font-size: 11.5px;
  color: var(--mut);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.stack {
  flex: 1;
  display: flex;
  flex-direction: row;
  height: 12px;
  border-radius: 999px;
  overflow: hidden;
  background-color: var(--wash);
}
.stack-val {
  width: 44px;
  flex-shrink: 0;
  text-align: right;
  font-family: var(--gl-number);
  font-size: 12px;
  font-weight: 700;
  color: var(--ink);
  font-variant-numeric: tabular-nums;
}
.selection-line {
  margin: 6px 0 10px;
  padding: 6px 10px;
  border-radius: 10px;
  background-color: var(--soft);
}
.bucket-reading {
  margin: 8px 0 10px;
  padding: 8px 12px;
  border-radius: 10px;
  background-color: var(--soft);
}
.chart-hint {
  color: var(--dim);
  font-size: 12px;
  line-height: 18px;
}
.selection-value {
  color: var(--a);
  font-size: 12.5px;
  font-weight: 700;
  display: block;
}
.bucket-breakdown {
  display: block;
  margin-top: 2px;
}
.type-legend-grid {
  display: flex;
  flex-direction: row;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 8px;
}
.legend-chip {
  display: flex;
  flex-direction: row;
  align-items: center;
  gap: 8px;
  padding: 7px 11px;
  border-radius: 12px;
  background-color: var(--wash);
  border: 1px solid transparent;
  cursor: pointer;
}
.legend-chip-active {
  background-color: var(--soft);
  border-color: var(--mid);
}
.legend-dot {
  width: 9px;
  height: 9px;
  border-radius: 3px;
  flex-shrink: 0;
}
.legend-copy {
  display: flex;
  flex-direction: column;
}
.legend-label {
  color: var(--ink);
  font-size: 12.5px;
  font-weight: 650;
  line-height: 16px;
}
.legend-pct {
  color: var(--dim);
  font-size: 11px;
  line-height: 15px;
  font-variant-numeric: tabular-nums;
}
</style>
