<template>
  <!-- #ifdef H5 -->
  <DesktopNav active="/pages/training/index" />
  <!-- #endif -->
  <view :class="themeClass" :style="themeStyle" class="screen training-screen" @click="dismissChartSelection">
    <!-- #ifdef MP-WEIXIN -->
    <AmbientBackdrop />
    <!-- #endif -->
    <view :class="['tab-heading', { 'is-scrolled': headerScrolled }]"><PageHeader title="训练" /></view>
    <scroll-view
      @touchstart="navSwipe.start"
      @touchmove="navSwipe.move"
      @touchend="navSwipe.end"
      @touchcancel="navSwipe.cancel"
      @scroll="onPageScroll"
      scroll-y
      class="tab-content"
    >
      <view class="page shell-page">
        <!-- Clean Top Control Row -->
        <view class="training-top-bar">
          <view class="seg-bar training-seg">
            <view
              class="seg-pill"
              :style="{ width: 'calc((100% - 8px) / 3)', transform: 'translateX(' + (viewIndex * 100) + '%)' }"
            />
            <button :class="['seg-item', 'switch', { active: viewMode === 'overview' }]" @click="chooseView('overview')">进度</button>
            <button :class="['seg-item', 'switch', { active: viewMode === 'calendar' }]" @click="chooseView('calendar')">日历</button>
            <button :class="['seg-item', 'switch', { active: viewMode === 'records' }]" @click="chooseView('records')">活动</button>
          </view>

          <view class="training-links">
            <button class="ui-link" @click="platform.navigate('/pages/workspace/resources?kind=workouts')">每日课表</button>
            <button class="ui-link" @click="platform.navigate('/pages/analytics/index')">更多统计 ›</button>
          </view>
        </view>

        <!-- Calendar Tab -->
        <view v-if="calendarVisited" v-show="viewMode === 'calendar'">
          <StatePanel :loading="calendarLoading && calendar == null" :error="calendarError" @retry="() => loadCalendar(month)" />
          <PlanCalendar
            v-if="calendar != null"
            :month="calendar.month"
            :days="calendar.days"
            :summary="calendar.summary"
            :as-of="trainingAsOf"
            :loading="calendarLoading"
            @monthChange="changeMonth"
            @monthSelect="loadCalendar"
            @dateSelect="loadDate"
            @editLog="editLog"
          >
            <template #day-activities>
              <view v-if="selectedDate" class="card day-act-card">
                <text class="item-title">当天活动</text>
                <text v-if="dateIsFuture" class="muted">未来日期仅展示计划，不查询实际活动。</text>
                <StatePanel
                  v-else
                  :loading="dateLoading"
                  :error="dateError"
                  :empty="dateActivities != null && dateActivities.items.length === 0"
                  empty-text="当天暂无已记录活动。"
                  @retry="() => loadDate(selectedDate)"
                />
                <view v-if="dateActivities != null && dateActivities.items.length > 0">
                  <view v-for="(item, index) in dateActivities.items" :key="item.id || String(index)" class="group-activity">
                    <view class="row">
                      <view class="act-left">
                        <text class="item-title">{{ activityTitle(item) }}</text>
                        <text v-if="startTimeLabel(item.start_time_local)" class="time-chip">{{ startTimeLabel(item.start_time_local) }}</text>
                        <text class="badge">{{ sourceLabel(item.source) }}</text>
                      </view>
                      <text class="num act-km">{{ metric(item.distance_km, ' km') }}</text>
                    </view>
                    <text class="muted">{{ duration(item.duration_seconds) }} · {{ pace(item.average_pace_seconds_per_km) }} · {{ metric(item.average_heart_rate, ' bpm') }}</text>
                    <button v-if="item.record_ref != null" class="ui-link detail-link" @click="open(item.record_ref, item.activity_ref)">查看活动详情 ›</button>
                  </view>
                </view>
              </view>
            </template>
          </PlanCalendar>
        </view>

        <!-- Progress Overview Tab -->
        <view v-if="viewMode === 'overview'" class="view-fade-in">
          <StatePanel :loading="loading && data == null" :refreshing="rangeRefreshing || (loading && data != null)" variant="chart" :error="error" @retry="() => load(false)" />
          <view v-if="data != null" :class="['grid-2-wide', 'overview-grid', { 'is-refreshing': rangeRefreshing }]">
            <!-- Left Main Column -->
            <view class="overview-col">
              <!-- V7.1 Rolling Mileage Hero Card (Light warm gradient / adapted dark slate via tokens) -->
              <view class="mileage-hero hero-mileage-card chart-panel">
                <view class="hero-card-top">
                  <view class="head-with-icon">
                    <AppIcon name="chart" :size="17" :color="mileageAccentInk" />
                    <text class="hero-card-title mileage-heading">滚动 {{ days }} 天跑量</text>
                  </view>
                  <view class="hero-controls">
                    <view class="hero-range-seg hero-mode-seg">
                      <view class="hero-range-thumb hero-mode-thumb" :style="{ transform: mileageChartType === 'line' ? 'translateX(100%)' : 'translateX(0)' }" />
                      <button :class="['hero-range-btn', { active: mileageChartType === 'bar' }]" @click="mileageChartType = 'bar'">柱状</button>
                      <button :class="['hero-range-btn', { active: mileageChartType === 'line' }]" @click="mileageChartType = 'line'">折线</button>
                    </view>
                    <view class="hero-range-seg">
                      <view class="hero-range-thumb" :style="{ transform: days === 28 ? 'translateX(100%)' : 'translateX(0)' }" />
                      <button :class="['hero-range-btn', { active: days === 7 }]" @click="setRange(7)">7天</button>
                      <button :class="['hero-range-btn', { active: days === 28 }]" @click="setRange(28)">28天</button>
                    </view>
                  </view>
                </view>

                <view class="hero-mileage-row">
                  <view>
                    <text class="hero-date-range">{{ data.range_start ?? '近' + days + '天' }}{{ data.range_end ? ' — ' + data.range_end : '' }}</text>
                    <view class="hero-big-wrap">
                      <text class="hero-big-num">{{ animatedTotalDistance }}</text>
                      <text class="hero-big-unit">km</text>
                    </view>
                  </view>
                  <text class="hero-badge">{{ mileageChartType === 'line' ? '缺失日断线' : days + ' 天累计' }}</text>
                </view>

                <view class="hero-bars-wrap">
                  <StatePanel :dark="darkTheme" :loading="seriesLoading && series.length === 0" :refreshing="seriesLoading && series.length > 0" variant="chart" :error="seriesError" :empty="series.length === 0" empty-text="暂无每日跑量数据。" @retry="() => loadSeries(data?.as_of || '')" />
                  <SeriesBars v-if="series.length > 0 && mileageChartType === 'bar'" :items="series" :compact="days === 7" />
                  <view v-else-if="trendSeries.length > 0 && mileageChartType === 'line'" @touchstart.stop="holdProgressGesture">
                    <SeriesTrend :items="trendSeries" />
                  </view>
                </view>
              </view>

              <!-- 2x2 KPI Strip (distinguishing training days, independent activities, logs, RPE) -->
              <view class="kpi-strip-4">
                <view class="small-stat">
                  <text class="label">训练天数</text>
                  <text class="stat-value">{{ metric(trainingDaysCount) }}<text class="unit">天</text></text>
                </view>
                <view class="small-stat">
                  <text class="label">独立活动</text>
                  <text class="stat-value">{{ metric(activitiesCountValue) }}<text class="unit">条</text></text>
                </view>
                <view class="small-stat">
                  <text class="label">平均 RPE</text>
                  <text class="stat-value accent">{{ metric(averageRpe) }}</text>
                </view>
                <view class="small-stat">
                  <text class="label">RPE 覆盖率</text>
                  <text class="stat-value">{{ coverageLabel }}</text>
                </view>
              </view>

              <!-- Load Panel -->
              <view class="card chart-surface">
                <view class="row load-head">
                  <text class="card-title">训练负荷</text>
                  <view class="seg-bar load-seg">
                    <view class="seg-pill" :style="{ width: 'calc((100% - 8px) / 2)', transform: showNativeLoad ? 'translateX(100%)' : 'translateX(0)' }" />
                    <button :class="['seg-item', { active: !showNativeLoad }]" @click="showNativeLoad = false">sRPE</button>
                    <button :class="['seg-item', { active: showNativeLoad }]" @click="showNativeLoad = true">Garmin</button>
                  </view>
                </view>
                <NativeLoadPanel v-if="showNativeLoad" :key="loadIdentity" :as-of="data.as_of" />
                <view v-else>
                  <text class="muted">sRPE · 训练分钟 × 主观用力评分；未评分的训练不计入。</text>
                  <StatePanel :loading="loadLoading" :error="loadError" :empty="loadSeriesPoints.length === 0" empty-text="暂无负荷记录。" @retry="() => loadSeries(data?.as_of || '')" />
                  <SeriesBars v-if="loadSeriesPoints.length > 0" :items="loadSeriesPoints" :compact="days === 7" measure="load" line />
                </view>
              </view>
            </view>

            <!-- Right Side Column -->
            <view class="overview-col">
              <!-- Primary Weekly Review Entry Card -->
              <view class="card review-entry-card">
                <view class="head-with-icon">
                  <AppIcon name="check" :size="18" :color="accentInk" />
                  <text class="card-title">每周复盘</text>
                </view>
                <text class="muted review-copy">回顾本周计划完成率、负荷变化及恢复信号，核对自适应调整建议后再应用到正式课表。</text>
                <button class="primary review-btn" @click="platform.navigate('/pages/workspace/weekly')">查看周报告 →</button>
              </view>

              <!-- Training Type Distribution Card -->
              <view v-if="trainingAsOf !== ''" class="card chart-surface">
                <text class="card-title">训练类型分布</text>
                <TrainingTypeDistribution />
              </view>

              <!-- Quick Navigation Card -->
              <view class="card quick-links-card">
                <button class="quick-row" @click="chooseView('calendar')">
                  <view class="head-with-icon">
                    <AppIcon name="cal" :size="17" :color="iconAccent" />
                    <text class="quick-label">训练日历</text>
                  </view>
                  <AppIcon name="right" :size="15" :color="dimInk" />
                </button>
                <button class="quick-row" @click="platform.navigate('/pages/workspace/status')">
                  <view class="head-with-icon">
                    <AppIcon name="pulse" :size="17" :color="iconAccent" />
                    <text class="quick-label">训练状态</text>
                  </view>
                  <AppIcon name="right" :size="15" :color="dimInk" />
                </button>
                <button class="quick-row" @click="platform.navigate('/pages/workspace/resources?kind=cycles')">
                  <view class="head-with-icon">
                    <AppIcon name="cycle" :size="17" :color="iconAccent" />
                    <text class="quick-label">训练周期管理</text>
                  </view>
                  <AppIcon name="right" :size="15" :color="dimInk" />
                </button>
              </view>
            </view>
          </view>
        </view>

        <!-- Activity Feed Tab (Independent per-run display, chronological within each day) -->
        <view v-if="viewMode === 'records'" class="activity-list">
          <view class="row records-toolbar">
            <text class="muted">{{ activitiesData?.range_start ?? '近' + days + '天' }}{{ activitiesData?.range_end ? ' — ' + activitiesData.range_end : '' }}</text>
            <view class="row range-btns">
              <button :class="['small-button', { 'is-selected': days === 7 }]" @click="setRange(7)">7天</button>
              <button :class="['small-button', { 'is-selected': days === 28 }]" @click="setRange(28)">28天</button>
            </view>
          </view>
          <StatePanel :loading="activitiesLoading && !activitiesData" :error="activitiesError" :empty="!activitiesLoading && activitiesData != null && activitiesData.items.length === 0" empty-text="所选周期内暂无跑步活动记录。" @retry="() => loadActivities(generation)" />
          <view v-for="group in activityGroups" :key="group.date" class="record-group">
            <view class="row date-group-head">
              <text class="date-heading">{{ group.date }}</text>
              <text v-if="group.items.length > 1" class="muted date-group-sum">
                {{ group.items.length }} 条活动{{ group.totalKm != null ? ' · 合计 ' + group.totalKm.toFixed(2) + ' km' : '' }}
              </text>
            </view>
            <view
              v-for="(item, index) in group.items"
              :key="item.id || String(index)"
              class="card activity-card"
              :aria-label="'查看活动详情'"
              @click="openRecord(item.record_ref, item.activity_ref)"
            >
              <view class="row activity-heading">
                <view class="act-left">
                  <view :class="['activity-mark', { 'is-review': item.association_status === 'needs_review' }]" />
                  <text class="item-title activity-title">{{ activityTitle(item) }}</text>
                  <text v-if="startTimeLabel(item.start_time_local)" class="time-chip">{{ startTimeLabel(item.start_time_local) }}</text>
                  <text class="badge">{{ sourceLabel(item.source) }}</text>
                  <text v-if="item.association_status === 'needs_review'" class="badge badge-warn">待核对</text>
                </view>
                <text class="act-dist-num">{{ metric(item.distance_km) }}<text class="unit">km</text></text>
              </view>
              <view class="activity-metrics-grid">
                <view class="act-m-cell"><text class="muted">用时</text><text class="act-m-val">{{ duration(item.duration_seconds) }}</text></view>
                <view class="act-m-cell"><text class="muted">均配</text><text class="act-m-val">{{ pace(item.average_pace_seconds_per_km) }}</text></view>
                <view class="act-m-cell"><text class="muted">均心率</text><text class="act-m-val">{{ metric(item.average_heart_rate, ' bpm') }}</text></view>
                <view class="act-m-cell"><text class="muted">状态</text><text class="act-m-val">{{ associationLabel(item.association_status) }}</text></view>
              </view>
            </view>
          </view>
          <text v-if="activitiesData != null && activitiesData.summary.unresolved_activity_count > 0" class="muted spaced">
            注：有 {{ activitiesData.summary.unresolved_activity_count }} 条设备活动待确认归属，已在列表中单独标出。
          </text>
        </view>
      </view>
    </scroll-view>
    <!-- #ifdef MP-WEIXIN -->
    <FloatingTabBar active="/pages/training/index" :elevated="headerScrolled" />
    <!-- #endif -->
  </view>
