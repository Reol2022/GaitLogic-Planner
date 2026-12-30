<template>
  <!-- #ifdef H5 -->
  <DesktopNav active="/pages/today/index" />
  <!-- #endif -->
  <view :class="themeClass" class="screen today-screen">
  <view class="tab-heading"><PageHeader title="今日" brand>
    <view class="row"><BrandMark/><button class="sync-pill" @click="platform.navigate('/pages/workspace/sync')">{{garmin?.connected?'Garmin · '+connectionStatus(garmin.status):'设备同步'}}</button></view>
  </PageHeader></view>
  <scroll-view @touchstart="navSwipe.start" @touchmove="navSwipe.move" @touchend="navSwipe.end" @touchcancel="navSwipe.cancel" scroll-y class="tab-content" refresher-enabled :refresher-triggered="refreshing" @refresherrefresh="refresh">
    <view class="page shell-page today-page">
      <view class="day-line">
        <text v-if="today" class="today-date">{{todayLabel(today)}}</text>
        <text v-if="onboarding?.active_cycle_name" class="cycle-name">{{onboarding.active_cycle_name}}</text>
        <button class="ui-link" @click="platform.navigate('/pages/profile/settings')">布局设置</button>
      </view>
      <button v-if="pendingProposals" class="pending-strip" @click="platform.navigate('/pages/profile/mcp-plan-write')">
        <text>{{pendingProposals}} 项课表提案待确认</text><text>去查看 →</text>
      </button>
      <StatePanel :loading="loading.anchor" :error="errors.anchor" @retry="load" />

      <!-- Unified onboarding & lifecycle hero cards -->
      <view v-if="heroMode === 'welcome'" class="card hero lifecycle-card lifecycle-welcome">
        <text class="eyebrow">欢迎使用 GaitLogic</text>
        <text class="hero-title">开始你的第一个训练计划</text>
        <text class="hero-body">你还没有进行中的课表。可以 3 步制定计划，也可以先导入已有课表或按需连接运动设备。</text>
        <button class="primary" @click="platform.navigate('/pages/workspace/ai-plan')">制定训练计划</button>
        <view class="cta-row">
          <button class="secondary cta-half" @click="platform.navigate('/pages/workspace/imports')">导入已有课表</button>
          <button class="secondary cta-half-last" @click="platform.navigate('/pages/workspace/garmin-settings')">连接运动设备</button>
        </view>
        <view class="row lifecycle-footer">
          <button class="ui-link" @click="platform.navigate('/pages/workspace/onboarding')">查看完整引导 ›</button>
          <button v-if="!onboarding?.onboarding_skipped" class="quiet-action skip-link" @click="skipWelcome">暂时跳过</button>
        </view>
      </view>

      <view v-else-if="heroMode === 'pending_draft'" class="card lifecycle-card lifecycle-draft">
        <text class="eyebrow">待确认计划草稿</text>
        <text class="item-title">{{ onboarding?.pending_draft_title || '你有一份待确认的 AI 计划草稿' }}</text>
        <text class="muted">草稿尚未生效，预览并主动确认后才会成为正式训练计划。</text>
        <button class="primary" @click="openPendingDraft">预览并启用计划</button>
      </view>

      <view v-else-if="heroMode === 'has_records_no_plan'" class="card lifecycle-card lifecycle-records">
        <text class="eyebrow">已有训练基础</text>
        <text class="item-title">近 28 天已记录 {{ onboarding?.recent_record_count_28d ?? 0 }} 次训练{{ onboarding?.recent_distance_km_28d != null ? ' · 共 ' + metric(onboarding?.recent_distance_km_28d) + ' 公里' : '' }}</text>
        <text class="muted">目前没有进行中的训练计划。你可以基于已有训练记录生成个性化课表草稿。</text>
        <button class="primary" @click="platform.navigate('/pages/workspace/ai-plan')">基于已有数据制定计划</button>
      </view>

      <view v-else-if="heroMode === 'completed_cycle'" class="card lifecycle-card lifecycle-completed">
        <text class="eyebrow">训练周期已完成</text>
        <text class="item-title">{{ onboarding?.latest_completed_cycle_name || '上一训练周期' }} 已顺利完成</text>
        <text class="muted">历史训练记录已完整保留。你可以回顾周期总结，或开始制定下一个训练周期。</text>
        <view class="cta-row">
          <button class="primary cta-half" @click="platform.navigate('/pages/workspace/ai-plan')">制定下一周期</button>
          <button class="secondary cta-half-last" @click="platform.navigate('/pages/workspace/resources?kind=cycles')">查看周期历史</button>
        </view>
      </view>

      <view class="today-grid" :class="{onboarding:heroMode==='welcome'}">
      <view v-if="heroMode !== 'welcome' || plans?.length || actual?.items.length" class="zone plan-zone">
        <view class="track-art" aria-hidden="true"/>
        <view class="run-head">
          <text class="run-caption">{{ headline }}</text>
          <text v-if="actual?.summary.total_sessions" class="recorded">已记录 {{actual.summary.total_sessions}} 次</text>
          <text v-else class="muted">今日计划</text>
        </view>
        <view v-if="hasDailyTotal && actual?.summary.total_sessions" class="big-distance"><text>{{dailyDistance}}</text> km</view>
        <view v-else-if="plannedToday != null && !actual?.summary.total_sessions" class="big-distance"><text>{{metric(plannedToday)}}</text> km</view>
        <view v-if="actual?.items.length === 1 && actual.details_complete" class="hero-facts">
          <view><text class="label">平均配速</text><text class="fact">{{pace(actual.items[0].average_pace_seconds_per_km)}}</text></view>
          <view><text class="label">时长</text><text class="fact">{{duration(dailyDuration)}}</text></view>
          <view><text class="label">平均心率</text><text class="fact">{{metric(actual.items[0].average_heart_rate,' bpm')}}</text></view>
        </view>
        <text v-if="actual && !hasDailyTotal" class="muted">今日累计跑量尚未确认。</text>
        <view v-if="!activityFirst || !actual?.items.length" class="plan-lines">
          <StatePanel :loading="loading.plan" :error="errors.plan" :empty="plans != null && plans.length === 0" :empty-text="emptyPlanText" @retry="load" />
          <view v-for="(plan,index) in plans" :key="index" class="today-plan">
            <text v-if="plans && plans.length>1" class="muted">第 {{plan.session_index || index+1}} 堂</text>
            <text class="body">{{plan.planned_content || trainingLabel(plan.main_type_normalized,'今日训练计划')}}</text>
            <text v-if="plan.target_pace_text" class="muted">目标配速 {{plan.target_pace_text}}</text>
            <button v-if="plan.id && (!actual?.items.length || plans && plans.length>1)" class="ui-link" @click="openLog(plan.id)">记录训练与反馈 ›</button>
          </view>
        </view>
      <StatePanel :loading="loading.actual" :error="errors.actual" @retry="load" />
      <view v-if="actual != null && actual.items.length > 0" class="card today-activities">
        <view v-for="(record, index) in actual.items" :key="record.record_ref || String(index)" class="actual-item">
          <TodayBreakdown v-if="record.record_ref != null && breakdowns[record.record_ref] != null && hasTodayParts(breakdowns[record.record_ref])" :detail="breakdowns[record.record_ref]" :day="today" @activity="openActivity" />
          <view v-else-if="actual.items.length>1 || !actual.details_complete" class="row simple-run">
            <view class="run-mark" /><view class="col"><text class="run-name">{{ trainingLabel(record.actual_training_type, '跑步记录') }}</text><text class="muted">{{ duration(record.duration_seconds) }} · {{ pace(record.average_pace_seconds_per_km) }}</text></view>
            <text class="run-distance">{{ metric(record.distance_km, ' 公里') }}</text>
          </view>
          <text v-if="record.record_ref != null && detailLoading[record.record_ref]" class="muted">正在读取活动明细…</text>
          <button v-if="record.record_ref != null && !breakdowns[record.record_ref] && !detailLoading[record.record_ref]" class="today-action" @click="loadBreakdown(record.record_ref, generation)">{{ detailErrors[record.record_ref] ? '重试读取明细' : '展开活动明细' }}</button>
          <button v-if="record.record_ref != null && actual.items.length>1" class="today-action" @click="openRecordDetail(record.record_ref)">查看活动详情与分段 ›</button>
        </view>
      </view>
      <text v-if="(actual?.summary.unresolved_activity_count ?? 0) > 0" class="notice-text spaced">另有 {{ actual?.summary.unresolved_activity_count }} 条活动尚未归并，不计入今日跑量。</text>
      <text v-if="actual?.next_cursor != null || actual?.details_complete === false" class="muted">部分记录未显示，今日跑量按服务器汇总计算。</text>

      <view class="single-line">
        <button v-if="actual?.items.length===1 && actual.items[0].record_ref" class="today-action" @click="openRecordDetail(actual.items[0].record_ref)">查看活动详情与分段 ›</button>
        <button v-if="activityFirst && actual?.items.length" class="ui-link" @click="calendar">查看今日计划</button>
        <button v-if="!activityFirst || !actual?.items.length" class="ui-link" @click="platform.navigate('/pages/workspace/resources?kind=workouts')">管理课表 ›</button>
      </view>
      </view>
      <view class="zone ask-zone">
        <view class="row"><text class="section-title">Gilo 洛教练</text><button class="ui-link" @click="askCoach">进入对话 ›</button></view>
        <text class="body">{{actual?.items.length ? '这次训练和计划相差多少？接下来如何安排恢复？' : '结合最近的训练和恢复情况，今天该怎么跑？'}}</text>
        <view v-if="plannedToday != null" class="row ask-plan"><text class="label">计划距离</text><text class="fact">{{metric(plannedToday,' km')}}</text></view>
        <button class="secondary" @click="askCoach">带着问题去问 Gilo →</button>
      </view>
      <view v-if="plans?.length === 1 && plans[0].id && actual?.items.length" class="zone feedback-zone">
        <view class="row"><text class="section-title">训练反馈</text><button class="ui-link" @click="openLog(plans[0].id)">编辑日志 ›</button></view>
        <text class="muted">选择整堂课的用力程度，在日志中核对后保存。</text>
        <view class="rating-row"><button v-for="n in 10" :key="n" class="score" :aria-label="'用力程度 '+n" @click="openLog(plans[0].id,n)">{{n}}</button></view>
      </view>
      <view class="zone week-zone">
        <view class="row"><text class="section-title">本周训练（自然周）</text><text class="muted">{{weekRange}}</text></view>
        <StatePanel :loading="loading.week" :error="errors.week" @retry="load" />
        <view v-if="weekly" class="row week-totals">
          <view><view class="week-value"><text>{{metric(weekly.summary.total_distance_km)}}</text>{{plannedWeek!=null?' / '+metric(plannedWeek):''}} km</view>
          <text class="muted">周一至周日 · 已记录 {{weekly.summary.total_sessions}} 次</text></view>
          <view v-if="completion!=null" class="ring" :style="{background:'conic-gradient(var(--gl-orange) '+Math.min(completion,100)+'%,var(--tone-control) 0)'}"><text>{{completion}}%</text></view>
        </view>
        <view v-if="series?.items.length" class="week-bars" @click="showMore=!showMore">
          <view v-for="bar in weekBars" :key="bar.label" class="day-bar" :class="{current:bar.today}">
            <view class="bar-core" :class="{future:bar.future}" :style="{height:bar.height+'px'}"/><text>{{bar.label}}</text>
          </view>
        </view>
        <button class="today-more" :aria-expanded="showMore" @click="showMore = !showMore">{{showMore?'收起数据说明 ⌃':'每日跑量与数据说明 ⌄'}}</button>
        <SeriesBars v-if="showMore && series?.items.length" :items="series.items" compact />
      </view>
      <view class="zone recovery-zone">
      <view class="section-heading today-section"><text class="section-title section-title-inline">恢复概览</text></view>
      <StatePanel :loading="loading.state" :error="errors.state" @retry="load" />
      <view v-if="snapshot != null" class="recovery-preview">
        <view class="recovery-stat"><text class="label">{{ snapshot.recovery.as_of_date === today ? '昨晚睡眠' : '最近睡眠' }}</text><text class="recovery-value">{{ sleepLabel(snapshot.recovery.sleep_duration_minutes) }}</text></view>
        <view class="recovery-stat"><text class="label">静息心率</text><text class="recovery-value">{{ metric(snapshot.recovery.resting_heart_rate_bpm, ' 次/分') }}</text></view>
        <view class="recovery-stat"><text class="label">HRV</text><text class="recovery-value">{{ metric(snapshot.recovery.hrv_value, ' 毫秒') }}</text></view>
      </view>

        <button class="ui-link" @click="platform.navigate('/pages/workspace/recovery')">记录恢复感受 ›</button>
      </view>
      <view class="zone next-zone">
        <view class="row"><text class="section-title">接下来</text><button class="ui-link" @click="calendar">日历 ›</button></view>
        <StatePanel :loading="loading.schedule" :error="errors.schedule" @retry="load"/>
        <text v-if="schedule && !upcoming.length" class="muted">未来 7 天暂无课表。</text>
        <view v-for="(item,index) in upcoming" :key="index" class="row next-row">
          <text class="muted">{{item.workout_date.slice(5).replace('-','/')}}</text>
          <text class="body">{{item.planned_content || trainingLabel(item.main_type_normalized,'训练')}}</text>
        </view>
      </view>
      </view>
      <view v-if="garmin != null" class="row sync-strip"><text class="muted">佳明 · {{ connectionStatus(garmin.status) }}</text><button class="today-action" @click="platform.navigate('/pages/workspace/sync')">同步管理 ›</button></view>
      <text v-if="garmin?.last_error_code != null || errors.garmin" class="error-text spaced">设备同步状态异常，请在同步管理中查看。</text>
      <view v-if="showMore">
        <view v-if="snapshot != null && (snapshot.recovery.body_battery_end != null || snapshot.recovery.subjective_fatigue != null)" class="row recovery-preview">
          <text v-if="snapshot.recovery.body_battery_end != null" class="muted">身体电量 {{ metric(snapshot.recovery.body_battery_end) }}</text>
          <text v-if="snapshot.recovery.subjective_fatigue != null" class="muted">主观疲劳 {{ metric(snapshot.recovery.subjective_fatigue, '/5') }}</text>
        </view>
        <StatePanel :loading="loading.series" :error="errors.series" @retry="load" />
        <view v-if="series && series.unresolved_activity_count" class="card"><text v-if="series.unresolved_activity_count > 0" class="muted">尚有 {{ series.unresolved_activity_count }} 条活动未归并。</text></view>
        <view v-if="snapshot != null" class="card"><text class="item-title">恢复数据说明</text><text class="muted">数据日期 {{ snapshot.recovery.as_of_date || '暂无' }}</text><text v-for="(note, index) in limitationList([...snapshot.recovery.limitations, ...snapshot.data_quality.limitations])" :key="'r' + index" class="muted">{{ note }}</text><text class="notice-text spaced">恢复数据仅供参考，不代表可以进行高强度训练。</text></view>
        <StatePanel :loading="loading.garmin" :error="errors.garmin" @retry="load" />
        <view v-if="garmin != null" class="card"><view class="row"><text class="item-title">佳明设备</text><text class="badge">{{ connectionStatus(garmin.status) }}</text></view><text class="muted">训练最近同步：{{ garminSyncTime(garmin.last_successful_sync_at, snapshot?.identity?.timezone) }}</text><text class="muted">恢复最近同步：{{ garminSyncTime(garmin.recovery_last_successful_sync_at, snapshot?.identity?.timezone) }}</text></view>
        <button class="secondary" @click="platform.tab('/pages/training/index')">查看训练记录</button>
      </view>
    </view>
  </scroll-view>
  </view>
