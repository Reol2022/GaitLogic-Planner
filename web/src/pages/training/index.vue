<template>
  <!-- #ifdef H5 -->
  <DesktopNav active="/pages/training/index" />
  <!-- #endif -->
  <view :class="themeClass" class="screen training-screen" @click="dismissChartSelection">
  <view class="tab-heading"><PageHeader title="训练" /></view>
  <scroll-view @touchstart="navSwipe.start" @touchmove="navSwipe.move" @touchend="navSwipe.end" @touchcancel="navSwipe.cancel" scroll-y class="tab-content">
    <view class="page shell-page">
      <view class="row training-header"><button class="ui-link" @click="platform.navigate('/pages/workspace/resources?kind=workouts')">每日课表</button><button class="ui-link" @click="platform.navigate('/pages/analytics/index')">更多统计 ›</button></view>
      <view class="switcher">
        <button :class="viewMode === 'overview' ? 'switch active' : 'switch'" @click="chooseView('overview')">进度</button>
        <button :class="viewMode === 'calendar' ? 'switch active' : 'switch'" @click="chooseView('calendar')">日历</button>
        <button :class="viewMode === 'records' ? 'switch active' : 'switch'" @click="chooseView('records')">活动</button>
      </view>
      <view v-if="viewMode !== 'calendar'" class="row range-row"><text class="muted">{{ data?.range_start ?? '近' + days + '天' }}{{ data?.range_end ? ' — ' + data.range_end : '' }}</text><view class="row"><button :class="days === 7 ? 'small-button is-selected' : 'small-button'" @click="setRange(7)">7天</button><button :class="days === 28 ? 'small-button is-selected spaced-range' : 'small-button spaced-range'" @click="setRange(28)">28天</button></view></view>
      <view v-if="calendarVisited" v-show="viewMode === 'calendar'">
      <StatePanel :loading="calendarLoading && calendar == null" :error="calendarError" @retry="() => loadCalendar(month)" />
      <PlanCalendar v-if="calendar != null" :month="calendar.month" :days="calendar.days" :summary="calendar.summary" :as-of="trainingAsOf" :loading="calendarLoading" @monthChange="changeMonth" @monthSelect="loadCalendar" @dateSelect="loadDate" @editLog="editLog" />
      <text v-if="selectedDate" class="section-title">当天活动</text>
      <text v-if="dateIsFuture" class="muted">未来日期仅展示计划，不查询实际活动。</text>
      <StatePanel v-else-if="selectedDate" :loading="dateLoading" :error="dateError" :empty="dateTraining != null && dateTraining.items.length === 0" empty-text="当天暂无已归档活动。" @retry="() => loadDate(selectedDate)" />
      <view v-if="dateTraining != null && dateTraining.items.length > 0" class="card">
        <view v-for="(item, index) in dateTraining.items" :key="item.record_ref || String(index)" class="group-activity">
          <view class="row"><text class="item-title">{{ kind(item.actual_training_type, '跑步记录') }}</text><text class="body">{{ metric(item.distance_km, ' 公里') }}</text></view>
          <text class="muted">{{ duration(item.duration_seconds) }} · {{ pace(item.average_pace_seconds_per_km) }}</text>
          <button v-if="item.record_ref != null" class="secondary detail-link" @click="open(item.record_ref)">查看训练详情</button>
        </view>
        <text v-if="dateTraining.next_cursor != null || dateTraining.details_complete === false" class="muted">此处仅显示部分活动，更多见训练列表。</text>
      </view>
      </view><view v-if="viewMode !== 'calendar'" :class="viewMode === 'overview' ? 'progress-grid' : 'activity-list'">
      <StatePanel :loading="loading" :error="error" :empty="viewMode === 'records' && data != null && data.items.length === 0" @retry="() => load(false)" />
      <view v-if="viewMode === 'overview' && data != null" class="mileage-panel chart-panel">
        <view class="progress-heading"><view class="progress-accent" /><text class="mileage-heading">滚动 {{days}} 天跑量</text></view>
        <view class="row mileage-row"><MetricValue :value="metric(data.summary.total_distance_km)" unit="公里" large /><text class="mileage-range">{{days}} 天累计</text></view>
        <StatePanel :loading="seriesLoading" :error="seriesError" :empty="series.length === 0" empty-text="暂无每日跑量数据。" @retry="() => loadSeries(data?.as_of || '')" />
        <SeriesBars v-if="series.length > 0" :items="series" :compact="days === 7" />
      </view>
      <view v-if="viewMode==='overview' && data" class="overview-facts">
        <view class="facts-row">
          <view class="small-stat"><text class="label">训练次数</text><text class="stat-value">{{metric(data.summary.total_sessions,' 次')}}</text></view>
          <view class="small-stat"><text class="label">平均用力程度</text><text class="stat-value">{{metric(averageRpe)}}</text></view>
          <view class="small-stat"><text class="label">RPE 覆盖率</text><text class="stat-value">{{coverageLabel}}</text></view>
        </view>
        <button class="review-link" @click="platform.navigate('/pages/workspace/weekly')"><text>每周复盘</text><text>查看周报告 ›</text></button>
      </view>
      <view v-if="viewMode === 'overview' && trainingAsOf !== ''" class="mileage-panel type-panel">
        <view class="progress-heading"><view class="progress-accent type-accent" /><text class="mileage-heading">训练类型分布</text></view>
        <TrainingTypeDistribution />
      </view>
      <view v-if="viewMode === 'overview' && data != null" class="mileage-panel load-panel">
        <view class="progress-heading"><view class="progress-accent load-accent" /><text class="mileage-heading">负荷</text></view>
        <view class="load-source-row">
          <button class="ui-link" :class="!showNativeLoad ? 'load-source-active' : ''" @click="showNativeLoad = false">GaitLogic sRPE</button>
          <button class="ui-link" :class="showNativeLoad ? 'load-source-active' : ''" @click="showNativeLoad = true">Garmin 原生</button>
        </view>
        <NativeLoadPanel v-if="showNativeLoad" :key="loadIdentity" :as-of="data.as_of" />
        <view v-else>
        <text class="progress-note">sRPE · 训练分钟 × 主观用力评分；未评分的训练不计入。</text>
        <StatePanel :loading="loadLoading" :error="loadError" :empty="loadSeriesPoints.length === 0" empty-text="暂无负荷记录。" @retry="() => loadSeries(data?.as_of || '')" />
        <SeriesBars v-if="loadSeriesPoints.length > 0" :items="loadSeriesPoints" :compact="days === 7" measure="load" line />
        </view>
      </view>
      <view v-if="viewMode === 'overview' && data != null" class="mileage-panel trend-panel">
        <view class="progress-heading"><view class="progress-accent trend-accent" /><text class="mileage-heading">跑量趋势</text></view>
        <view v-if="trendSeries.length > 0" @touchstart.stop="holdProgressGesture"><SeriesTrend :items="trendSeries" /></view>
        <text v-else class="progress-note">暂无可以绘制的跑量走势。</text>
      </view>
      <view v-if="viewMode === 'overview'" class="row shortcuts">
        <view class="shortcut" role="button" @click="chooseView('calendar')"><image class="shortcut-icon" src="/static/navigation/training-active.png" /><text class="shortcut-label">训练日历</text></view>
        <view class="shortcut" role="button" @click="platform.navigate('/pages/workspace/status')"><image class="shortcut-icon" src="/static/tools/pulse.png" /><text class="shortcut-label">训练状态</text></view>
      </view>
      <view v-if="viewMode === 'records'">
      <text v-if="records.length > 0" class="section-title">近{{ days }}天活动</text>
      <view v-for="group in recordGroups" :key="group.date" class="record-card">
        <text class="date-heading">{{ group.date }}</text>
        <view v-for="(item, index) in group.items" :key="item.record_ref || String(index)" class="group-activity activity-card" :aria-label="item.record_ref != null ? '查看训练详情' : '训练记录'" @click="openRecord(item.record_ref)">
        <view class="row activity-heading"><view class="activity-mark" /><view class="col activity-name"><text class="item-title activity-title">{{ kind(item.actual_training_type, '跑步记录') }}</text></view><MetricValue :value="metric(item.distance_km)" unit="公里" /></view>
        <view class="row activity-stats">
          <view class="col"><text class="muted">用时</text><text class="body">{{ duration(item.duration_seconds) }}</text></view>
          <view class="col"><text class="muted">平均配速</text><text class="body">{{ pace(item.average_pace_seconds_per_km) }}</text></view>
          <view class="col"><text class="muted">平均心率</text><text class="body">{{ metric(item.average_heart_rate, ' 次/分') }}</text></view>
        </view>
        <view class="row"><text class="muted">{{ sourceLabel(item.source) }}{{ item.planned_training_type ? ' · 计划：' + kind(item.planned_training_type, '未分类') : '' }}</text><text v-if="item.record_ref != null" class="muted">›</text></view>
        </view>
      </view>
      <button v-if="data != null && data.next_cursor != null" :disabled="loading" class="secondary" @click="load(true)">加载更多记录</button>
      <text v-if="data != null && data.details_complete === false" class="muted spaced">详情尚不完整；已显示记录不能代表所有训练。</text>
      </view>
      </view>
    </view>
  </scroll-view>
  </view>
