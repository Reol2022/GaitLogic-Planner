<template>
  <!-- #ifdef H5 -->
  <DesktopNav active="/pages/training/detail" />
  <!-- #endif -->
  <scroll-view :class="themeClass" :style="themeStyle" scroll-y class="screen">
    <view class="page detail-page">
      <text class="subtitle">活动记录与设备分段详情，仅展示已存储与校验后的事实。</text>
      <StatePanel :loading="loading" :error="error" :empty="!loading && data == null" empty-text="暂无训练详情。" @retry="() => load(selectedRef)" />

      <view v-if="data != null" class="grid-2-eq detail-grid">
        <!-- Left Column: Summary & Activity Metrics -->
        <view class="detail-col">
          <view v-if="data.record != null" class="card hero detail-overview">
            <text class="hero-label">日志汇总 · {{ data.record.date }}</text>
            <view class="detail-big-wrap">
              <text class="big-distance-num">{{ metric(data.record.distance_km) }}</text>
              <text class="unit" style="font-size: 16px">km</text>
            </view>
            <view class="hero-facts detail-facts">
              <view class="hero-fact-cell">
                <text class="label">用时</text>
                <text class="fact">{{ duration(data.record.duration_seconds) }}</text>
              </view>
              <view class="hero-fact-cell">
                <text class="label">平均配速</text>
                <text class="fact">{{ pace(data.record.average_pace_seconds_per_km) }}</text>
              </view>
            </view>
          </view>

          <view class="card">
            <text class="item-title">关联设备活动</text>
            <view v-if="data.selection_required" class="notice"><text class="notice-text">此日志关联多条活动，请选择一条查看分段；不会自动拼接。</text></view>
            <text v-if="data.activities.length === 0" class="muted">没有关联设备活动，仅展示日志事实。</text>
            <view v-if="data.activities.length > 0">
              <view v-for="activity in data.activities" :key="activity.activity_ref" class="device-row">
                <view class="row">
                  <text class="item-title">{{ metric(activity.distance_km, ' km') }}</text>
                  <text class="muted">{{ activity.date }} · {{ duration(activity.duration_seconds) }}</text>
                </view>
                <button :disabled="loading" class="secondary" @click="load(activity.activity_ref)">
                  {{ data.selected_activity?.activity_ref === activity.activity_ref ? '当前活动 · 重新读取' : '选择此活动' }}
                </button>
              </view>
            </view>
          </view>

          <view v-if="data.selected_activity != null" class="card">
            <text class="item-title">本次活动指标</text>
            <view class="detail-metric-grid">
              <view class="dm-cell"><text class="label">用时</text><text class="dm-val">{{ duration(data.selected_activity.duration_seconds) }}</text></view>
              <view class="dm-cell"><text class="label">配速</text><text class="dm-val">{{ pace(data.selected_activity.average_pace_seconds_per_km) }}</text></view>
              <view class="dm-cell"><text class="label">平均心率</text><text class="dm-val">{{ metric(data.selected_activity.average_heart_rate_bpm, ' bpm') }}</text></view>
              <view class="dm-cell"><text class="label">最高心率</text><text class="dm-val">{{ metric(data.selected_activity.max_heart_rate_bpm, ' bpm') }}</text></view>
              <view class="dm-cell"><text class="label">累计爬升</text><text class="dm-val">{{ metric(data.selected_activity.elevation_gain_m, ' m') }}</text></view>
              <view class="dm-cell"><text class="label">平均步频</text><text class="dm-val">{{ metric(data.selected_activity.average_cadence_spm, ' spm') }}</text></view>
              <view class="dm-cell"><text class="label">平均功率</text><text class="dm-val">{{ metric(data.selected_activity.average_running_power_w, ' W') }}</text></view>
              <view class="dm-cell"><text class="label">暂停时长</text><text class="dm-val">{{ duration(data.selected_activity.pause_total_seconds) }}</text></view>
            </view>
            <view class="divider" />
            <text class="body">活动 RPE · {{ effort(data.selected_activity.rpe) }}</text>
            <text class="muted">{{ data.selected_activity.rpe_evidence?.source === 'garmin' ? 'Garmin 中填写的用户自评，仅属于这条活动，不代表整堂课 RPE。' : '评分仅属于选中活动；没有明确来源时不推断整堂课用力程度。' }}</text>
            <text class="muted spaced">来源：{{ sourceLabel(data.selected_activity.source) }} · 同步于 {{ formatDateTime(data.selected_activity.fetched_at) }}</text>
          </view>
        </view>

        <!-- Right Column: Stored Segments & Validation -->
        <view class="detail-col">
          <view class="card">
            <text class="item-title">已存储分段</text>
            <view class="callout callout-amber">
              <text class="notice-text">分段状态：{{ segmentStatusLabel(data.segment_validation.detail_status) }}。{{ data.segment_validation.structure_complete === true ? '分段数据完整。' : '分段数据不完整或未经完整校验，不据此推断整场训练。' }}</text>
            </view>
            <text v-if="data.selected_activity != null" class="muted spaced">原始存储圈：{{ data.raw_segments_complete === true ? '已全部返回' : data.raw_segments_complete === false ? '未完整返回或不可用' : '完整性未知' }}。这不代表圈之间可相加。</text>

            <text v-if="data.normalized_segments.length === 0" class="muted spaced">暂无规范化分段。不推算公里分段。</text>
            <view v-else class="segment-table">
              <view class="split-row split-hdr">
                <text>#</text>
                <text>距离</text>
                <text>配速</text>
                <text>心率</text>
              </view>
              <view v-for="segment in data.normalized_segments" :key="segment.index" class="split-row">
                <text class="num">{{ segment.index }}</text>
                <text class="num">{{ metric(segment.distance_m, 'm') }}</text>
                <text class="num">{{ pace(segment.average_pace_seconds_per_km) }}</text>
                <text class="num">{{ metric(segment.average_heart_rate_bpm, '') }}</text>
              </view>
            </view>

            <button v-if="data.selected_activity != null && (data.segments?.length || 0) > 0" class="secondary spaced" @click="showRaw = !showRaw">
              {{ showRaw ? '收起原始圈' : '查看原始存储圈（不参与求和）' }}
            </button>
            <view v-if="showRaw" class="raw-box">
              <text class="muted">以下保留原始圈序号和类型，不默认每圈为一公里；汇总圈可能重叠。</text>
              <view v-for="segment in data.segments" :key="'raw' + segment.index" class="data-row">
                <text class="body">原始圈 {{ segment.index }} · {{ segment.lap_type || segment.role || '未知类型' }}</text>
                <text class="muted">{{ metric(segment.distance_m, 'm') }} · {{ duration(segment.duration_seconds) }}</text>
              </view>
            </view>
          </view>
        </view>
      </view>
    </view>
  </scroll-view>