</template>
<script setup lang="ts">
// #ifdef H5
import DesktopNav from '../../components/common/DesktopNav.vue'
// #endif
import BrandMark from '../../components/common/BrandMark.vue'
import {goToTab} from '../../services/destinations'
import { garminSyncTime, limitationList } from '../../utils/presentation'
import PageHeader from '../../components/common/PageHeader.vue'
import { useTheme } from '../../services/theme'
import { activityFirst, restoreTodayLayout } from '../../services/today-layout'
import { resolveTodayHeroMode, planEmptyLabel, type OnboardingStatusDto } from '../../domain/today-state'
import { ref, reactive, computed } from 'vue'
import { onShow, onHide, onUnload } from '@dcloudio/uni-app'
import { api, requireAuth, platform } from '../../services/runtime'
import { tabSwipe } from '../../utils/swipe'
import { ApiError } from '../../services/api/client'
import { metric, duration, dateOffset, weekStart, connectionStatus, pace } from '../../utils/display'
import { trainingDetailPage } from '../../utils/training-ref'
import type { TodayDetail } from '../../utils/today-breakdown'
import TodayBreakdown from '../../components/training/TodayBreakdown.vue'
import StatePanel from '../../components/common/StatePanel.vue'
import SeriesBars from '../../components/charts/SeriesBars.vue'
onShow(restoreTodayLayout)
interface Plan { id?: number; planned_content: string | null; main_type_normalized: string | null; planned_distance_km: number | null; target_pace_text: string | null; workout_date: string; session_index?: number }
interface Snapshot { identity?: { timezone?: string }; recovery: { as_of_date: string | null; freshness: string; sleep_duration_minutes: number | null; resting_heart_rate_bpm: number | null; hrv_value?: number | null; body_battery_end?: number | null; subjective_fatigue?: number | null; limitations: string[] }; inferred_state: { fatigue_state: string }; data_quality: { data_quality_level: string; limitations: string[] } }
const plans = ref<Plan[] | null>(null)
const snapshot = ref<Snapshot | null>(null)
const onboarding = ref<OnboardingStatusDto | null>(null)
interface Training { as_of: string; items: { record_ref: string | null; actual_training_type?: string | null; distance_km: number | null; duration_seconds: number | null; average_pace_seconds_per_km?: number | null; average_heart_rate?:number|null }[]; summary: { total_distance_km: number | null; total_sessions: number; unresolved_activity_count?: number }; details_complete: boolean | null; next_cursor: string | null }
interface Series { range_start: string; range_end: string; items: { date: string; distance_km: number | null; session_count: number; missing_distance_count: number }[]; unresolved_activity_count: number }
interface Garmin { connected: boolean; status: string; last_successful_sync_at: string | null; recovery_last_successful_sync_at: string | null; last_error_code: string | null }
type ModuleKey = 'anchor' | 'plan' | 'actual' | 'week' | 'series' | 'state' | 'garmin' | 'schedule'
const errors = reactive({ anchor: '', plan: '', actual: '', week: '', series: '', state: '', garmin: '',schedule:'' })
const loading = reactive({ anchor: false, plan: false, actual: false, week: false, series: false, state: false, garmin: false,schedule:false })
const actual = ref<Training | null>(null); const weekly = ref<Training | null>(null); const series = ref<Series | null>(null); const garmin = ref<Garmin | null>(null)
const today = ref('')
const monday = ref('')
const schedule=ref<Plan[]|null>(null)
const pendingProposals=ref(0)
async function loadProposals(current:number){
  try {
    const req=api.get<Array<{state:string}>>('/training-plan-write/proposals')
    cancellations.push(()=>req.cancel())
    const items=await req.promise
    if(current===generation)pendingProposals.value=items.filter(row=>row.state==='PENDING').length
  } catch { /* Feature availability is shown on the permissions page. */ }
}
const headline=computed(()=>{
  const items=plans.value || []
  if(items.length>1)return '今日 '+items.length+' 堂训练'
  if(items.length===1)return trainingLabel(items[0].main_type_normalized,'今日训练')
  return actual.value?.items.length?'今日活动':'今日训练'
})
function sumPlan(items?:Plan[]|null){
  if(!items?.length || items.some(p=>p.main_type_normalized!=='rest' && p.planned_distance_km==null))return null
  return items.reduce((sum,p)=>sum+(p.main_type_normalized==='rest'?0:Number(p.planned_distance_km)),0)
}
const plannedToday=computed(()=>sumPlan(plans.value))
const sunday=computed(()=>monday.value?dateOffset(monday.value,6):'')
const plannedWeek=computed(()=>sumPlan(schedule.value?.filter(p=>p.workout_date<=sunday.value)))
const weekRange=computed(()=>monday.value?[monday.value,sunday.value].map(d=>d.slice(5).replace('-','.')).join('–'):'')
const completion=computed(()=>{
  const km=weekly.value?.summary.total_distance_km
  return km!=null && plannedWeek.value && plannedWeek.value>0?Math.round(km/plannedWeek.value*100):null
})
const upcoming=computed(()=>(schedule.value || []).filter(p=>p.workout_date>today.value).sort((a,b)=>a.workout_date.localeCompare(b.workout_date)).slice(0,3))
const weekBars=computed(()=>{
  if(!monday.value)return []
  const bars=Array.from('一二三四五六日',(label,index)=>{
    const day=dateOffset(monday.value,index)
    const future=day>today.value
    const km=future?sumPlan(schedule.value?.filter(p=>p.workout_date===day)):series.value?.items.find(p=>p.date===day)?.distance_km
    return {label,today:day===today.value,future,km:Number(km||0)}
  })
  const max=Math.max(1,...bars.map(b=>b.km))
  return bars.map(b=>({...b,height:Math.max(2,Math.round(60*b.km/max))}))
})
function calendar(){goToTab({tab:'training',calendar:true})}
function askCoach(){
  goToTab({tab:'coach',prompt:actual.value?.items.length?'这次训练和计划相差多少？接下来如何安排恢复？':'结合最近的训练和恢复情况，今天该怎么跑？'})
}
function openLog(id:number,score?:number){platform.navigate('/pages/workspace/log?workout_id='+id+(score?'&rating='+score:''))}
const showMore = ref(false)
const refreshing = ref(false)
const heroMode = computed(() => resolveTodayHeroMode(
  onboarding.value,
  (plans.value?.length ?? 0) > 0,
  (actual.value?.items.length ?? 0) > 0,
))
const emptyPlanText = computed(() => planEmptyLabel(
  heroMode.value,
  Boolean(errors.garmin || garmin.value?.last_error_code != null),
  Boolean(garmin.value?.connected),
))
const hasDailyTotal = computed(() => {
  const data = actual.value
  if (data != null && (data.summary.total_distance_km ?? 0) === 0 && ((data.summary.unresolved_activity_count ?? 0) > 0 || errors.garmin || garmin.value?.last_error_code != null)) return false
  return data != null && (data.summary.total_distance_km != null || (data.items.length === 0 && data.summary.total_sessions === 0 && data.details_complete === true && data.summary.unresolved_activity_count === 0))
})
const dailyDistance = computed(() => metric(actual.value?.summary.total_distance_km ?? (hasDailyTotal.value ? 0 : null)))
const dailyDuration = computed((): number | null => {
  const data = actual.value
  if (data == null || data.details_complete !== true || data.next_cursor != null || data.items.length === 0 || data.items.length !== data.summary.total_sessions) return null
  let seconds = 0
  for (const item of data.items) {
    if (item.duration_seconds == null || !Number.isFinite(item.duration_seconds) || item.duration_seconds < 0) return null
    seconds += item.duration_seconds
  }
  return seconds
})
function openPendingDraft(): void {
  const id = onboarding.value?.pending_draft_id
  platform.navigate(id != null ? '/pages/workspace/ai-plan?draft_id=' + id : '/pages/workspace/ai-plan')
}
async function skipWelcome(): Promise<void> {
  try {
    const updated = await api.post<OnboardingStatusDto>('/onboarding/skip', {}).promise
    if (updated && typeof updated === 'object') onboarding.value = updated
  } catch { /* Non-blocking fallback. */ }
}
async function refresh(): Promise<void> { refreshing.value = true; try { await load() } finally { refreshing.value = false } }
function hasTodayParts(detail: TodayDetail): boolean {
  return detail.activities.some(item => item.date === today.value)
}
function openRecordDetail(ref: string): void {
  const path = trainingDetailPage(ref)
  if (path != null) platform.navigate(path)
}
function openActivity(ref: string): void {
  if (/^external_activity:[1-9][0-9]{0,17}$/.test(ref)) openRecordDetail(ref)
}
function todayLabel(day: string): string {
  const words = ['日', '一', '二', '三', '四', '五', '六']
  return Number(day.slice(5, 7)) + '月' + Number(day.slice(8, 10)) + '日 · 星期' + words[new Date(day + 'T00:00:00Z').getUTCDay()]
}
function sleepLabel(value: number | null): string {
  if (value == null) return '暂无'
  const minutes = Math.round(value)
  return Math.floor(minutes / 60) + ' 小时 ' + (minutes % 60) + ' 分'
}
function trainingLabel(value: string | null | undefined, fallback: string): string {
  const labels: Record<string, string> = { easy:'轻松跑', easy_with_speed:'轻松跑与加速', tempo:'节奏跑', threshold:'阈值跑', interval:'间歇跑', interval_speed:'间歇跑', long:'长距离', long_run:'长距离', recovery:'恢复跑', race:'比赛', mixed:'混合训练', rest:'休息' }
  return labels[(value || '').toLowerCase()] || (value && /[\u4e00-\u9fff]/.test(value) ? value : fallback)
}
const breakdowns = ref<Record<string, TodayDetail>>({})
const detailLoading = ref<Record<string, boolean>>({})
const detailErrors = ref<Record<string, boolean>>({})
let generation = 0
let cancellations: (() => void)[] = []
const keys: ModuleKey[] = ['anchor', 'plan', 'actual', 'week', 'series', 'state', 'garmin','schedule']
function stop(): void {
  schedule.value=null;pendingProposals.value=0
  generation++; cancellations.forEach((cancel) => cancel()); cancellations = []; keys.forEach((key: ModuleKey) => { loading[key] = false })
  plans.value = null; snapshot.value = null; actual.value = null; weekly.value = null; series.value = null; garmin.value = null; onboarding.value = null
  breakdowns.value = {}; detailLoading.value = {}; detailErrors.value = {}
}
async function loadOnboarding(current: number): Promise<void> {
  try {
    const operation = api.get<OnboardingStatusDto>('/onboarding/status')
    cancellations.push(() => operation.cancel())
    const result = await operation.promise
    if (current === generation && result && typeof result === 'object' && 'lifecycle_stage' in result) {
      onboarding.value = result
    }
  } catch { /* Optional for legacy backends/mocks; never breaks Today view. */ }
}
async function loadBreakdown(ref: string, current: number): Promise<void> {
  if (current !== generation || detailLoading.value[ref] || breakdowns.value[ref]) return
  detailLoading.value[ref] = true
  try {
    const operation = api.get<TodayDetail>('/mobile/training/detail?record_ref=' + encodeURIComponent(ref))
    cancellations.push(() => operation.cancel())
    const detail = await operation.promise
    if (current === generation) { breakdowns.value[ref] = detail; detailErrors.value[ref] = false }
  } catch { if (current === generation) detailErrors.value[ref] = true }
  finally { if (current === generation) detailLoading.value[ref] = false }
}
async function read<T>(key: ModuleKey, path: string, apply: (value: T) => void, current: number): Promise<void> {
  loading[key] = true
  try {
    const operation = api.get<T>(path); cancellations.push(() => operation.cancel()); const value = await operation.promise
    if (current === generation) { apply(value); errors[key] = '' }
  } catch (cause: unknown) { if (current === generation && key === 'garmin' && cause instanceof ApiError && cause.code === 'UNAVAILABLE') {
    garmin.value = null
    errors.garmin = ''
  } else if (current === generation) errors[key] = cause instanceof ApiError ? cause.message : '此模块读取失败，请检查网络或登录状态后重试；失败不代表 0 或无记录。' }
  finally { if (current === generation) loading[key] = false }
}
async function load(): Promise<void> {
  stop(); today.value = ''; monday.value = ''; const current = generation; loading.anchor = true
  try {
    if (!await requireAuth()) { if (current === generation) errors.anchor = '请登录后查看今日训练。'; return }
    if (current !== generation) return
    await read<Training>('anchor', '/mobile/training?days=7&limit=20', (value) => { today.value = value.as_of; monday.value = weekStart(value.as_of) }, current)
    if (current !== generation || today.value.length === 0) return
    const range = '?start_date=' + today.value + '&end_date=' + today.value
    await Promise.all([
      loadOnboarding(current),
      loadProposals(current),
      read<Plan[]>('schedule','/planned-workouts?start_date='+monday.value+'&end_date='+dateOffset(today.value,7),value=>{schedule.value=value},current),
      read<Plan[]>('plan', '/planned-workouts' + range, (value) => { plans.value = value }, current),
      read<Training>('actual', '/mobile/training' + range + '&limit=20', (value) => {
        actual.value = value
        for (const record of value.items.slice(0, 3)) if (record.record_ref != null) void loadBreakdown(record.record_ref, current)
      }, current),
      read<Training>('week', '/mobile/training?start_date=' + monday.value + '&end_date=' + today.value + '&limit=20', (value) => { weekly.value = value }, current),
      read<Series>('series', '/mobile/series?start_date=' + monday.value + '&end_date=' + today.value, (value) => { series.value = value }, current),
      read<{ snapshot: Snapshot }>('state', '/runner-state/current', (value) => { snapshot.value = value.snapshot }, current),
      read<Garmin>('garmin', '/integrations/garmin/status', (value) => { garmin.value = value }, current)
    ])
  } catch { if (current === generation) errors.anchor = '登录验证或服务端日期读取失败，请重新登录后重试。' }
  finally { if (current === generation) loading.anchor = false }
}
onShow(() => { void load() }); onHide(stop); onUnload(stop)
const navSwipe = tabSwipe('/pages/today/index', path => platform.tab(path))
const themeClass = useTheme(true)
</script>