</template>
<script setup lang="ts">
// #ifdef H5
import DesktopNav from '../../components/common/DesktopNav.vue'
// #endif
import MetricValue from '../../components/common/MetricValue.vue'
import PageHeader from '../../components/common/PageHeader.vue'
import { useTheme } from '../../services/theme'
import { dismissChartSelection } from '../../services/chart-selection'
import { computed, ref } from 'vue'
import { onShow, onHide, onUnload } from '@dcloudio/uni-app'
import { api, auth, requireAuth, platform } from '../../services/runtime'
import { tabSwipe } from '../../utils/swipe'
import { trainingDetailPage } from '../../utils/training-ref'
import { interaction } from '../../utils/interaction-trace'
import { VisitFreshness } from '../../services/visit-freshness'
import { metric, pace, duration, sourceLabel, dateOffset } from '../../utils/display'
import StatePanel from '../../components/common/StatePanel.vue'
import SeriesBars from '../../components/charts/SeriesBars.vue'
import SeriesTrend from '../../components/charts/SeriesTrend.vue'
import TrainingTypeDistribution from '../../components/charts/TrainingTypeDistribution.vue'
import NativeLoadPanel from '../../components/charts/NativeLoadPanel.vue'
import PlanCalendar from '../../components/training/PlanCalendar.vue'
import type { TrainingCalendar } from '../../types/calendar'
interface RecordItem { record_ref: string | null; date: string; distance_km: number | null; duration_seconds: number | null; average_pace_seconds_per_km: number | null; average_heart_rate: number | null; actual_training_type: string | null; planned_training_type: string | null; source: string }
interface Training { as_of: string; range_start: string | null; range_end: string | null; items: RecordItem[]; summary: { total_distance_km: number | null; total_sessions: number }; details_complete: boolean | null; next_cursor: string | null }
type TrainingView = 'overview' | 'records' | 'calendar'
const viewMode = ref<TrainingView>('overview')
const showNativeLoad = ref(false)
const loadIdentity = ref(0)
function holdProgressGesture(): void {}
const calendarVisited = ref(false)
const visits = new VisitFreshness(45000)
let pageEpoch = -1
let refreshCalendarOnReturn = false
function sameEpoch(): boolean { return pageEpoch === auth.epoch() }
function chooseView(next: TrainingView): void {
  interaction('training', 'tap', next)
  viewMode.value = next
  if (next === 'calendar') {
    calendarVisited.value = true
    if (calendar.value == null) void loadCalendar(month.value || trainingAsOf.value.slice(0, 7))
  }
  interaction('training', 'shown', next)
}
const days = ref(7)
type Insights={recent_training:{average_rpe_7d:number|null;average_rpe_28d:number|null};data_quality:{rpe_coverage_7d:number;rpe_coverage_28d:number}}
const insights=ref<Insights>()
const averageRpe=computed(()=>days.value===7?insights.value?.recent_training.average_rpe_7d:insights.value?.recent_training.average_rpe_28d)
const coverageLabel=computed(()=>{
  const ratio=days.value===7?insights.value?.data_quality.rpe_coverage_7d:insights.value?.data_quality.rpe_coverage_28d
  return ratio!=null && data.value?.summary.total_sessions ? Math.round(100*ratio)+'%' : '暂无'
})
let cancelInsights:(()=>void)|undefined
async function loadInsights(run:number){
 try{
   const req=api.get<{snapshot:Insights}>('/runner-state/current')
   cancelInsights=()=>req.cancel()
   const response=await req.promise
   if(run===generation && sameEpoch())insights.value=response.snapshot
 }catch{if(run===generation)insights.value=undefined}
}
function setRange(next: number): void {
  interaction('training', 'tap', next === 7 ? '7d' : '28d')
  if (days.value === next || !sameEpoch()) return
  stop(); visits.clear()
  days.value = next; data.value = null; records.value = []; series.value = []
  stopCharts(); loadSeriesPoints.value = []; loadResolved = false
  void load(false)
}
function kind(value: string | null, fallback: string): string {
  const names: Record<string,string> = { easy: '轻松跑', easy_with_speed: '轻松跑+加速', long: '长距离', long_run: '长距离', tempo: '节奏跑', threshold: '阈值跑', interval: '间歇跑', interval_speed: '间歇跑', recovery: '恢复跑', race: '比赛', race_test: '比赛', strength: '力量训练', mixed: '混合训练', rest: '休息' }
  return value && /[\u4e00-\u9fff]/.test(value) ? value : names[(value || '').toLowerCase()] || fallback
}
const data = ref<Training | null>(null)
const trainingAsOf = ref('')
const records = ref<RecordItem[]>([])
const recordGroups = computed(() => {
  const groups: {date: string; items: RecordItem[]}[] = []
  for (const item of records.value) {
    const group = groups.find(entry => entry.date === item.date)
    if (group != null) group.items.push(item)
    else groups.push({ date: item.date, items: [item] })
  }
  return groups
})
const error = ref(''); const loading = ref(false)
const calendar = ref<TrainingCalendar | null>(null); const month = ref(''); const calendarError = ref(''); const calendarLoading = ref(false)
let calendarCancel: (() => void) | null = null; let calendarGeneration = 0
let generation = 0; let cancel: (() => void) | null = null
function stop(): void { generation++; cancelInsights?.(); cancel?.(); cancel = null; loading.value = false }
function hide(record = true): void {
  if (record) interaction('training', 'hidden', viewMode.value)
  stop(); stopCharts()
  calendarGeneration++; calendarCancel?.(); calendarCancel = null; calendarLoading.value = false
  dateGeneration++; dateCancel?.(); dateCancel = null; dateLoading.value = false
}
function resetTraining(): void {
  showNativeLoad.value = false; loadIdentity.value++
  hide(false); visits.clear(); pageEpoch = -1; series.value = []; loadSeriesPoints.value = []; loadError.value = ''; loadResolved = false; calendar.value = null
  refreshCalendarOnReturn = false
  records.value = []; insights.value=undefined; data.value = null; trainingAsOf.value = ''; dateTraining.value = null
  selectedDate.value = ''; viewMode.value = 'overview'; calendarVisited.value = false
  days.value = 7; month.value = ''; error.value = ''; dateError.value = ''; seriesError.value = ''; calendarError.value = ''
}
const selectedDate = ref(''); const dateTraining = ref<Training | null>(null); const dateLoading = ref(false); const dateError = ref('')
const dateIsFuture = computed(() => trainingAsOf.value !== '' && selectedDate.value > trainingAsOf.value)
let dateGeneration = 0; let dateCancel: (() => void) | null = null
async function loadDate(date: string): Promise<void> {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(date)) return
  const current = ++dateGeneration; dateCancel?.(); dateCancel = null
  selectedDate.value = date; dateError.value = ''; dateTraining.value = null; dateLoading.value = false
  if (dateIsFuture.value || !sameEpoch()) return
  interaction('training', 'request-start', 'date')
  dateLoading.value = true
  try {
    const operation = api.get<Training>('/mobile/training?start_date=' + date + '&end_date=' + date + '&limit=20')
    dateCancel = () => operation.cancel()
    const result = await operation.promise
    if (current === dateGeneration && sameEpoch()) { dateTraining.value = result; interaction('training', 'request-ok', 'date') }
    else interaction('training', 'request-discarded', 'date')
  } catch { if (current === dateGeneration && sameEpoch()) { dateError.value = '当天活动读取失败，请重试。'; interaction('training', 'request-failed', 'date') } }
  finally { if (current === dateGeneration) { dateLoading.value = false; dateCancel = null } }
}
interface SeriesPoint { date: string; distance_km: number | null; session_count: number; missing_distance_count: number; status: string }
interface LoadPoint { date: string; srpe_load_au: number | null }
interface LoadDaily { load_date: string; srpe_load_au: number | null }
const series = ref<SeriesPoint[]>([]); const seriesLoading = ref(false); const seriesError = ref('')
const loadSeriesPoints = ref<LoadPoint[]>([]); const loadLoading = ref(false); const loadError = ref('')
const trendSeries = computed((): SeriesPoint[] => series.value.map((day: SeriesPoint): SeriesPoint =>
  day.status === 'NO_RECORDED_TRAINING' ? { ...day, distance_km: null } : day))
