<template>
  <view class="calendar-workspace">
    <!-- Left Card: Month Grid -->
    <view class="calendar-panel">
      <view class="calendar-toolbar">
        <view class="month-nav">
          <button
            class="month-arrow"
            :disabled="loading"
            :aria-label="mode === 'week' ? '上一周' : '上个月'"
            @touchstart="clearTapGuard"
            @click="tapArrow(-1)"
          >
            <AppIcon name="back" :size="16" :color="accentInk" />
          </button>
          <FieldPicker mode="date" fields="month" label="选择月份" :value="month" :disabled="loading" @change="pickMonth">
            <view class="month-picker">
              <text class="calendar-month">{{ month.slice(0, 4) }}年{{ Number(month.slice(5)) }}月 ▾</text>
            </view>
          </FieldPicker>
          <button
            class="month-arrow"
            :disabled="loading"
            :aria-label="mode === 'week' ? '下一周' : '下个月'"
            @touchstart="clearTapGuard"
            @click="tapArrow(1)"
          >
            <AppIcon name="right" :size="16" :color="accentInk" />
          </button>
        </view>

        <view class="seg-bar cal-mode-seg">
          <view class="seg-pill" :style="{ width: 'calc((100% - 8px) / 2)', transform: mode === 'week' ? 'translateX(100%)' : 'translateX(0)' }" />
          <button :class="['seg-item', { active: mode === 'month' }]" @click="mode = 'month'">月历</button>
          <button :class="['seg-item', { active: mode === 'week' }]" @click="mode = 'week'">所选周</button>
        </view>
      </view>

      <view class="month-swipe-zone" @touchstart="startMonthSwipe" @touchmove="monthSwipe.move" @touchend="monthSwipe.end" @touchcancel="monthSwipe.cancel">
        <view class="month-body">
          <view class="calendar-grid weekday-row">
            <text v-for="label in labels" :key="label" class="weekday">{{ label }}</text>
          </view>
          <view class="calendar-clip calendar-size" :style="{ height: (cells.length / 7 * 48) + 'px' }">
            <view :class="moving ? 'calendar-grid' : 'calendar-grid calendar-motion'" :style="{ opacity: moving ? 0.65 : 1 }">
              <view v-for="(cell, index) in cells" :key="index" class="day-cell">
                <view
                  v-if="cell.date.length > 0"
                  role="button"
                  :class="['day-button', { 'selected-day': cell.date === selected, 'today-cell': cell.date === asOf }]"
                  :aria-label="cell.date"
                  @click="tapDay(cell.date)"
                >
                  <text :class="['day-number', { 'adjacent-day': !cell.date.startsWith(month) }]">{{ Number(cell.date.slice(8)) }}</text>
                  <text v-if="cell.label" class="calendar-label">{{ cell.label }}</text>
                  <view class="day-markers">
                    <view v-if="cell.label" :class="['day-marker', cell.isRest ? 'rest-marker' : 'plan-marker']" />
                    <view v-if="cell.hasActivity" class="day-marker activity-marker" />
                  </view>
                </view>
              </view>
            </view>
          </view>
        </view>
      </view>

      <view class="calendar-legend">
        <view class="legend-key"><view class="legend-dot activity-marker" /><text class="muted">有实际活动</text></view>
        <view class="legend-key"><view class="legend-dot plan-marker" /><text class="muted">有正式计划</text></view>
        <view class="legend-key"><view class="legend-dash" /><text class="muted">休息日</text></view>
      </view>
    </view>

    <!-- Right Rail: Month Summary + Selected Day Detail + Slotted Day Activities -->
    <view class="calendar-side">
      <view v-if="summary != null" class="summary-panel">
        <view class="summary-head">
          <text class="item-title">本月概览</text>
          <text class="muted">训练 {{ summaryTrainingDays }} 天 · {{ summaryTotalActivities }} 条活动</text>
        </view>
        <view class="summary-kpi-row">
          <view class="summary-stat">
            <text class="muted">实际跑量</text>
            <text class="summary-big accent">{{ metric(summary.actual_distance_km) }}<text class="unit">km</text></text>
          </view>
          <view class="summary-stat">
            <text class="muted">计划跑量</text>
            <text class="summary-big">{{ metric(summary.planned_distance_km) }}<text class="unit">km</text></text>
          </view>
          <view class="summary-stat">
            <text class="muted">课表完成</text>
            <text class="summary-big">{{ summaryPlannedLabel }}</text>
          </view>
        </view>
      </view>

      <view :key="selected" class="calendar-day-detail cal-detail-fade">
        <view class="detail-head">
          <text class="item-title">{{ selected }}</text>
          <text class="muted">当天详情</text>
        </view>
        <text v-if="selectedDays.length === 0" class="muted">暂无这一天的记录。</text>
        <view v-for="(day, index) in selectedDays" :key="index" class="calendar-detail">
          <view class="day-detail-row">
            <text class="label">计划内容</text>
            <text v-if="dayStatusBadge(day)" :class="['status-pill', dayStatusTone(day)]">
              {{ dayStatusBadge(day) }}
            </text>
          </view>
          <view v-if="orderedSessions(day).length > 1">
            <view v-for="session in orderedSessions(day)" :key="session.planned_workout_id" class="calendar-session">
              <text class="label">第 {{ session.session_index }} 堂</text>
              <text class="body">{{ session.planned_content }}</text>
              <text v-if="session.planned_distance_km != null" class="muted">{{ metric(session.planned_distance_km, ' km') }}</text>
              <text v-if="session.target_pace_text" class="muted">目标配速 {{ session.target_pace_text }}</text>
              <button class="secondary" @click="emit('editLog', session.planned_workout_id)">编辑第 {{ session.session_index }} 堂日志</button>
            </view>
            <text class="label spaced">{{ summarySessionLabel(day) }}</text>
          </view>
          <view v-else>
            <text class="plan-body">{{ dayTitle(day) }}</text>
            <text v-if="day.planned_distance_km != null" class="muted">{{ planLabel(day.main_type) }} · {{ metric(day.planned_distance_km, ' km') }}</text>
            <text v-else-if="!day.has_plan && day.planned_workout_id == null && hasActualActivity(day) && day.activity_summary" class="muted spaced">计划外活动：{{ day.activity_summary }}</text>
          </view>
          <view class="metric-grid-2">
            <view class="summary-metric"><text class="muted">实际距离</text><text class="summary-value">{{ metric(day.actual_distance_km, ' km') }}</text></view>
            <view class="summary-metric"><text class="muted">平均配速</text><text class="summary-value">{{ pace(day.avg_pace_seconds_per_km) }}</text></view>
            <view class="summary-metric"><text class="muted">平均心率</text><text class="summary-value">{{ metric(day.avg_heart_rate, ' bpm') }}</text></view>
            <view class="summary-metric"><text class="muted">用力程度</text><text class="summary-value">{{ effort(day.rpe) }}</text></view>
          </view>
          <text v-if="day.review_note" class="body spaced">{{ day.review_note }}</text>
          <button v-if="day.planned_workout_id != null && orderedSessions(day).length < 2" class="primary cal-edit-btn" @click="editDay(day)">编辑日志</button>
        </view>
      </view>

      <!-- Slotted Selected Day Activities -->
      <slot name="day-activities" />
    </view>
  </view>