<style scoped>
.today-page .zone .section-heading,.today-page .zone .section-title {margin-top:0}
.today-page .zone .today-plan,.today-page .zone .today-activities {background:transparent;padding:0;border:0;margin:12px 0}
.today-page .zone .today-summary {background:#153d3c}
.today-page .actual-item:last-child {border:0;padding-bottom:0}
.today-page .zone .recovery-stat {padding:6px 0;border:0;background:transparent}
.today-page .zone .gilo-quick-card {margin-top:20px;border:0;cursor:pointer}
.today-page .zone .plan-distance {font-size:25px}
.today-page .zone .plan-name {font-size:20px}
.today-page .zone .plan-heading {margin:8px 0 12px}
.today-page .plan-manage {margin-top:8px;line-height:36px}
.today-page .zone .primary {margin-top:20px}

.shell-page { padding-top: 0; }
.today-screen { background-color: var(--tone-canvas); }
.today-page { padding-top: 0; }
.today-date { color: var(--tone-muted); font-size: 12px; font-weight: 600; margin-bottom: 4px; font-variant-numeric: tabular-nums; }
.today-title { font-size: 28px; line-height: 36px; margin-bottom: 4px; }
.today-section { margin-top: 16px; margin-bottom: 8px; }
.lifecycle-card { padding: 18px; margin-top: 8px; margin-bottom: 6px; }
.lifecycle-welcome { background-color: var(--tone-blue-soft); border-color: var(--tone-brand); }
.lifecycle-draft { background-color: var(--tone-primary-soft); border-color: var(--tone-primary); }
.lifecycle-records { background-color: var(--tone-surface); border-left-width: 3px; border-left-color: var(--tone-primary); }
.lifecycle-completed { background-color: var(--tone-success-bg); border-color: var(--tone-success); }
.lifecycle-footer { margin-top: 10px; }
.skip-link { margin: 0; }
.compact-total { color: var(--tone-primary-ink); font-size: 13px; font-weight: 700; font-variant-numeric: tabular-nums; }
.daily-total { color: var(--tone-accent); font-size: 13px; margin-left: 8px; }
.today-activities { padding: 4px 14px; border: 1px solid; border-color: var(--tone-line); background-color: var(--tone-surface); }
.actual-item { border-bottom: 1px solid; border-bottom-color: var(--tone-line); padding: 8px 0; }
.simple-run { padding: 6px 0; }
.run-mark { width: 8px; height: 8px; border-radius: 4px; background-color: var(--tone-activity); margin-right: 10px; }
.run-name,.run-distance { color: var(--tone-text); font-size: 15px; font-weight: 650; font-variant-numeric: tabular-nums; }
.today-action { align-self: flex-end; margin: 0; padding: 0 2px; line-height: 34px; font-size: 12px; font-weight: 600; color: var(--tone-brand); background-color: transparent; border: 0; }
.today-plan { padding: 14px 16px; border-left-width: 3px; border-left-color: var(--tone-brand); }
.plan-distance { color: var(--tone-text); font-size: 17px; font-weight: 700; font-variant-numeric: tabular-nums; }
.plan-pace { color: var(--tone-brand); font-size: 13px; font-weight: 600; margin-top: 6px; font-variant-numeric: tabular-nums; }
.today-summary { --tone-text: #f8fafc; --tone-muted: #cbd5e1; background-color: var(--tone-hero); border-radius: 14px; padding: 14px 16px; margin-bottom: 10px; }
.summary-label { color: #cbd5e1; font-size: 12px; line-height: 19px; font-variant-numeric: tabular-nums; }
.week-totals { padding: 4px 0; }
.summary-secondary { align-items: flex-end; }
.sync-strip { border-top: 1px solid; border-top-color: var(--tone-line); border-bottom: 1px solid; border-bottom-color: var(--tone-line); padding: 4px 0; margin-top: 6px; }
.plan-heading { justify-content: flex-start; margin-bottom: 6px; }
.plan-icon { width: 20px; height: 20px; margin-right: 9px; }
.plan-name { flex: 1; }
.recovery-preview { display: flex; flex-direction: row; padding: 4px 0; }
.recovery-stat { flex: 1; min-width: 0; margin-right: 8px; padding: 12px 10px; border-radius: 12px; border: 1px solid; border-color: var(--tone-line); background-color: var(--tone-surface); display: flex; flex-direction: column; }
.recovery-value { color: var(--tone-text); font-size: 15px; font-weight: 700; font-variant-numeric: tabular-nums; }
.today-more { align-self: flex-start; color: var(--tone-brand); background-color: transparent; border: 0; font-size: 13px; font-weight: 600; line-height: 36px; margin: 4px 0 0; padding: 0; }
.gilo-quick-card { display: flex; flex-direction: row; align-items: center; justify-content: space-between; margin-top: 10px; padding: 13px 15px; border-radius: 12px; border: 1px solid; border-color: var(--tone-primary); background-color: var(--tone-primary-soft); }
.gilo-quick-title { color: var(--tone-primary-ink); font-size: 14px; font-weight: 700; margin-bottom: 2px; }
.gilo-quick-arrow { color: var(--tone-primary-ink); font-size: 13px; font-weight: 700; margin-left: 10px; }
</style>