</template>

<script setup lang="ts">
// #ifdef H5
import DesktopNav from '../../components/common/DesktopNav.vue'
// #endif
// #ifdef MP-WEIXIN
import AmbientBackdrop from '../../components/common/AmbientBackdrop.vue'
import FloatingTabBar from '../../components/common/FloatingTabBar.vue'
// #endif
import AppIcon from '../../components/common/AppIcon.vue'
import PageHeader from '../../components/common/PageHeader.vue'
import { useTheme, darkTheme, themeStyle, themeTokens } from '../../services/theme'
import { useAnimatedNumber } from '../../composables/useAnimatedNumber'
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
import { takeIntent } from '../../services/destinations'

interface RecordItem { record_ref: string | null; date: string; distance_km: number | null; duration_seconds: number | null; average_pace_seconds_per_km: number | null; average_heart_rate: number | null; actual_training_type: string | null; planned_training_type: string | null; source: string }
interface ActivityItem { id: string; record_ref: string; activity_ref: string | null; date: string; start_time_local: string | null; title: string | null; training_type: string | null; planned_training_type: string | null; distance_km: number | null; duration_seconds: number | null; average_pace_seconds_per_km: number | null; average_heart_rate: number | null; rpe: number | null; source: string; association_status: string; is_unplanned: boolean }
interface ActivitiesResponse { as_of: string; range_start: string; range_end: string; items: ActivityItem[]; summary: { total_activities: number; completed_workout_logs: number; total_distance_km: number | null; unresolved_activity_count: number; training_days?: number; planned_completed_sessions?: number; unplanned_sessions?: number } }
interface Training { as_of: string; range_start: string | null; range_end: string | null; items: RecordItem[]; summary: { total_distance_km: number | null; total_sessions: number }; details_complete: boolean | null; next_cursor: string | null }
type TrainingView = 'overview' | 'calendar' | 'records'