</template>

<script setup lang="ts">
import FieldPicker from '../../components/common/FieldPicker.vue'
import AppIcon from '../../components/common/AppIcon.vue'
import { themeTokens } from '../../services/theme'
import { computed, ref, watch, onUnmounted } from 'vue'
import { dateOffset, weekStart, metric, pace, effort } from '../../utils/display'
import { swipeHandlers, type TouchInput } from '../../utils/swipe'
import type { CalendarDay, CalendarSession, CalendarSummary } from '../../types/calendar'

interface Cell { date: string; label: string; isRest: boolean; hasActivity: boolean }

const props = defineProps<{ month: string; days: CalendarDay[]; asOf: string; loading?: boolean; summary?: CalendarSummary }>()
const emit = defineEmits<{
  (event: 'monthChange', delta: number): void
  (event: 'monthSelect', month: string): void
  (event: 'dateSelect', date: string): void
  (event: 'editLog', id: number): void
}>()

const accentInk = computed(() => themeTokens.value['--a'])

function pickMonth(event: { detail: { value: string } }): void {
  const month = event.detail.value.slice(0, 7)
  if (!props.loading && month !== props.month && /^\d{4}-(0[1-9]|1[0-2])$/.test(month)) {
    pendingDay = ''
    emit('monthSelect', month)
  }
}
function editDay(day: CalendarDay): void { if (day.planned_workout_id != null) emit('editLog', day.planned_workout_id) }
function orderedSessions(day: CalendarDay): CalendarSession[] {
  const sessions = day.sessions
  if (sessions == null) return []
  return sessions.slice().sort((a, b) => a.session_index - b.session_index)
}
function summarySessionLabel(day: CalendarDay): string {
  const session = orderedSessions(day).find((item) => item.planned_workout_id === day.planned_workout_id)
  return session == null ? '日历记录' : '第 ' + session.session_index + ' 堂实际记录'
}
function percent(value: number | string): string { return metric(Number(value) * 100, '%') }
function isConfirmedRest(day?: CalendarDay): boolean {
  if (!day) return false
  if (day.day_state) return day.day_state === 'confirmed_rest'
  return day.has_confirmed_rest === true || (day.planned_workout_id != null && (day.main_type || '').toLowerCase() === 'rest')
}
function hasActualActivity(day?: CalendarDay): boolean {
  if (!day) return false
  return (day.actual_activity_count ?? 0) > 0 || day.has_garmin_activity === true || Number(day.actual_distance_km ?? 0) > 0 || day.day_state === 'unplanned_activity'
}
const summaryTrainingDays = computed(() => {
  if (props.summary?.training_days != null) return props.summary.training_days
  return props.days.filter((d) => hasActualActivity(d)).length
})
const summaryTotalActivities = computed(() => {
  if (props.summary?.total_activities != null) return props.summary.total_activities
  return props.days.reduce((acc, d) => acc + (d.actual_activity_count ?? (hasActualActivity(d) ? 1 : 0)), 0)
})
const summaryPlannedLabel = computed(() => {
  const s = props.summary
  if (!s) return '—'
  if (s.planned_days != null && s.planned_days > 0) return (s.planned_completed_days ?? s.completed_days) + '/' + s.planned_days
  if (Number(s.planned_distance_km) > 0) return percent(s.completion_rate)
  return s.completed_days + ' 天'
})