</template>

<script setup lang="ts">
// #ifdef H5
import DesktopNav from '../../components/common/DesktopNav.vue'
// #endif
import { useTheme, themeStyle } from '../../services/theme'
import { ref } from 'vue'
import { onLoad, onShow, onHide, onUnload } from '@dcloudio/uni-app'
import { api, requireAuth } from '../../services/runtime'
import { ApiError } from '../../services/api/client'
import { trainingRef } from '../../utils/training-ref'
import { metric, pace, duration, effort, sourceLabel } from '../../utils/display'

function segmentStatusLabel(status?: string): string {
  const map: Record<string, string> = {
    VALID: '结构完整',
    COMPLETE: '结构完整',
    SUMMARY_ONLY: '仅汇总圈',
    CONFLICTED: '存在重叠冲突',
    PARTIAL: '部分缺失',
    UNAVAILABLE: '暂无分段',
  }
  return map[String(status || '').toUpperCase()] || '暂无分段'
}
function formatDateTime(raw?: string | null): string {
  if (!raw) return '暂无'
  const m = /^(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2})/.exec(raw)
  return m ? `${m[1]} ${m[2]}` : raw
}
import StatePanel from '../../components/common/StatePanel.vue'

interface Activity { activity_ref: string; date: string; distance_km: number | null; duration_seconds: number | null }
interface ActivityDetail extends Activity { elevation_gain_m?: number | null; source?: string; start_time_local?: string; average_pace_seconds_per_km?: number | null; average_heart_rate_bpm?: number | null; max_heart_rate_bpm?: number | null; average_cadence_spm?: number | null; average_running_power_w?: number | null; rpe?: number | null; rpe_evidence?: { source?: string }; pause_total_seconds?: number | null; fetched_at?: string | null }
interface Segment { index: number; distance_m: number | null; duration_seconds: number | null; average_heart_rate_bpm?: number | null; average_pace_seconds_per_km?: number | null; average_cadence_spm?: number | null; lap_type?: string | null; role?: string }
interface Detail { record: { date: string; distance_km: number | null; duration_seconds: number | null; average_pace_seconds_per_km: number | null } | null; activities: Activity[]; selected_activity: ActivityDetail | null; selection_required: boolean; normalized_segments: Segment[]; segments?: Segment[]; raw_segments_complete?: boolean; segment_validation: { detail_status?: string; structure_complete?: boolean }; limitations: string[] }

