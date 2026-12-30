<template>
  <view>
    <view class="trend-head">
      <text class="muted">距离趋势 · km · 纵轴 0—{{ maximum.toFixed(1) }}</text>
      <!-- #ifdef H5 -->
      <text v-if="hoverItem" class="trend-readout">{{ hoverItem.date.slice(5) }} · {{ hoverItem.distance_km == null ? '无记录' : hoverItem.distance_km.toFixed(1) + ' km' }}</text>
      <!-- #endif -->
    </view>

    <!-- #ifdef H5 -->
    <view class="trend-chart-h5" @pointerleave="hoverIdx = -1">
      <view class="trend-y-axis">
        <text v-for="tick in yTicks" :key="tick.y" class="y-tick">{{ tick.label }}</text>
      </view>
      <view class="trend-plot-col">
        <view
          v-if="hoverItem && hoverPt"
          class="trend-float-tip liquid-glass"
          :style="{ '--tx': ((hoverPt.x / 420) * 100).toFixed(1) + '%' }"
        >
          <text class="tip-date">{{ hoverItem.date.slice(5).replace('-', '/') }}</text>
          <text class="tip-val">{{ hoverItem.distance_km == null ? '无记录' : hoverItem.distance_km.toFixed(1) + ' km' }}</text>
        </view>
        <svg class="trend-svg" viewBox="0 0 420 148" preserveAspectRatio="none" aria-hidden="true">
          <line v-for="gy in gridYs" :key="gy" x1="0" :y1="gy" x2="420" :y2="gy" stroke="var(--rule)" stroke-dasharray="3 3" />
          <g v-for="(pt, idx) in svgPoints" :key="pt.date">
            <rect
              v-if="pt.distance_km != null"
              :x="pt.x - barWidth / 2"
              :y="pt.y"
              :width="barWidth"
              :height="Math.max(2, 138 - pt.y)"
              rx="5"
              fill="var(--mid)"
              :opacity="hoverIdx === idx ? 0.85 : 0.45"
            />
            <rect
              v-else
              :x="pt.x - barWidth / 2"
              y="134"
              :width="barWidth"
              height="4"
              rx="2"
              fill="none"
              stroke="var(--tone-field-line)"
              stroke-dasharray="2 2"
            />
          </g>
          <polyline
            v-for="(seg, sIdx) in lineSegments"
            :key="'s' + sIdx"
            :points="seg"
            fill="none"
            stroke="var(--vivid)"
            stroke-width="2.4"
            stroke-linecap="round"
            stroke-linejoin="round"
          />
          <line
            v-if="hoverPt"
            :x1="hoverPt.x"
            y1="8"
            :x2="hoverPt.x"
            y2="138"
            stroke="var(--a)"
            stroke-width="1.2"
            stroke-dasharray="4 3"
            opacity="0.7"
          />
          <circle
            v-for="(pt, idx) in svgPoints"
            v-show="pt.distance_km != null"
            :key="'c' + pt.date"
            :cx="pt.x"
            :cy="pt.y"
            :r="hoverIdx === idx ? 6 : 4"
            fill="var(--vivid)"
            stroke="var(--paper)"
            stroke-width="2"
          />
          <rect
            v-for="(pt, idx) in svgPoints"
            :key="'h' + pt.date"
            :x="pt.x - hitWidth / 2"
            y="0"
            :width="hitWidth"
            height="148"
            fill="transparent"
            style="cursor: crosshair"
            @pointerenter="hoverIdx = idx"
            @click="hoverIdx = hoverIdx === idx ? -1 : idx"
          />
        </svg>
        <view class="trend-x-axis">
          <text
            v-for="(pt, idx) in svgPoints"
            :key="'l' + pt.date"
            :class="['x-tick', { active: hoverIdx === idx, hidden: !showLabel(idx) }]"
          >{{ pt.date.slice(5).replace('-', '/') }}</text>
        </view>
      </view>
    </view>
    <!-- #endif -->

    <!-- #ifdef MP-WEIXIN -->
    <scroll-view scroll-x class="trend-scroll">
      <view class="trend-canvas" :style="{ width: width + 'px' }">
        <view class="trend-grid-line" style="top: 28px" :style="{ width: width + 'px' }" />
        <view class="trend-grid-line" style="top: 78px" :style="{ width: width + 'px' }" />
        <view class="trend-baseline" :style="{ width: width + 'px' }" />
        <view v-for="(line, index) in lines" :key="'l' + index" class="trend-line" :style="{ left: line.x + 'px', top: line.y + 'px', width: line.length + 'px', transform: 'rotate(' + line.angle + 'deg)' }" />
        <view v-for="day in items" :key="day.date" class="trend-column" :style="{ left: items.indexOf(day) * step + 'px', width: step + 'px' }">
          <view v-if="day.distance_km != null" class="trend-dot" :style="{ top: (y(day.distance_km) - 4) + 'px' }" />
          <text class="trend-value">{{ day.distance_km == null ? '—' : day.distance_km.toFixed(1) }}</text>
          <text class="trend-date">{{ day.date.slice(5).replace('-', '/') }}</text>
        </view>
      </view>
    </scroll-view>
    <!-- #endif -->

    <text class="muted trend-note">仅连接连续日期且距离非缺失的相邻点；空值与日期缺口均断线，虚线底框表示无记录，不计为零跑量。</text>
  </view>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { dateOffset } from '../../utils/display'