const accentInk = computed(() => themeTokens.value['--a'])
const iconAccent = computed(() => themeTokens.value['--icon-accent'])
const mileageAccentInk = computed(() => themeTokens.value['--mileage-hero-bar-active'] || themeTokens.value['--vivid'])
const dimInk = computed(() => themeTokens.value['--dim'])

function startTimeLabel(raw?: string | null): string {
  if (!raw) return ''
  const m = /T(\d{2}:\d{2})/.exec(raw) || / (\d{2}:\d{2})/.exec(raw)
  return m ? m[1] : ''
}
function activityTitle(item: ActivityItem): string {
  if (item.title && item.title.trim()) return item.title.trim()
  return kind(item.training_type, '跑步记录')
}
function associationLabel(status: string): string {
  const map: Record<string, string> = {
    linked_to_plan: '已关联课表',
    unplanned_log: '计划外训练',
    unlinked_activity: '未关联课表',
    needs_review: '待核对归属',
  }
  return map[status] || '已记录'
}

const viewMode = ref<TrainingView>('overview')
const mileageChartType = ref<'bar' | 'line'>('bar')
const viewIndex = computed(() => (viewMode.value === 'overview' ? 0 : viewMode.value === 'calendar' ? 1 : 2))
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
  } else if (next === 'records' && activitiesData.value == null && !activitiesLoading.value) {
    void loadActivities(generation)
  }
  interaction('training', 'shown', next)
}