function dayTitle(day: CalendarDay): string {
  if (day.has_plan || day.planned_workout_id != null) return day.planned_content || '计划内容暂无'
  if (isConfirmedRest(day)) return '已确认休息日'
  return '当日无正式训练计划'
}
function dayStatusBadge(day: CalendarDay): string {
  if (day.day_state === 'no_plan_no_record') return '无记录'
  if (day.day_state === 'unplanned_activity') return '计划外活动'
  if (day.day_state === 'confirmed_rest') return '休 · 休息日'
  if (day.day_state === 'planned_completed') return '✓ 已完成'
  if (day.day_state === 'planned_partial') return '◐ 调整完成'
  if (day.day_state === 'planned_missed') return '× 未完成'
  if (day.day_state === 'planned_upcoming') return '待执行'
  const s = status(day.status_normalized)
  if (!s) return ''
  if (s === '休' && !isConfirmedRest(day)) return '无记录'
  return s + ' ' + statusText(day.status_normalized)
}
function dayStatusTone(day: CalendarDay): string {
  if (day.day_state === 'planned_completed' || day.day_state === 'unplanned_activity') return 'tone-ok'
  if (day.day_state === 'planned_partial') return 'tone-warn'
  if (day.day_state === 'planned_missed') return 'tone-err'
  if (day.day_state === 'no_plan_no_record' || day.day_state === 'confirmed_rest' || day.day_state === 'planned_upcoming') return ''
  return statusTone(day.status_normalized)
}
function status(value?: string): string {
  if (value === 'completed_normal' || value === 'completed_high') return '✓'
  if (value === 'completed_adjusted') return '◐'
  if (value === 'missed' || value === 'skipped') return '×'
  if (value === 'rest' || value === 'rest_or_cancelled') return '休'
  return ''
}
function statusTone(value?: string): string {
  if (value === 'completed_normal' || value === 'completed_high') return 'tone-ok'
  if (value === 'completed_adjusted') return 'tone-warn'
  if (value === 'missed' || value === 'skipped') return 'tone-err'
  return ''
}
function statusText(value?: string): string {
  const symbol = status(value)
  return symbol === '✓' ? '已完成' : symbol === '◐' ? '调整完成' : symbol === '×' ? '未完成' : symbol === '休' ? '休息' : ''
}