const data = ref<Detail | null>(null); const error = ref(''); const loading = ref(false); const showRaw = ref(false)
let recordRef = ''; let selectedRef = ''; let generation = 0; let cancel: (() => void) | null = null
function stop(): void { generation++; cancel?.(); cancel = null; loading.value = false }
function hide(): void { stop(); data.value = null; showRaw.value = false }
async function load(activityRef = ''): Promise<void> {
  stop(); selectedRef = activityRef; data.value = null; showRaw.value = false; const current = generation; loading.value = true
  try {
    if (recordRef.length === 0) { error.value = '缺少训练记录引用，请从训练列表重新打开。'; return }
    if (!(await requireAuth())) { if (current === generation) error.value = '请登录后查看训练详情。'; return }
    if (current !== generation) return
    const operation = api.get<Detail>('/mobile/training/detail?record_ref=' + encodeURIComponent(recordRef) + (activityRef.length > 0 ? '&activity_ref=' + encodeURIComponent(activityRef) : ''))
    cancel = () => operation.cancel(); const result = await operation.promise
    if (current === generation) { data.value = result; error.value = '' }
  } catch (cause: unknown) {
    if (current !== generation) return
    if (!(cause instanceof ApiError)) error.value = '训练详情暂未读取到，请稍后重试。'
    else if (cause.reason === 'RESOURCE_NOT_FOUND') error.value = '未找到这条训练记录，请返回活动列表刷新后再打开。'
    else if (cause.reason === 'DATA_UNAVAILABLE') error.value = '记录缺少生成详情所需的数据。'
    else if (cause.reason === 'INVALID_ARGUMENT') error.value = '训练记录引用无效，请返回活动列表重新打开。'
    else if (cause.status === 404) error.value = '当前服务没有返回训练详情接口，请确认连接的是已更新的后端。'
    else error.value = cause.message
  } finally { if (current === generation) loading.value = false }
}
onLoad((options) => { recordRef = trainingRef(options?.['record_ref']) ?? ''; selectedRef = trainingRef(options?.['activity_ref'], true) ?? '' })
onShow(() => { void load(selectedRef) }); onHide(hide); onUnload(hide)
const themeClass = useTheme()
</script>

<style scoped>
.detail-col { display: flex; flex-direction: column; gap: 14px; }
.detail-overview { padding: 20px; margin-bottom: 0; }
.detail-big-wrap { display: flex; flex-direction: row; align-items: baseline; gap: 6px; margin: 6px 0 10px; }
.detail-facts { padding: 10px 0 0; border-top: 1px solid var(--rule); }
.detail-metric-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; margin-top: 10px; }
.dm-cell { padding: 10px 12px; border-radius: 12px; background-color: var(--wash); }
.dm-val { display: block; font-family: var(--gl-number); font-size: 16px; font-weight: 750; color: var(--ink); font-variant-numeric: tabular-nums; }
.device-row { padding: 10px 0; border-bottom: 1px solid var(--rule); }
.device-row:last-child { border-bottom: 0; }
.segment-table { margin-top: 12px; }
.split-row {
  display: grid;
  grid-template-columns: 36px 1fr 1fr 64px;
  padding: 9px 6px;
  align-items: center;
  border-bottom: 1px solid var(--rule);
  font-size: 13.5px;
  color: var(--ink);
}
.split-hdr { font-size: 11.5px; font-weight: 650; color: var(--dim); background-color: var(--wash); border-radius: 8px; border-bottom: 0; }
.raw-box { margin-top: 10px; padding: 12px; border-radius: 12px; background-color: var(--wash); }
</style>