const days = ref(7)
type Insights = { recent_training: { average_rpe_7d: number | null; average_rpe_28d: number | null }; data_quality: { rpe_coverage_7d: number; rpe_coverage_28d: number } }
const insights = ref<Insights>()
const averageRpe = computed(() => (days.value === 7 ? insights.value?.recent_training.average_rpe_7d : insights.value?.recent_training.average_rpe_28d))
const coverageLabel = computed(() => {
  const ratio = days.value === 7 ? insights.value?.data_quality.rpe_coverage_7d : insights.value?.data_quality.rpe_coverage_28d
  return ratio != null && data.value?.summary.total_sessions ? Math.round(100 * ratio) + '%' : '暂无'
})
const trainingDaysCount = computed(() => {
  if (activitiesData.value?.summary.training_days != null) return activitiesData.value.summary.training_days
  if (series.value.length > 0) return series.value.filter((d) => d.status === 'RECORDED_TRAINING' || d.session_count > 0).length
  return null
})
const activitiesCountValue = computed(() => activitiesData.value?.summary.total_activities ?? data.value?.summary.total_sessions ?? null)
let cancelInsights: (() => void) | undefined
async function loadInsights(run: number) {
  try {
    const req = api.get<{ snapshot: Insights }>('/runner-state/current')
    cancelInsights = () => req.cancel()
    const response = await req.promise
    if (run === generation && sameEpoch()) insights.value = response.snapshot
  } catch { if (run === generation) insights.value = undefined }
}
const rangeRefreshing = ref(false)
function setRange(next: number): void {
  interaction('training', 'tap', next === 7 ? '7d' : '28d')
  if (days.value === next || !sameEpoch()) return
  stop(); visits.clear()
  days.value = next
  // Keep existing charts & KPIs visible during range switch to prevent layout flash/collapse
  if (data.value != null) {
    rangeRefreshing.value = true
  } else {
    records.value = []; activitiesData.value = null; series.value = []
    stopCharts(); loadSeriesPoints.value = []; loadResolved = false
  }
  void load(false)
}
function kind(value: string | null, fallback: string): string {
  const names: Record<string, string> = { easy: '轻松跑', easy_with_speed: '轻松跑+加速', long: '长距离', long_run: '长距离', tempo: '节奏跑', threshold: '阈值跑', interval: '间歇跑', interval_speed: '间歇跑', recovery: '恢复跑', race: '比赛', race_test: '比赛', running: '跑步', strength: '力量训练', mixed: '混合训练', rest: '休息' }
  return value && /[\u4e00-\u9fff]/.test(value) ? value : names[(value || '').toLowerCase()] || fallback
}
const data = ref<Training | null>(null)
const totalDistanceSource = computed(() => data.value?.summary.total_distance_km ?? null)
const { display: animatedTotalDistance } = useAnimatedNumber(totalDistanceSource, 1, 420)
const headerScrolled = ref(false)
function onPageScroll(event: { detail?: { scrollTop?: number } }): void {
  const next = (event?.detail?.scrollTop ?? 0) > 16
  if (next !== headerScrolled.value) headerScrolled.value = next
}
const trainingAsOf = ref('')
const records = ref<RecordItem[]>([])
const activitiesData = ref<ActivitiesResponse | null>(null)
const activitiesLoading = ref(false)
const activitiesError = ref('')
let activitiesCancel: (() => void) | null = null
const activityGroups = computed(() => {
  const groups: { date: string; items: ActivityItem[]; totalKm: number | null }[] = []
  for (const item of activitiesData.value?.items ?? []) {
    let group = groups.find((entry) => entry.date === item.date)
    if (!group) {
      group = { date: item.date, items: [], totalKm: null }
      groups.push(group)
    }
    group.items.push(item)
    if (typeof item.distance_km === 'number' && Number.isFinite(item.distance_km)) {
      group.totalKm = (group.totalKm ?? 0) + item.distance_km
    }
  }
  return groups
})
function isHttp404(err: unknown): boolean {
  if (!err || typeof err !== 'object') return false
  return (err as { status?: unknown }).status === 404
}
function mapTrainingToActivities(res: Training): ActivitiesResponse {
  const items: ActivityItem[] = (res.items ?? []).map((item, idx) => ({
    id: item.record_ref || `${item.date}-${idx}`,
    record_ref: item.record_ref || `${item.date}-${idx}`,
    activity_ref: null,
    date: item.date,
    start_time_local: null,
    title: null,
    training_type: item.actual_training_type,
    planned_training_type: item.planned_training_type,
    distance_km: item.distance_km,
    duration_seconds: item.duration_seconds,
    average_pace_seconds_per_km: item.average_pace_seconds_per_km,
    average_heart_rate: item.average_heart_rate,
    rpe: null,
    source: item.source,
    association_status: item.planned_training_type ? 'linked_to_plan' : 'unplanned_log',
    is_unplanned: !item.planned_training_type,
  }))
  return {
    as_of: res.as_of,
    range_start: res.range_start ?? '',
    range_end: res.range_end ?? '',
    items,
    summary: {
      total_activities: items.length,
      completed_workout_logs: res.summary?.total_sessions ?? items.length,
      total_distance_km: res.summary?.total_distance_km ?? null,
      unresolved_activity_count: 0,
    },
  }
}
async function loadActivities(run: number): Promise<void> {
  if (!sameEpoch()) return
  activitiesCancel?.(); activitiesCancel = null
  activitiesLoading.value = true; activitiesError.value = ''
  try {
    const req = api.get<ActivitiesResponse>('/mobile/activities?days=' + days.value + '&limit=100')
    activitiesCancel = () => req.cancel()
    const result = await req.promise
    if (run === generation && sameEpoch()) activitiesData.value = result
  } catch (err) {
    if (run === generation && sameEpoch() && isHttp404(err)) {
      try {
        const fallbackReq = api.get<Training>('/mobile/training?days=' + days.value + '&limit=100')
        activitiesCancel = () => fallbackReq.cancel()
        const fallbackRes = await fallbackReq.promise
        if (run === generation && sameEpoch()) activitiesData.value = mapTrainingToActivities(fallbackRes)
        return
      } catch {
        // fall through to user-facing error message
      }
    }
    if (run === generation && sameEpoch()) activitiesError.value = '活动列表读取失败，请重试。'
  } finally {
    if (run === generation) { activitiesLoading.value = false; activitiesCancel = null }
  }
}
const error = ref(''); const loading = ref(false)
const calendar = ref<TrainingCalendar | null>(null); const month = ref(''); const calendarError = ref(''); const calendarLoading = ref(false)
let calendarCancel: (() => void) | null = null; let calendarGeneration = 0
let generation = 0; let cancel: (() => void) | null = null
function stop(): void { generation++; cancelInsights?.(); cancel?.(); cancel = null; activitiesCancel?.(); activitiesCancel = null; activitiesLoading.value = false; loading.value = false }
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
  records.value = []; activitiesData.value = null; activitiesError.value = ''; insights.value = undefined; data.value = null; trainingAsOf.value = ''; dateActivities.value = null
  selectedDate.value = ''; viewMode.value = 'overview'; calendarVisited.value = false
  days.value = 7; month.value = ''; error.value = ''; dateError.value = ''; seriesError.value = ''; calendarError.value = ''
}
const selectedDate = ref(''); const dateActivities = ref<ActivitiesResponse | null>(null); const dateLoading = ref(false); const dateError = ref('')
const dateIsFuture = computed(() => trainingAsOf.value !== '' && selectedDate.value > trainingAsOf.value)
let dateGeneration = 0; let dateCancel: (() => void) | null = null
async function loadDate(date: string): Promise<void> {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(date)) return
  const current = ++dateGeneration; dateCancel?.(); dateCancel = null
  selectedDate.value = date; dateError.value = ''; dateActivities.value = null; dateLoading.value = false
  if (dateIsFuture.value || !sameEpoch()) return
  interaction('training', 'request-start', 'date')
  dateLoading.value = true
  try {
    const operation = api.get<ActivitiesResponse>('/mobile/activities?start_date=' + date + '&end_date=' + date + '&limit=50')
    dateCancel = () => operation.cancel()
    const result = await operation.promise
    if (current === dateGeneration && sameEpoch()) { dateActivities.value = result; interaction('training', 'request-ok', 'date') }
    else interaction('training', 'request-discarded', 'date')
  } catch (err) {
    if (current === dateGeneration && sameEpoch() && isHttp404(err)) {
      try {
        const fallbackReq = api.get<Training>('/mobile/training?start_date=' + date + '&end_date=' + date + '&limit=50')
        dateCancel = () => fallbackReq.cancel()
        const fallbackRes = await fallbackReq.promise
        if (current === dateGeneration && sameEpoch()) { dateActivities.value = mapTrainingToActivities(fallbackRes); interaction('training', 'request-ok', 'date') }
        else interaction('training', 'request-discarded', 'date')
        return
      } catch {
        // fall through to user-facing error message
      }
    }
    if (current === dateGeneration && sameEpoch()) { dateError.value = '当天活动读取失败，请重试。'; interaction('training', 'request-failed', 'date') }
  }
  finally { if (current === dateGeneration) { dateLoading.value = false; dateCancel = null } }
}
interface SeriesPoint { date: string; distance_km: number | null; session_count: number; missing_distance_count: number; status: string }
interface LoadPoint { date: string; srpe_load_au: number | null }
interface LoadDaily { load_date: string; srpe_load_au: number | null }
const series = ref<SeriesPoint[]>([]); const seriesLoading = ref(false); const seriesError = ref('')
const loadSeriesPoints = ref<LoadPoint[]>([]); const loadLoading = ref(false); const loadError = ref('')
const trendSeries = computed((): SeriesPoint[] =>
  series.value.map((day) => (day.status === 'NO_RECORDED_TRAINING' ? { ...day, distance_km: null } : day)),
)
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
      const points = (result.items ?? []).map((day): LoadPoint => ({ date: day.load_date, srpe_load_au: day.srpe_load_au }))
      loadSeriesPoints.value = points.some((point) => point.srpe_load_au != null) ? points : []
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
function open(recordRef: string, activityRef?: string | null): void {
  const path = trainingDetailPage(recordRef, activityRef)
  if (path != null) platform.navigate(path)
}
function openRecord(recordRef: string | null, activityRef?: string | null): void {
  if (recordRef != null) open(recordRef, activityRef)
}
function editLog(id: number): void {
  if (!Number.isSafeInteger(id) || id < 1) return
  visits.clear(); refreshCalendarOnReturn = true
  platform.navigate('/pages/workspace/log?workout_id=' + id)
}
async function load(more = false): Promise<void> {
  if (loading.value || !sameEpoch()) return
  if (more && data.value?.next_cursor == null) return
  stop(); const current = generation; loading.value = true
  try {
    if (!(await requireAuth())) { if (current === generation) error.value = '请登录后读取训练记录。'; return }
    if (current !== generation || !sameEpoch()) { interaction('training', 'request-discarded', 'training'); return }
    const cursor = more ? data.value?.next_cursor : null
    interaction('training', 'request-start', 'training')
    const operation = api.get<Training>('/mobile/training?days=' + days.value + '&limit=20' + (cursor != null ? '&cursor=' + encodeURIComponent(cursor) : ''))
    cancel = () => operation.cancel()
    const result = await operation.promise
    if (current !== generation || !sameEpoch()) { interaction('training', 'request-discarded', 'training'); return }
    if (more) {
      const refs = records.value.map((item) => item.record_ref)
      records.value = records.value.concat(result.items.filter((item) => item.record_ref == null || !refs.includes(item.record_ref)))
    } else records.value = result.items
    data.value = result; trainingAsOf.value = result.as_of; error.value = ''
    interaction('training', 'request-ok', 'training')
    if (!more) { visits.mark(pageEpoch); void loadInsights(current); void loadSeries(result.as_of); void loadActivities(current) }
    if (!more && viewMode.value === 'calendar' && (calendar.value == null || calendarError.value || refreshCalendarOnReturn)) {
      const refreshDate = refreshCalendarOnReturn; refreshCalendarOnReturn = false
      void loadCalendar(month.value || result.as_of.slice(0, 7))
      if (refreshDate && selectedDate.value) void loadDate(selectedDate.value)
    }
    if (!more && viewMode.value === 'calendar' && calendar.value != null && selectedDate.value && dateActivities.value == null && !dateLoading.value && !dateIsFuture.value) void loadDate(selectedDate.value)
  } catch { if (current === generation && sameEpoch()) { error.value = '训练记录读取失败。请检查网络或登录状态，再重试；未将失败计为 0。'; interaction('training', 'request-failed', 'training') } }
  finally { if (current === generation) { loading.value = false; rangeRefreshing.value = false } }
}
function enter(): void {
  if (!sameEpoch()) { resetTraining(); pageEpoch = auth.epoch() }
  if (takeIntent('training')) { viewMode.value = 'calendar'; calendarVisited.value = true }
  interaction('training', 'shown', viewMode.value)
  if (data.value != null && visits.fresh(pageEpoch) && !error.value) {
    interaction('training', 'cache-hit', viewMode.value)
    if (series.value.length === 0) void loadSeries(trainingAsOf.value)
    else if (!loadResolved && !loadError.value) {
      const end = trainingAsOf.value
      void fetchLoad('?start_date=' + dateOffset(end, 1 - days.value) + '&end_date=' + end, seriesGeneration)
    }
    if (viewMode.value === 'calendar' && (calendar.value == null || calendarError.value)) void loadCalendar(month.value || trainingAsOf.value.slice(0, 7))
    else if (viewMode.value === 'calendar' && selectedDate.value && dateActivities.value == null && !dateIsFuture.value) void loadDate(selectedDate.value)
  } else void load(false)
}
const removeInvalidation = auth.onInvalidate?.(resetTraining)
onShow(enter)
onHide(() => hide())
onUnload(() => { removeInvalidation?.(); resetTraining() })
const navSwipe = tabSwipe('/pages/training/index', (path) => { if (viewMode.value !== 'calendar') platform.tab(path) })
const themeClass = useTheme(true)
</script>