let seriesGeneration = 0; let seriesCancel: (() => void) | null = null; let loadCancel: (() => void) | null = null
let loadResolved = false
function stopCharts(): void {
  seriesGeneration++; seriesCancel?.(); loadCancel?.(); seriesCancel = null; loadCancel = null
  seriesLoading.value = false; loadLoading.value = false
}
async function loadSeries(end: string): Promise<void> {
  if (!sameEpoch() || !/^\d{4}-\d{2}-\d{2}$/.test(end)) return
  interaction('training', 'request-start', 'series')
  stopCharts(); const current = seriesGeneration; seriesLoading.value = true; seriesError.value = ''
  const range = '?start_date=' + dateOffset(end, 1 - days.value) + '&end_date=' + end
  void fetchLoad(range, current)
  try {
    const request = api.get<{ items: SeriesPoint[] }>('/mobile/series' + range)
    seriesCancel = () => request.cancel(); const result = await request.promise
    if (current === seriesGeneration && sameEpoch()) { series.value = result.items; interaction('training', 'request-ok', 'series') }
    else interaction('training', 'request-discarded', 'series')
  } catch { if (current === seriesGeneration && sameEpoch()) { seriesError.value = '跑量图暂未更新，不影响训练记录。'; interaction('training', 'request-failed', 'series') } }
  finally { if (current === seriesGeneration) { seriesLoading.value = false; seriesCancel = null } }
}
async function fetchLoad(range: string, current: number): Promise<void> {
  loadLoading.value = true; loadError.value = ''
  try {
    const request = api.get<{ items: LoadDaily[] }>('/training-load/daily' + range)
    loadCancel = () => request.cancel()
    const result = await request.promise
    if (current === seriesGeneration && sameEpoch()) {
      const points = (result.items ?? []).map((day: LoadDaily): LoadPoint => ({ date: day.load_date, srpe_load_au: day.srpe_load_au }))
      loadSeriesPoints.value = points.some((point: LoadPoint): boolean => point.srpe_load_au != null) ? points : []
      loadResolved = true
    }
  } catch { if (current === seriesGeneration && sameEpoch()) { loadSeriesPoints.value = []; loadError.value = '负荷数据暂不可用。' } }
  finally { if (current === seriesGeneration) { loadLoading.value = false; loadCancel = null } }
}
async function loadCalendar(value: string): Promise<void> {
  if (!sameEpoch() || calendarLoading.value || !/^\d{4}-(0[1-9]|1[0-2])$/.test(value)) return
  interaction('training', 'request-start', 'month')
  calendarGeneration++; calendarCancel?.(); const current = calendarGeneration; calendarLoading.value = true; calendarError.value = ''; month.value = value
  try {
    const operation = api.get<TrainingCalendar>('/training-calendar?month=' + value); calendarCancel = () => operation.cancel(); const result = await operation.promise
    if (current === calendarGeneration && sameEpoch()) { calendar.value = result; calendarError.value = ''; interaction('training', 'request-ok', 'month') }
    else interaction('training', 'request-discarded', 'month')
  } catch { if (current === calendarGeneration && sameEpoch()) { calendarError.value = '计划日历读取失败，不影响实际训练记录；请重试。'; interaction('training', 'request-failed', 'month') } }
  finally { if (current === calendarGeneration) calendarLoading.value = false }
}
function changeMonth(delta: number): void {
  const displayed = calendar.value?.month ?? month.value
  if (calendarLoading.value || displayed.length !== 7) return
  const date = new Date(displayed + '-01T00:00:00Z'); date.setUTCMonth(date.getUTCMonth() + delta); void loadCalendar(date.toISOString().slice(0, 7))
}
function open(recordRef: string): void { const path = trainingDetailPage(recordRef); if (path != null) platform.navigate(path) }
function openRecord(recordRef: string | null): void { if (recordRef != null) open(recordRef) }
function editLog(id: number): void {
  if (!Number.isSafeInteger(id) || id < 1) return
  visits.clear()
  refreshCalendarOnReturn = true
  platform.navigate('/pages/workspace/log?workout_id=' + id)
}
async function load(more: boolean = false): Promise<void> {
  if (loading.value || !sameEpoch()) return
  if (more && data.value?.next_cursor == null) return
  stop(); const current = generation; loading.value = true
  try {
    if (!await requireAuth()) { if (current === generation) error.value = '请登录后读取训练记录。'; return }
    if (current !== generation || !sameEpoch()) { interaction('training', 'request-discarded', 'training'); return }
    const cursor = more ? data.value?.next_cursor : null
    interaction('training', 'request-start', 'training')
    const operation = api.get<Training>('/mobile/training?days=' + days.value + '&limit=20' + (cursor != null ? '&cursor=' + encodeURIComponent(cursor) : ''))
    cancel = () => operation.cancel()
    const result = await operation.promise
    if (current !== generation || !sameEpoch()) { interaction('training', 'request-discarded', 'training'); return }
    if (more) {
      const refs = records.value.map((item: RecordItem) => item.record_ref)
      records.value = records.value.concat(result.items.filter((item: RecordItem) => item.record_ref == null || !refs.includes(item.record_ref)))
    } else records.value = result.items
    data.value = result; trainingAsOf.value = result.as_of; error.value = ''
    interaction('training', 'request-ok', 'training')
    if (!more){visits.mark(pageEpoch);void loadInsights(current)}
    if (!more) void loadSeries(result.as_of)
    if (!more && viewMode.value === 'calendar' && (calendar.value == null || calendarError.value || refreshCalendarOnReturn)) {
      const refreshDate = refreshCalendarOnReturn
      refreshCalendarOnReturn = false
      void loadCalendar(month.value || result.as_of.slice(0, 7))
      if (refreshDate && selectedDate.value) void loadDate(selectedDate.value)
    }
    if (!more && viewMode.value === 'calendar' && calendar.value != null && selectedDate.value && dateTraining.value == null && !dateLoading.value && !dateIsFuture.value) void loadDate(selectedDate.value)
  } catch { if (current === generation && sameEpoch()) { error.value = '训练记录读取失败。请检查网络或登录状态，再重试；未将失败计为 0。'; interaction('training', 'request-failed', 'training') } }
  finally { if (current === generation) loading.value = false }
}
import {takeIntent} from '../../services/destinations'
function enter(): void {
  if (!sameEpoch()) { resetTraining(); pageEpoch = auth.epoch() }
  if(takeIntent('training')) { viewMode.value='calendar'; calendarVisited.value=true }
  interaction('training', 'shown', viewMode.value)
  if (data.value != null && visits.fresh(pageEpoch) && !error.value) {
    interaction('training', 'cache-hit', viewMode.value)
    if (series.value.length === 0) void loadSeries(trainingAsOf.value)
    else if (!loadResolved && !loadError.value) {
      const end = trainingAsOf.value
      void fetchLoad('?start_date=' + dateOffset(end, 1 - days.value) + '&end_date=' + end, seriesGeneration)
    }
    if (viewMode.value === 'calendar' && (calendar.value == null || calendarError.value)) void loadCalendar(month.value || trainingAsOf.value.slice(0, 7))
    else if (viewMode.value === 'calendar' && selectedDate.value && dateTraining.value == null && !dateIsFuture.value) void loadDate(selectedDate.value)
  } else void load(false)
}
const removeInvalidation = auth.onInvalidate?.(resetTraining)
onShow(enter); onHide(() => hide()); onUnload(() => { removeInvalidation?.(); resetTraining() })
const navSwipe = tabSwipe('/pages/training/index', path => {
  // The calendar owns horizontal swipes without intercepting native tap events.
  if (viewMode.value !== 'calendar') platform.tab(path)
})
const themeClass = useTheme(true)
</script>

