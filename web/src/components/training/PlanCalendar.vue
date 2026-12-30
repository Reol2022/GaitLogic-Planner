<template>
  <view class="calendar-workspace">
    <view class="row calendar-toolbar">
      <button class="month-arrow month-prev" :disabled="loading" :aria-label="mode === 'week' ? '上一周' : '上个月'" @touchstart="clearTapGuard" @click="tapArrow(-1)">‹</button>
      <FieldPicker mode="date" fields="month" label="选择月份" :value="month" :disabled="loading" @change="pickMonth"><view class="month-picker"><text class="calendar-month">{{ month.slice(0,4) }}年{{ Number(month.slice(5)) }}月 ▾</text></view></FieldPicker>
      <button class="month-arrow month-next" :disabled="loading" :aria-label="mode === 'week' ? '下一周' : '下个月'" @touchstart="clearTapGuard" @click="tapArrow(1)">›</button>
    </view>
    <view class="row calendar-mode">
      <button :class="mode === 'month' ? 'calendar-mode-button mode-selected' : 'calendar-mode-button'" @click="mode = 'month'">月历</button>
      <button :class="mode === 'week' ? 'calendar-mode-button mode-selected' : 'calendar-mode-button'" @click="mode = 'week'">所选周</button>
    </view>
    <view class="calendar-panel">
    <view class="month-swipe-zone" @touchstart="startMonthSwipe" @touchmove="monthSwipe.move" @touchend="monthSwipe.end" @touchcancel="monthSwipe.cancel">

    <view class="month-body">
    <view class="calendar-grid spaced"><text v-for="label in labels" :key="label" class="weekday">{{ label }}</text></view>
    <view class="calendar-clip calendar-size" :style="{ height: (cells.length / 7 * 42) + 'px' }">
    <view :class="moving ? 'calendar-grid' : 'calendar-grid calendar-motion'" :style="{ opacity: moving ? 0.7 : 1 }">
      <view v-for="(cell, index) in cells" :key="index" class="day-cell">
        <view v-if="cell.date.length > 0" role="button" :class="['day-button', cell.date === selected ? 'selected-day' : '', cell.date === asOf ? 'today-cell' : '']" :aria-label="cell.date" @click="tapDay(cell.date)">
          <text :class="cell.date.startsWith(month) ? 'day-number' : 'day-number adjacent-day'">{{ Number(cell.date.slice(8)) }}</text>
          <text v-if="cell.label" class="calendar-label">{{ cell.label }}</text>
          <view class="day-markers">
            <view v-if="cell.label" class="day-marker plan-marker" />
            <view v-if="cell.hasActivity" class="day-marker activity-marker" />
          </view>
        </view>
      </view>
    </view>
    </view>
    </view>

    </view>
    <view class="calendar-legend">
      <view class="legend-key"><view class="day-marker plan-marker legend-marker" /><text class="muted">有计划</text></view>
      <view class="legend-key"><view class="day-marker activity-marker legend-marker" /><text class="muted">有活动</text></view>
    </view>
    </view>
    <view v-if="summary != null" class="summary-panel">
      <text class="item-title">本月概览</text>
      <view class="summary-grid">
        <view class="summary-stat"><text class="muted">计划跑量</text><text class="summary-value">{{ metric(summary.planned_distance_km, '公里') }}</text></view>
        <view class="summary-stat"><text class="muted">实际跑量</text><text class="summary-value">{{ metric(summary.actual_distance_km, '公里') }}</text></view>
        <view class="summary-stat"><text class="muted">里程完成率</text><text class="summary-value">{{ Number(summary.planned_distance_km) > 0 ? percent(summary.completion_rate) : '—' }}</text></view>
      </view>
      <text class="muted">完成 {{ summary.completed_days }} 天 · 未完成 {{ summary.missed_days }} 天</text>
    </view>
    <view class="calendar-day-detail">
      <text class="item-title">{{ selected }} · 当天详情</text>
      <text v-if="selectedDays.length === 0" class="muted">暂无这一天的记录。</text>
      <view v-for="(day, index) in selectedDays" :key="index" class="calendar-detail">
        <view class="day-detail-row"><text class="label">计划内容</text><text v-if="status(day.status_normalized)" class="badge day-symbol">{{ status(day.status_normalized) }} {{ statusText(day.status_normalized) }}</text></view>
        <view v-if="orderedSessions(day).length > 1">
          <view v-for="session in orderedSessions(day)" :key="session.planned_workout_id" class="calendar-session">
            <text class="label">第 {{ session.session_index }} 堂</text>
            <text class="body">{{ session.planned_content }}</text>
            <text v-if="session.planned_distance_km != null" class="muted">{{ metric(session.planned_distance_km, '公里') }}</text>
            <text v-if="session.target_pace_text" class="muted">目标配速 {{ session.target_pace_text }}</text>
            <button class="secondary" @click="emit('editLog', session.planned_workout_id)">编辑第 {{ session.session_index }} 堂日志</button>
          </view>
          <text class="label spaced">{{ summarySessionLabel(day) }}</text>
        </view>
        <view v-else>
          <text class="body">{{ day.planned_workout_id == null ? '无训练计划' : day.planned_content || '计划内容暂无' }}</text>
          <text v-if="day.planned_distance_km != null" class="muted">{{ planLabel(day.main_type) }} · {{ metric(day.planned_distance_km, '公里') }}</text>
        </view>
        <view class="summary-grid spaced">
          <view class="summary-metric"><text class="muted">实际距离</text><text class="summary-value">{{ metric(day.actual_distance_km, '公里') }}</text></view>
          <view class="summary-metric"><text class="muted">平均配速</text><text class="summary-value">{{ pace(day.avg_pace_seconds_per_km) }}</text></view>
          <view class="summary-metric"><text class="muted">平均心率</text><text class="summary-value">{{ metric(day.avg_heart_rate, '次/分') }}</text></view>
          <view class="summary-metric"><text class="muted">用力程度</text><text class="summary-value">{{ effort(day.rpe) }}</text></view>
        </view>
        <text v-if="day.review_note" class="body spaced">{{ day.review_note }}</text>
        <button v-if="day.planned_workout_id != null && orderedSessions(day).length < 2" class="primary" @click="editDay(day)">编辑日志</button>
      </view>
    </view>
  </view>