<style scoped>
.training-top-bar {
  display: flex;
  flex-direction: row;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 10px;
  margin-bottom: 14px;
}
.training-seg {
  min-width: 240px;
}
@media (max-width: 767px) {
  .training-seg { width: 100%; }
}
.training-links {
  display: flex;
  flex-direction: row;
  align-items: center;
  gap: 14px;
}
.overview-col {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.head-with-icon {
  display: flex;
  flex-direction: row;
  align-items: center;
  gap: 7px;
}
.mileage-hero {
  border-radius: var(--gl-radius-lg);
  padding: 20px;
  box-shadow: var(--sh);
}
.hero-mileage-card {
  background-color: var(--mileage-hero-bg-start);
  background-image: linear-gradient(148deg, var(--mileage-hero-bg-start) 0%, var(--mileage-hero-bg-end) 100%);
  border: 1px solid var(--mileage-hero-border);
  color: var(--mileage-hero-ink);
  --chart-muted: var(--mileage-hero-muted);
  --chart-ink: var(--mileage-hero-ink);
  --chart-accent: var(--mileage-hero-bar-active);
  --chart-bar: var(--mileage-hero-bar);
  --chart-rule: var(--mileage-hero-grid);
}
.hero-card-top {
  display: flex;
  flex-direction: row;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 8px;
}
.hero-controls {
  display: flex;
  flex-direction: row;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
}
.hero-mode-thumb {
  background-color: var(--paper);
}
.hero-mode-seg .hero-range-btn.active {
  color: var(--ink);
}
.kpi-strip-4 {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
}
@media (min-width: 768px) {
  .kpi-strip-4 {
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 12px;
  }
}
.hero-card-title {
  font-size: 15px;
  font-weight: 720;
  color: var(--mileage-hero-ink);
}
.view-fade-in {
  animation: mpRiseIn 0.24s var(--gl-curve) both;
}
.hero-range-seg {
  position: relative;
  display: flex;
  flex-direction: row;
  padding: 3px;
  border-radius: 10px;
  background-color: var(--mileage-hero-seg-bg);
  border: 1px solid var(--mileage-hero-grid);
}
.hero-range-thumb {
  position: absolute;
  top: 3px;
  bottom: 3px;
  left: 3px;
  width: calc((100% - 6px) / 2);
  border-radius: 7px;
  background-color: var(--mileage-hero-bar-active);
  transition: transform 0.22s var(--gl-curve);
  pointer-events: none;
  z-index: 0;
}
.hero-range-btn {
  position: relative;
  z-index: 1;
  margin: 0;
  padding: 0 11px;
  height: 26px;
  line-height: 26px;
  border-radius: 7px;
  border: 0;
  font-size: 12px;
  font-weight: 600;
  color: var(--mileage-hero-muted);
  background: transparent;
  transition: color 0.18s ease;
}
.hero-range-btn.active {
  color: var(--on);
}
.hero-mileage-row {
  display: flex;
  flex-direction: row;
  align-items: flex-end;
  justify-content: space-between;
  margin: 14px 0 8px;
}
.hero-date-range {
  display: block;
  font-size: 11.5px;
  color: var(--mileage-hero-muted);
  font-variant-numeric: tabular-nums;
}
.hero-big-wrap {
  display: flex;
  flex-direction: row;
  align-items: baseline;
  gap: 6px;
  margin-top: 2px;
}
.hero-big-num {
  font-family: var(--gl-number);
  font-size: 48px;
  line-height: 1.04;
  font-weight: 800;
  letter-spacing: -0.04em;
  color: var(--mileage-hero-ink);
  font-variant-numeric: tabular-nums;
}
.hero-big-unit {
  font-size: 14px;
  color: var(--mileage-hero-muted);
}
.hero-badge {
  font-size: 11.5px;
  font-weight: 650;
  color: var(--a);
  background-color: var(--mileage-hero-badge-bg);
  padding: 4px 10px;
  border-radius: 999px;
}
.hero-bars-wrap {
  margin-top: 8px;
  padding-top: 10px;
  border-top: 1px solid var(--mileage-hero-grid);
}
.kpi-strip { margin: 0; }
.chart-surface { margin-bottom: 0; }
.card-title {
  font-size: 15px;
  font-weight: 720;
  color: var(--ink);
  margin-bottom: 4px;
}
.load-head { margin-bottom: 8px; }
.load-seg { min-width: 146px; }
.load-seg .seg-item { height: 28px; line-height: 28px; padding: 0 10px; font-size: 12px; }
.review-entry-card {
  margin-bottom: 0;
  background-color: var(--card-tint);
  border-color: var(--mid);
}
.review-copy { margin: 8px 0 4px; font-size: 13px; line-height: 20px; }
.review-btn { width: 100%; max-width: none !important; margin-top: 10px; }
.quick-links-card { padding: 6px 14px; margin-bottom: 0; }
.quick-row {
  width: 100%;
  display: flex;
  flex-direction: row;
  align-items: center;
  justify-content: space-between;
  padding: 12px 2px;
  margin: 0;
  border: 0;
  border-bottom: 1px solid var(--rule);
  border-radius: 0;
  background: transparent;
  color: var(--ink);
}
.quick-row:last-child { border-bottom: 0; }
.quick-label { font-size: 14px; font-weight: 600; color: var(--ink); }

.day-act-card { margin-bottom: 0; }
.group-activity { border-top: 1px solid var(--rule); padding: 10px 0; }
.act-km { font-size: 15px; color: var(--a); }
.detail-link { margin-top: 4px; }

.records-toolbar { margin-bottom: 12px; }
.range-btns { gap: 6px; }
.record-group { margin-bottom: 16px; }
.date-group-head { margin-bottom: 8px; align-items: baseline; }
.date-heading { display: block; color: var(--dim); font-size: 12.5px; font-weight: 650; }
.date-group-sum { font-size: 11.5px; color: var(--mut); }
.activity-card { padding: 16px; margin-bottom: 10px; cursor: pointer; }
.activity-heading { margin-bottom: 10px; align-items: flex-start; gap: 8px; }
.act-left { display: flex; flex: 1; flex-direction: row; align-items: center; flex-wrap: wrap; gap: 6px; min-width: 0; }
.activity-mark { width: 8px; height: 8px; border-radius: 50%; background-color: var(--ok); flex-shrink: 0; }
.activity-mark.is-review { background-color: var(--warn); }
.time-chip { font-size: 11px; font-weight: 600; color: var(--mut); background-color: var(--wash); padding: 2px 7px; border-radius: 999px; font-variant-numeric: tabular-nums; }
.badge-warn { background-color: var(--tone-warning-bg); color: var(--warn); }
.activity-title { margin-bottom: 0; }
.act-dist-num { font-family: var(--gl-number); font-size: 22px; font-weight: 800; color: var(--ink); font-variant-numeric: tabular-nums; white-space: nowrap; flex-shrink: 0; }
.activity-metrics-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 8px;
  padding-top: 10px;
  border-top: 1px solid var(--rule);
}
@media (max-width: 479px) {
  .activity-metrics-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
.act-m-cell { display: flex; flex-direction: column; }
.act-m-val { font-family: var(--gl-number); font-size: 14.5px; font-weight: 700; color: var(--ink); font-variant-numeric: tabular-nums; }
</style>
