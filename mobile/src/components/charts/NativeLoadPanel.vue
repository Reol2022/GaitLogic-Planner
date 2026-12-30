<template>
  <view>
    <view class="range-row">
      <button class="ui-link" :class="days === 28 ? 'range-active' : ''" @click="change(28)">28 天</button>
      <button class="ui-link" :class="days === 90 ? 'range-active' : ''" @click="change(90)">90 天</button>
    </view>
    <view v-if="hasLoad" class="load-legend">
      <view class="load-key"><view class="trend-swatch" /><text class="note">{{ daily.length > 0 ? 'Garmin 急性负荷' : 'Garmin 单次活动负荷' }}</text></view>
      <view v-if="hasBand" class="load-key"><view class="range-swatch" /><text class="note">Garmin 最佳负荷区间</text></view>
    </view>
    <text v-if="hasLoad && daily.length === 0" class="note">每个点是一条活动，不代表当天累计负荷，也不与 sRPE 合计。</text>
    <StatePanel :loading="loading" :error="error" :empty="items.length === 0 && daily.length === 0" empty-text="此时间范围内暂无已同步的 Garmin 负荷或训练效果。" @retry="load" />
    <SeriesBars v-if="hasLoad && !loading" :items="points" measure="device" line />
    <text v-if="!hasLoad && !loading && items.length > 0" class="note">仅有训练效果，未记录活动负荷分。</text>
    <button v-if="items.length > 0" class="ui-link" @click="showDetails = !showDetails">{{ showDetails ? '收起' : '查看' }}逐活动明细</button>
    <view v-if="showDetails && !loading">
      <text v-for="item in items" :key="item.activity_ref" class="note">{{ item.activity_date }} · 负荷 {{ item.exercise_load ?? '—' }} · 有氧 {{ item.aerobic_effect ?? '—' }} · 无氧 {{ item.anaerobic_effect ?? '—' }}</text>
    </view>
    <text v-if="truncated" class="note">记录已截断，当前仅显示最新记录。</text>
    <text v-if="!loading && !error && !hasBand" class="note">此时间范围内未收到 Garmin 最佳负荷区间，不绘制绿色区域。</text>
  </view>
</template>
<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import StatePanel from '../common/StatePanel.vue'
import SeriesBars from './SeriesBars.vue'
import { api, auth } from '../../services/runtime'
import { dateOffset } from '../../utils/display'
interface NativeItem { activity_ref: string; activity_date: string; exercise_load: number | null; aerobic_effect: number | null; anaerobic_effect: number | null }
interface DailySnapshot { source: string; device_ref: string; snapshot_date: string; acute_load: number | null; optimal_lower: number | null; optimal_upper: number | null }
interface NativeWindow { items: NativeItem[]; truncated: boolean; daily_snapshots?: DailySnapshot[] }
interface DevicePoint { id: string; date: string; device_load: number | null; optimal_lower?: number | null; optimal_upper?: number | null }
const props = defineProps<{ asOf: string }>()
const items = ref<NativeItem[]>([])
const daily = ref<DevicePoint[]>([])
const days = ref(28)
const loading = ref(false)
const error = ref('')
const truncated = ref(false)
const showDetails = ref(false)
let generation = 0
let cancel: (() => void) | null = null
const points = computed((): DevicePoint[] => daily.value.length > 0 ? daily.value : items.value.map((item: NativeItem): DevicePoint =>
  ({ id: item.activity_ref, date: item.activity_date, device_load: item.exercise_load })))
const hasLoad = computed((): boolean => points.value.some((point: DevicePoint): boolean => point.device_load != null))
const hasBand = computed((): boolean => daily.value.some((point: DevicePoint): boolean => point.optimal_lower != null && point.optimal_upper != null))
function numberOrNull(value: number | null | undefined): number | null {
  return value != null && Number.isFinite(value) && value >= 0 ? value : null
}
function snapshotPoints(rows: DailySnapshot[]): DevicePoint[] {
  const start = dateOffset(props.asOf, 1 - days.value)
  const byDate = new Map<string, DailySnapshot>()
  let device = ''
  for (const row of rows) {
    if (row.source !== 'garmin_epoc' || !row.device_ref || !/^\d{4}-\d{2}-\d{2}$/.test(row.snapshot_date) || row.snapshot_date < start || row.snapshot_date > props.asOf) continue
    if ((device && row.device_ref !== device) || byDate.has(row.snapshot_date)) return []
    device = row.device_ref
    byDate.set(row.snapshot_date, row)
  }
  if (!Array.from(byDate.values()).some((row: DailySnapshot): boolean => numberOrNull(row.acute_load) != null)) return []
  const result: DevicePoint[] = []
  const first = Array.from(byDate.keys()).sort()[0]
  for (let offset = 0; offset < days.value; offset++) {
    const date = dateOffset(first, offset)
    if (date > props.asOf) break
    const row = byDate.get(date)
    const lower = numberOrNull(row?.optimal_lower), upper = numberOrNull(row?.optimal_upper)
    const validBand = lower != null && upper != null && upper > lower
    result.push({ id: date, date, device_load: numberOrNull(row?.acute_load),
      optimal_lower: validBand ? lower : null, optimal_upper: validBand ? upper : null })
  }
  return result
}
function change(next: number): void { if (next !== days.value) { days.value = next; void load() } }
async function load(): Promise<void> {
  const current = ++generation
  const epoch = auth.epoch()
  cancel?.(); cancel = null
  items.value = []; daily.value = []; truncated.value = false; error.value = ''; loading.value = true
  try {
    const request = api.get<NativeWindow>('/training-load/native?source=garmin_epoc&days=' + days.value + '&end_date=' + props.asOf)
    cancel = () => request.cancel()
    const result = await request.promise
    if (current === generation && epoch === auth.epoch()) {
      items.value = (result.items ?? []).slice().reverse()
      daily.value = snapshotPoints(result.daily_snapshots ?? [])
      truncated.value = result.truncated
    }
  } catch {
    if (current === generation && epoch === auth.epoch()) error.value = '暂时无法读取 Garmin 负荷。'
  } finally {
    if (current === generation) { loading.value = false; cancel = null }
  }
}
watch((): string => props.asOf, () => { void load() })
onMounted(() => { void load() })
onUnmounted(() => { generation++; cancel?.() })
</script>
<style scoped>
.range-row { display:flex; flex-direction:row; }
.range-active { font-weight:800; background-color:var(--tone-primary-soft); }
.note { color:var(--tone-muted); font-size:12px; line-height:18px; margin:4px 0 8px; }
.load-legend,.load-key { flex-direction:row; align-items:center; }
.load-legend { flex-wrap:wrap; }
.load-key { margin-right:12px; }
.trend-swatch { width:15px; height:3px; border-radius:2px; background-color:#578ad2; margin-right:5px; }
.range-swatch { width:15px; height:8px; border-radius:2px; background-color:#56b986; margin-right:5px; }
</style>