</template>
<script setup lang="ts">
import FieldPicker from '../../components/common/FieldPicker.vue'
import { computed, ref, watch, onUnmounted } from 'vue'
import { dateOffset, weekStart, metric, pace, effort } from '../../utils/display'
import { swipeHandlers, type TouchInput } from '../../utils/swipe'
import type { CalendarDay, CalendarSession, CalendarSummary } from '../../types/calendar'
interface Cell { date: string; label: string; hasActivity: boolean }
const props = defineProps<{ month: string; days: CalendarDay[]; asOf: string; loading?: boolean; summary?: CalendarSummary }>()
const emit = defineEmits<{ (event: 'monthChange', delta: number): void; (event: 'monthSelect', month: string): void; (event: 'dateSelect', date: string): void; (event: 'editLog', id: number): void }>()

function pickMonth(event: { detail: { value: string } }): void {
  const month = event.detail.value.slice(0, 7)
  if (!props.loading && month !== props.month && /^\d{4}-(0[1-9]|1[0-2])$/.test(month)) {
    pendingDay = ''; emit('monthSelect', month)
  }
}
function editDay(day: CalendarDay): void { if (day.planned_workout_id != null) emit('editLog', day.planned_workout_id) }
function orderedSessions(day: CalendarDay): CalendarSession[] {
  const sessions = day.sessions
  if (sessions == null) return []
  return sessions.slice().sort((a, b) => a.session_index - b.session_index)
}
function summarySessionLabel(day: CalendarDay): string {
  const session = orderedSessions(day).find(item => item.planned_workout_id === day.planned_workout_id)
  return session == null ? '日历记录' : '第 ' + session.session_index + ' 堂实际记录'
}
function percent(value: number | string): string { return metric(Number(value) * 100, '%') }
function status(value?: string): string {
  if (value === 'completed_normal' || value === 'completed_high') return '✓'
  if (value === 'completed_adjusted') return '◐'
  if (value === 'missed' || value === 'skipped') return '×'
  if (value === 'rest' || value === 'rest_or_cancelled') return '休'
  return ''
}
function statusText(value?: string): string {
  const symbol = status(value)
  return symbol === '✓' ? '已完成' : symbol === '◐' ? '调整完成' : symbol === '×' ? '未完成' : symbol === '休' ? '休息' : ''
}
const mode = ref('month'); const selected = ref(''); const labels = ['一', '二', '三', '四', '五', '六', '日']
const moving = ref(false)
let timer: ReturnType<typeof setTimeout> | null = null
let pendingDay = ''
let ignoreTapUntil = 0
function reveal(): void {
  if (timer != null) clearTimeout(timer)
  moving.value = true
  timer = setTimeout(() => { moving.value = false; timer = null }, 30)
}
onUnmounted(() => { if (timer != null) clearTimeout(timer) })
function flipMonth(delta: number): void {
  if (props.loading) return
  pendingDay = ''
  if (mode.value === 'week' && selected.value) {
    const target = dateOffset(selected.value, delta * 7)
    if (target.startsWith(props.month)) { selected.value = target; return }
    pendingDay = target
  }
  emit('monthChange', delta)
}
function tapArrow(delta: number): void { if (Date.now() >= ignoreTapUntil) flipMonth(delta) }
function clearTapGuard(): void { ignoreTapUntil = 0 }
function tapDay(day: string): void {
  if (props.loading || Date.now() < ignoreTapUntil) return
  if (day.startsWith(props.month)) selected.value = day
  else { pendingDay = day; emit('monthSelect', day.slice(0, 7)) }
}
const monthSwipe = swipeHandlers(delta => {
  // Native click can still be emitted after a drag inside a control.
  ignoreTapUntil = Date.now() + 250
  flipMonth(delta)
})
function startMonthSwipe(event: TouchInput): void {
  ignoreTapUntil = 0
  monthSwipe.start(event)
}
watch(() => props.month, (month: string) => {
  selected.value = pendingDay.startsWith(month) && pendingDay.length === 10 ? pendingDay : props.asOf.startsWith(month) ? props.asOf : month + '-01'
  pendingDay = ''
}, { immediate: true })
watch(() => [props.month, mode.value, mode.value === 'week' && selected.value ? weekStart(selected.value) : ''].join('/'), reveal)
const selectedDays = computed(() => props.days.filter((day: CalendarDay) => day.date === selected.value))
watch(selected, (date: string) => { if (date) emit('dateSelect', date) }, { immediate: true })
function planLabel(value: string | null): string {
  const labels: Record<string,string> = { easy:'轻松', easy_with_speed:'轻松＋', recovery:'恢复', long:'长跑', long_run:'长跑', tempo:'节奏', threshold:'阈值', interval:'间歇', interval_speed:'间歇', race:'比赛', mixed:'混合', rest:'休息' }
  return labels[(value || '').toLowerCase()] || '计划'
}
const cells = computed((): Cell[] => {
  if (!/^\d{4}-(0[1-9]|1[0-2])$/.test(props.month)) return []
  const first = props.month + '-01'; const result: Cell[] = []
  const start = mode.value === 'week' ? weekStart(selected.value || first) : weekStart(first)
  const [year, monthNumber] = props.month.split('-').map(Number)
  const next = new Date(Date.UTC(year, monthNumber, 1)).toISOString().slice(0, 10)
  const count = mode.value === 'week' ? 7 : Math.ceil((Date.parse(next + 'T00:00:00Z') - Date.parse(start + 'T00:00:00Z')) / 604800000) * 7
  for (let index = 0; index < count; index++) {
    const date = dateOffset(start, index)
    const plan = props.days.find((day: CalendarDay) => day.date === date)
    const label = plan?.planned_workout_id != null ? planLabel(plan.main_type) : ''
    const hasActivity = plan?.has_garmin_activity === true || Number(plan?.actual_distance_km ?? 0) > 0
    result.push({ date: mode.value === 'week' || date.startsWith(props.month) ? date : '', label, hasActivity })
  }
  return result
})
</script>
<style scoped>
.card { background-color:var(--tone-surface); border-color:var(--tone-line); }
.item-title,.body { color:var(--tone-text); }
.muted,.label { color:var(--tone-muted); }
.badge,.small-button { color:var(--tone-accent); background-color:var(--tone-control); }
.is-selected { color:var(--tone-accent); background-color:var(--tone-active); }
.calendar-toolbar { display:flex; flex-direction:row; align-items:center; justify-content:space-between; margin:0 0 4px; }
.month-picker { padding:8px 10px; }
.calendar-month { font-size:17px; font-weight:700; color:var(--tone-text); }
.calendar-mode { display:flex; flex-direction:row; align-items:center; justify-content:center; margin-bottom:10px; }
.calendar-mode-button { width:80px; flex-shrink:0; padding:0 8px; margin:0 3px; border:0; line-height:36px; font-size:13px; color:var(--tone-muted); background-color:transparent; }
.mode-selected { color:var(--tone-primary); background-color:var(--tone-primary-soft); border-radius:8px; }
.calendar-panel { padding: 10px 10px 12px; border-radius: 14px; border: 1px solid; border-color: var(--tone-line); background-color: var(--tone-surface); margin-bottom: 10px; }
.summary-panel,.calendar-day-detail { border-radius: 14px; border: 1px solid; border-color: var(--tone-line); background-color: var(--tone-surface); padding: 14px 15px; margin-bottom: 10px; }
.summary-stat { flex: 1; min-width: 0; padding: 4px 0; }
.adjacent-day { color: var(--tone-muted); opacity: 0.55; }
.summary-grid { display: flex; flex-direction: row; flex-wrap: wrap; justify-content: space-between; }
.summary-metric { width: 48%; box-sizing: border-box; padding: 10px 11px; margin-top: 6px; border-radius: 10px; background-color: var(--tone-soft); }
.summary-value { font-size: 15px; font-weight: 700; color: var(--tone-metric); margin-top: 3px; font-variant-numeric: tabular-nums; }
.summary-toggle { margin-bottom: 6px; }
.calendar-session { border-bottom: 1px solid; border-bottom-color: var(--tone-line); padding: 8px 0; }
.month-swipe-zone { display: flex; flex-direction: row; align-items: center; }
.month-body { flex: 1; min-width: 0; }
.calendar-clip { overflow: hidden; }
.calendar-motion { transition-property: opacity; transition-duration: 180ms; transition-timing-function: ease-out; }
.calendar-size { transition-property: height; transition-duration: 220ms; transition-timing-function: ease-out; }
.month-arrow { width: 32px; height: 40px; line-height: 40px; flex-shrink: 0; padding: 0; margin: 0; border: 0; border-radius: 10px; color: var(--tone-brand); background-color: var(--tone-control); font-size: 20px; }
.calendar-grid { display: flex; flex-direction: row; flex-wrap: wrap; }
.weekday { width: 14.28%; text-align: center; color: var(--tone-muted); font-size: 11px; font-weight: 600; margin-bottom: 8px; }
.day-cell { display: flex; flex-direction: column; align-items: center; width: 14.28%; height: 42px; }
.day-button { width: 94%; height: 39px; padding: 2px 0; margin: 0; border: 1px solid transparent; border-radius: 9px; display: flex; flex-direction: column; align-items: center; }
.day-markers { display: flex; flex-direction: column; align-items: center; height: 14px; }
.day-marker { width: 16px; height: 3px; border-radius: 2px; margin: 2px 0 0; }
.plan-marker { background-color: var(--tone-plan); }
.activity-marker { background-color: var(--tone-activity); }
.calendar-legend { display: flex; flex-direction: row; justify-content: center; margin-top: 8px; }
.legend-key { display: flex; flex-direction: row; align-items: center; margin: 0 8px; }
.legend-marker { margin-right: 5px; }
.day-number { font-size: 14px; font-weight: 650; color: var(--tone-text); font-variant-numeric: tabular-nums; }
.today-cell { border-color: var(--tone-brand); }
.selected-day { border-color: var(--tone-brand); background-color: var(--tone-blue-soft); }
.calendar-detail { display: flex; flex-direction: column; }
.day-detail-row { display:flex; flex-direction:row; align-items:center; justify-content:space-between; }
/* #ifdef H5 */
@media (min-width:768px) {
  .calendar-workspace .day-cell { height: 78px; }
  .calendar-workspace .day-button { height: 74px; padding: 7px 4px; }
  .calendar-workspace .calendar-label { display:block; line-height:18px; flex-shrink:0; }
  .calendar-workspace .calendar-size { height:auto!important; }
}
/* #endif */
</style>