<style scoped>
.progress-heading { display:flex; flex-direction:row; align-items:center; }
.progress-accent { width:4px; height:20px; border-radius:2px; margin-right:9px; background-color:var(--tone-activity); }
.type-accent { background-color:#e98b57; }
.load-accent { background-color:var(--tone-accent); }
.trend-accent { background-color:var(--tone-activity); }
.progress-note { color:var(--tone-muted); font-size:12px; line-height:18px; }
.progress-note { margin:4px 0 9px; }
.load-source-row { display:flex; flex-direction:row; }
.load-source-active { font-weight:800; background-color:var(--tone-primary-soft); }
.shell-page { padding-top:0; }
.range-row { margin-bottom:10px; }
.spaced-range { margin-left:6px; }
.date-heading { color:var(--tone-muted); font-size:13px; font-weight:650; padding-bottom:8px; }
.group-activity { border-top:1px solid transparent; border-top-color:var(--tone-line); padding:10px 0; }
.activity-heading { justify-content:flex-start; }
.activity-mark { width:8px; height:8px; border-radius:4px; background-color:var(--tone-activity); margin-right:10px; }
.activity-title { margin-bottom:1px; }
.activity-distance { color:var(--tone-text); font-size:17px; font-weight:700; margin-left:8px; }
.activity-stats { margin:2px 0 5px; }
.activity-name { flex:1; min-width:0; margin-right:8px; }
.record-card { margin-bottom:12px; }
.activity-card { padding:12px; margin:4px 0 9px; border:1px solid; border-color:var(--tone-line); border-radius:12px; background-color:var(--tone-surface); }
.training-header { margin-bottom:2px; }
.mileage-panel { padding:14px 13px 10px; margin-bottom:12px; background-color:var(--tone-surface); border:1px solid; border-color:var(--tone-line); border-radius:15px; }
.mileage-footer { border-top:1px solid transparent; border-top-color:var(--tone-line); padding-top:10px; }
.overview-link { color:var(--tone-accent); background-color:var(--tone-control); border:0; border-radius:8px; font-size:12px; margin:0; padding:0 10px; line-height:32px; }
.shortcut { width:48%; display:flex; flex-direction:row; align-items:center; justify-content:flex-start; background-color:var(--tone-surface); border:1px solid; border-color:var(--tone-line); border-radius:12px; margin:0; padding:12px; }
.shortcut-icon { width:23px; height:23px; margin-right:8px; }
.shortcut-label { color:var(--tone-text); font-size:14px; font-weight:600; }
.mileage-heading { color:var(--tone-text); font-size:17px; font-weight:750; }
.mileage-range { color:var(--tone-muted); font-size:13px; }
.mileage-row { margin:1px 0 5px; }
.mileage-number { color:var(--tone-text); font-size:44px; line-height:54px; margin:0; }
.mileage-unit { color:var(--tone-muted); font-size:14px; margin-left:8px; }

.switcher { display:flex; flex-direction:row; border-bottom:1px solid; border-bottom-color:var(--tone-line); margin:0 0 8px; }
.switch { flex:1; width:0; margin:0; padding:0; border:0; border-bottom:2px solid transparent; border-radius:0; color:var(--tone-muted); background-color:transparent; font-size:14px; line-height:39px; }
.active { border-bottom-color:var(--tone-primary); color:var(--tone-primary); font-weight:700; }
.detail-link { align-self:flex-end; color:var(--tone-accent); background-color:transparent; line-height:36px; margin:0; }
</style>
