<template>
  <!-- #ifdef H5 -->
  <DesktopNav active="/pages/analytics/index" />
  <!-- #endif -->
  <scroll-view :class="themeClass" :style="themeStyle" scroll-y class="screen"><view class="page analytics-layout">
    <text class="title">训练统计</text>
    <text class="subtitle">按日期查看跑量变化。</text>
    <view class="row range-control">
      <button :disabled="loading" :class="days === 7 ? 'small-button is-selected' : 'small-button'" @click="changeRange(7)">最近 7 天</button>
      <button :disabled="loading" :class="days === 28 ? 'small-button is-selected' : 'small-button'" @click="changeRange(28)">最近 28 天</button>
      <button :disabled="loading" :class="chartMode === 'bar' ? 'small-button is-selected' : 'small-button'" @click="chartMode = 'bar'">柱状</button>
      <button :disabled="loading" :class="chartMode === 'line' ? 'small-button is-selected' : 'small-button'" @click="chartMode = 'line'">折线</button>
    </view>
    <text class="muted spaced">{{ start }} — {{ end }}</text>
    <StatePanel :loading="loading" :error="error" :empty="data != null && data.items.length === 0" empty-text="所选范围暂无序列数据。" @retry="load" />
    <view v-if="data != null && data.items.length > 0" class="card spaced">
      <view class="row"><text class="item-title">每日训练距离</text><text class="accent-label">{{ chartMode === 'bar' ? '柱状图' : '折线图 · 断线保留缺失' }}</text></view>
      <SeriesBars v-if="chartMode === 'bar'" :items="data.items" />
      <SeriesTrend v-else :items="trendItems" />
    </view>
    <view v-if="data != null" class="card">
      <button class="ui-link" :aria-expanded="showNotes" @click="showNotes = !showNotes">{{ showNotes ? '收起数据说明' : '查看数据说明' }}</button>
      <view v-if="showNotes" class="spaced">
        <text class="body">柱高与折线点仅表示已记录的每日距离。缺失距离不会自动补为 0，无记录日不代表已确认休息。</text>
        <text v-if="data.unresolved_activity_count > 0" class="muted spaced">尚有 {{ data.unresolved_activity_count }} 条设备活动待确认归属，暂未计入统计。</text>
        <text v-for="(gap, index) in data.gaps" :key="'g' + index" class="muted">· {{ gapLabel(gap) }}</text>
      </view>
    </view>
  </view></scroll-view>
</template>
<script setup lang="ts">
// #ifdef H5
import DesktopNav from '../../components/common/DesktopNav.vue'
// #endif
import { useTheme, themeStyle } from '../../services/theme'
import { computed, ref } from 'vue'
import { onShow, onHide, onUnload } from '@dcloudio/uni-app'
import { api, requireAuth } from '../../services/runtime'
import { dateOffset } from '../../utils/display'
import StatePanel from '../../components/common/StatePanel.vue'
import SeriesBars from '../../components/charts/SeriesBars.vue'
import SeriesTrend from '../../components/charts/SeriesTrend.vue'
interface Series { as_of: string; range_start: string; range_end: string; items: { date: string; distance_km: number | null; session_count: number; missing_distance_count: number; status: string }[]; gaps: string[]; unresolved_activity_count: number; limitations?: string[] }
const data = ref<Series | null>(null); const days = ref(7); const chartMode = ref<'bar' | 'line'>('bar'); const start = ref(''); const end = ref(''); const loading = ref(false); const error = ref(''); const showNotes = ref(false)
const trendItems = computed(() => (data.value?.items ?? []).map((day) => (day.status === 'NO_RECORDED_TRAINING' ? { ...day, distance_km: null } : day)))
function gapLabel(code: string): string {
  const labels: Record<string, string> = {
    NO_RECORDED_TRAINING: '部分日期暂无已归档训练记录',
    MISSING_RECORDED_DISTANCE: '部分记录缺失距离，已按未知处理',
    UNRESOLVED_ACTIVITIES_EXCLUDED: '存在待确认归属的设备活动，暂未计入汇总',
  }
  return labels[code] || '部分数据暂不完整'
}
let generation = 0; let cancel: (() => void) | null = null
function stop(): void { generation++; cancel?.(); cancel = null; loading.value = false; data.value = null }
function changeRange(value: number): void { days.value = value; void load() }
async function load(): Promise<void> {
  stop(); const current = generation; loading.value = true
  start.value = ''; end.value = ''
  try {
    if (!await requireAuth()) { if (current === generation) error.value = '请登录后查看统计。'; return }
    if (current !== generation) return
    const anchor = api.get<{ as_of: string }>('/mobile/training?days=7&limit=20'); cancel = () => anchor.cancel(); const window = await anchor.promise
    if (current !== generation) return
    end.value = window.as_of; start.value = dateOffset(end.value, 1 - days.value)
    const operation = api.get<Series>('/mobile/series?start_date=' + start.value + '&end_date=' + end.value); cancel = () => operation.cancel()
    const result = await operation.promise
    if (current === generation) { data.value = result; start.value = result.range_start; end.value = result.range_end; error.value = '' }
  } catch { if (current === generation) error.value = '序列数据读取失败。未用 0 或示例数据替代，请重试。' }
  finally { if (current === generation) loading.value = false }
}
onShow(() => { void load() }); onHide(stop); onUnload(stop)
const themeClass = useTheme()
</script>

<style scoped>
.range-control { padding: 6px; border-radius: 12px; background-color: var(--tone-tab-track); }
.range-note { margin-right: 10px; }
.trend-card { background-color: var(--tone-surface); border-color: var(--tone-line); }
</style>