interface Day { date: string; distance_km: number | null }
interface Line { x: number; y: number; length: number; angle: number }

const props = defineProps<{ items: Day[] }>()
const hoverIdx = ref(-1)

const maximum = computed(() => {
  const maxVal = Math.max(1, ...props.items.map((day) => day.distance_km ?? 0))
  return Math.ceil(maxVal / 2) * 2
})

const gridYs = [12, 54, 96, 138]
const yTicks = computed(() => [
  { y: 12, label: maximum.value.toFixed(0) },
  { y: 75, label: (maximum.value / 2).toFixed(0) },
  { y: 138, label: '0' },
])

const svgPoints = computed(() => {
  const n = props.items.length
  const span = 372
  const stepX = n > 1 ? span / (n - 1) : 0
  return props.items.map((item, idx) => {
    const x = n > 1 ? 24 + idx * stepX : 210
    const ratio = item.distance_km == null ? 0 : Math.max(0, item.distance_km) / maximum.value
    const yPos = 138 - ratio * 124
    return { ...item, x, y: yPos }
  })
})

const barWidth = computed(() => (props.items.length <= 7 ? 24 : props.items.length <= 14 ? 13 : 6))
const hitWidth = computed(() => Math.max(14, 390 / Math.max(1, props.items.length)))

const lineSegments = computed(() => {
  const segs: string[] = []
  let current: string[] = []
  for (let i = 0; i < svgPoints.value.length; i++) {
    const pt = svgPoints.value[i]
    const prev = i > 0 ? svgPoints.value[i - 1] : null
    const contiguous = prev && dateOffset(prev.date, 1) === pt.date
    if (pt.distance_km != null) {
      if (prev && prev.distance_km != null && !contiguous) {
        if (current.length > 1) segs.push(current.join(' '))
        current = []
      }
      current.push(`${pt.x.toFixed(1)},${pt.y.toFixed(1)}`)
    } else {
      if (current.length > 1) segs.push(current.join(' '))
      current = []
    }
  }
  if (current.length > 1) segs.push(current.join(' '))
  return segs
})

const hoverItem = computed(() => (hoverIdx.value >= 0 ? props.items[hoverIdx.value] : null))
const hoverPt = computed(() => (hoverIdx.value >= 0 ? svgPoints.value[hoverIdx.value] : null))

function showLabel(idx: number): boolean {
  const n = props.items.length
  if (n <= 8) return true
  if (idx === 0 || idx === n - 1) return true
  return idx % Math.ceil(n / 6) === 0
}