const mode = ref<'month' | 'week'>('month')
const selected = ref('')
const labels = ['一', '二', '三', '四', '五', '六', '日']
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
const monthSwipe = swipeHandlers((delta) => {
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
const selectedDays = computed(() => props.days.filter((day) => day.date === selected.value))
watch(selected, (date: string) => { if (date) emit('dateSelect', date) }, { immediate: true })

function planLabel(value: string | null): string {
  const map: Record<string, string> = {
    easy: '轻松', easy_with_speed: '轻松＋', recovery: '恢复', long: '长跑', long_run: '长跑',
    tempo: '节奏', threshold: '阈值', interval: '间歇', interval_speed: '间歇', race: '比赛', mixed: '混合', rest: '休息',
  }
  return map[(value || '').toLowerCase()] || '计划'
}

const cells = computed((): Cell[] => {
  if (!/^\d{4}-(0[1-9]|1[0-2])$/.test(props.month)) return []
  const first = props.month + '-01'
  const result: Cell[] = []
  const start = mode.value === 'week' ? weekStart(selected.value || first) : weekStart(first)
  const [year, monthNumber] = props.month.split('-').map(Number)
  const next = new Date(Date.UTC(year, monthNumber, 1)).toISOString().slice(0, 10)
  const count =
    mode.value === 'week'
      ? 7
      : Math.ceil((Date.parse(next + 'T00:00:00Z') - Date.parse(start + 'T00:00:00Z')) / 604800000) * 7
  for (let index = 0; index < count; index++) {
    const date = dateOffset(start, index)
    const plan = props.days.find((day) => day.date === date)
    const isRest = isConfirmedRest(plan)
    const hasActivity = hasActualActivity(plan)
    const label = plan?.planned_workout_id != null ? planLabel(plan.main_type) : isRest ? '休' : ''
    result.push({ date: mode.value === 'week' || date.startsWith(props.month) ? date : '', label, isRest, hasActivity })
  }
  return result
})
</script>

<style scoped>
.calendar-workspace {
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.calendar-panel,
.summary-panel,
.calendar-day-detail {
  border-radius: var(--gl-radius);
  border: 1px solid var(--edge);
  background-color: var(--paper);
  padding: 16px;
  box-shadow: var(--sh);
}
.calendar-side {
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.calendar-toolbar {
  display: flex;
  flex-direction: row;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 10px;
  padding-bottom: 12px;
  border-bottom: 1px solid var(--rule);
  margin-bottom: 12px;
}
.month-nav {
  display: flex;
  flex-direction: row;
  align-items: center;
  gap: 6px;
}
.month-arrow {
  width: 34px;
  height: 34px;
  margin: 0;
  padding: 0;
  border: 0;
  border-radius: 10px;
  background-color: var(--wash);
  display: flex;
  align-items: center;
  justify-content: center;
}
.month-picker {
  padding: 4px 8px;
}
.calendar-month {
  font-size: 16px;
  font-weight: 750;
  color: var(--ink);
  white-space: nowrap;
}
.cal-mode-seg {
  min-width: 140px;
}
.cal-mode-seg .seg-item {
  height: 30px;
  line-height: 30px;
  padding: 0 12px;
  font-size: 12.5px;
}
.month-swipe-zone { display: flex; flex-direction: row; align-items: center; }
.month-body { flex: 1; min-width: 0; }
.calendar-clip { overflow: hidden; }
.calendar-motion { transition: opacity 180ms ease-out; }
.calendar-size { transition: height 220ms ease-out; }
.calendar-grid { display: flex; flex-direction: row; flex-wrap: wrap; }
.weekday-row { margin-bottom: 6px; }
.weekday { width: 14.28%; text-align: center; color: var(--dim); font-size: 11.5px; font-weight: 600; }
.day-cell { display: flex; flex-direction: column; align-items: center; width: 14.28%; height: 48px; padding: 2px; }
.day-button {
  width: 100%;
  height: 100%;
  padding: 4px 2px;
  border: 1.5px solid transparent;
  border-radius: 12px;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 2px;
  cursor: pointer;
  transition: background-color 0.18s var(--gl-curve), border-color 0.18s ease, opacity 0.14s ease, box-shadow 0.2s var(--gl-curve);
}
.day-button:active { opacity: 0.86; }
.day-number { font-size: 14px; font-weight: 600; color: var(--ink); font-variant-numeric: tabular-nums; line-height: 18px; }
.adjacent-day { color: var(--dim); opacity: 0.45; }
.today-cell { border-color: var(--a); }
.today-cell .day-number { color: var(--a); font-weight: 750; }
.selected-day {
  background-color: var(--vivid);
  border-color: transparent;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.14);
}
.cal-detail-fade {
  animation: mpRiseIn 0.2s var(--gl-curve) both;
}
.selected-day .day-number,
.selected-day .calendar-label {
  color: var(--on) !important;
}
.selected-day .plan-marker,
.selected-day .activity-marker,
.selected-day .rest-marker {
  background-color: var(--on) !important;
  border-color: var(--on) !important;
}
.day-markers { display: flex; flex-direction: row; align-items: center; justify-content: center; gap: 3px; height: 8px; }
.day-marker { width: 5.5px; height: 5.5px; border-radius: 50%; }
.plan-marker { border: 1.4px solid var(--vivid); background-color: transparent; }
.activity-marker { background-color: var(--ok); }
.rest-marker { width: 9px; height: 2px; border-radius: 2px; background-color: var(--dim); }
.calendar-legend {
  display: flex;
  flex-direction: row;
  justify-content: center;
  flex-wrap: wrap;
  gap: 14px;
  margin-top: 12px;
  padding-top: 10px;
  border-top: 1px solid var(--rule);
}
.legend-key { display: flex; flex-direction: row; align-items: center; gap: 5px; }
.legend-dot { width: 6px; height: 6px; border-radius: 50%; }
.legend-dash { width: 10px; height: 2px; border-radius: 2px; background-color: var(--dim); }

.summary-head,
.detail-head {
  display: flex;
  flex-direction: row;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 10px;
}
.summary-kpi-row {
  display: flex;
  flex-direction: row;
  gap: 10px;
}
.summary-stat {
  flex: 1;
  min-width: 0;
  padding: 10px 10px;
  border-radius: 12px;
  background-color: var(--wash);
}
.summary-big {
  display: block;
  font-family: var(--gl-number);
  font-size: 20px;
  font-weight: 800;
  color: var(--ink);
  margin-top: 2px;
  font-variant-numeric: tabular-nums;
}
.summary-big.accent {
  color: var(--a);
}
.calendar-detail { display: flex; flex-direction: column; }
.day-detail-row { display: flex; flex-direction: row; align-items: center; justify-content: space-between; margin-bottom: 4px; }
.plan-body { font-size: 14.5px; font-weight: 650; color: var(--ink); line-height: 22px; }
.status-pill { padding: 3px 9px; border-radius: 999px; font-size: 11px; font-weight: 680; background-color: var(--wash); color: var(--mut); }
.status-pill.tone-ok { background-color: var(--tone-success-bg); color: var(--ok); }
.status-pill.tone-warn { background-color: var(--tone-warning-bg); color: var(--warn); }
.status-pill.tone-err { background-color: var(--tone-danger-bg); color: var(--err); }
.calendar-session { border-bottom: 1px solid var(--rule); padding: 10px 0; }
.metric-grid-2 {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
  margin-top: 12px;
}
.summary-metric {
  padding: 10px 12px;
  border-radius: 12px;
  background-color: var(--wash);
}
.summary-value {
  display: block;
  font-family: var(--gl-number);
  font-size: 16px;
  font-weight: 750;
  color: var(--ink);
  margin-top: 2px;
  font-variant-numeric: tabular-nums;
}
.cal-edit-btn {
  width: 100%;
  max-width: none !important;
  margin-top: 14px;
}

/* #ifdef H5 */
@media (min-width: 768px) {
  .day-cell { height: 70px; }
  .day-button { padding: 6px 4px; gap: 3px; }
  .day-button:not(.selected-day):hover { background-color: var(--wash); }
  .calendar-size { height: auto !important; }
}
@media (min-width: 1024px) {
  .calendar-workspace {
    display: grid;
    grid-template-columns: minmax(0, 1.32fr) minmax(320px, 1fr);
    gap: 18px;
    align-items: start;
  }
  .calendar-panel { padding: 20px; }
  .summary-panel, .calendar-day-detail { padding: 18px 20px; }
}
/* #endif */
</style>