// MP-WEIXIN fallback metrics
const step = 48
const width = computed(() => step * Math.max(1, props.items.length))
function y(distance: number): number {
  return 128 - (distance / maximum.value) * 100
}
const lines = computed((): Line[] => {
  const result: Line[] = []
  for (let index = 1; index < props.items.length; index++) {
    const before = props.items[index - 1]
    const after = props.items[index]
    if (before.distance_km == null || after.distance_km == null || dateOffset(before.date, 1) !== after.date) continue
    const delta = y(after.distance_km) - y(before.distance_km)
    result.push({
      x: (index - 0.5) * step,
      y: y(before.distance_km),
      length: Math.sqrt(step ** 2 + delta * delta),
      angle: (Math.atan2(delta, step) * 180) / Math.PI,
    })
  }
  return result
})
</script>

<style scoped>
.trend-head {
  display: flex;
  flex-direction: row;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  min-height: 22px;
  margin-top: 6px;
}
.trend-readout {
  font-size: 12px;
  font-weight: 680;
  color: var(--a);
  background-color: var(--soft);
  padding: 2px 10px;
  border-radius: 999px;
  font-variant-numeric: tabular-nums;
}
.trend-chart-h5 {
  display: flex;
  flex-direction: row;
  align-items: stretch;
  gap: 8px;
  margin: 12px 0 8px;
}
.trend-y-axis {
  width: 26px;
  height: 148px;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  align-items: flex-end;
  padding: 4px 0 6px;
  flex-shrink: 0;
}
.y-tick {
  font-size: 10.5px;
  line-height: 1;
  color: var(--dim);
  font-variant-numeric: tabular-nums;
}
.trend-plot-col {
  position: relative;
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
}
.trend-float-tip {
  position: absolute;
  top: -32px;
  left: clamp(16%, var(--tx, 50%), 84%);
  transform: translateX(-50%);
  z-index: 6;
  display: inline-flex;
  flex-direction: row;
  align-items: center;
  gap: 6px;
  padding: 4px 12px;
  border-radius: 999px;
  pointer-events: none;
  white-space: nowrap;
  font-size: 12px;
  font-variant-numeric: tabular-nums;
  transition: left 0.14s var(--gl-curve), opacity 0.16s ease;
  animation: mpPopIn 0.16s var(--gl-curve) both;
}
.tip-date { color: var(--mut); font-weight: 550; }
.tip-val { color: var(--ink); font-weight: 750; }
.trend-svg {
  width: 100%;
  height: 148px;
  display: block;
}
.trend-x-axis {
  display: flex;
  flex-direction: row;
  justify-content: space-between;
  margin-top: 6px;
}
.x-tick {
  flex: 1;
  text-align: center;
  font-size: 10.5px;
  line-height: 14px;
  color: var(--dim);
  font-variant-numeric: tabular-nums;
}
.x-tick.active {
  color: var(--a);
  font-weight: 700;
}
.x-tick.hidden {
  visibility: hidden;
}
.trend-note {
  font-size: 11.5px;
  line-height: 18px;
}
.trend-scroll { height: 184px; margin: 10px 0 8px; }
.trend-canvas { position: relative; height: 180px; }
.trend-grid-line { position: absolute; left: 0; height: 1px; background-color: var(--rule); }
.trend-baseline { position: absolute; top: 128px; left: 0; height: 1px; background-color: var(--rule); }
.trend-column { position: absolute; top: 0; width: 48px; height: 180px; }
.trend-dot { position: absolute; left: calc(50% - 4px); width: 8px; height: 8px; background-color: var(--vivid); border: 1.5px solid var(--paper); border-radius: 50%; }
.trend-line { position: absolute; height: 2px; background-color: var(--vivid); opacity: 0.85; transform-origin: 0% 50%; }
.trend-value { position: absolute; top: 140px; width: 100%; text-align: center; font-size: 11px; font-weight: 600; color: var(--mut); font-variant-numeric: tabular-nums; }
.trend-date { position: absolute; top: 159px; width: 100%; text-align: center; font-size: 10px; color: var(--dim); font-variant-numeric: tabular-nums; }
</style>
