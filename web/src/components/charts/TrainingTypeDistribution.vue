<template>
  <view>
    <view class="type-modes">
      <button :class="mode === 'cycle' ? 'type-mode type-mode-active' : 'type-mode'" @click="choose('cycle')">当前周期</button>
      <button :class="mode === 'month' ? 'type-mode type-mode-active' : 'type-mode'" @click="choose('month')">月跑量</button>
      <button :class="mode === 'week' ? 'type-mode type-mode-active' : 'type-mode'" @click="choose('week')">周跑量</button>
    </view>
    <StatePanel :loading="loading" :error="error" :empty="resolved && distribution.cycle.length === 0"
      :empty-text="cycleName ? '当前周期暂无课表。' : '暂无已启用的训练周期。'" @retry="load" />
    <view v-if="!loading && !error && distribution.cycle.length > 0">
      <text class="type-context">{{ cycleName }} · {{ mode === 'month' ? '按课表月份' : mode === 'week' ? '按训练块 / 周' : '周期内全部课表' }}</text>
      <TrainingTypeDonut :key="mode" :items="distribution.cycle" :buckets="buckets" />
      <text class="type-context">有实际跑量时优先计入，否则采用计划公里。次数按课表条数统计。</text>
    </view>
  </view>
</template>
<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { api, auth } from '../../services/runtime'
import { dismissChartSelection } from '../../services/chart-selection'
import { typeDistribution } from '../../domain/training-type-distribution'
import type { CycleBlock, CycleWorkout, TypeBucket } from '../../domain/training-type-distribution'
import StatePanel from '../common/StatePanel.vue'
import TrainingTypeDonut from './TrainingTypeDonut.vue'

type Mode = 'cycle' | 'month' | 'week'
const mode = ref<Mode>('cycle')
const cycleName = ref('')
const workouts = ref<CycleWorkout[]>([])
const blocks = ref<CycleBlock[]>([])
const loading = ref(false)
const error = ref('')
const resolved = ref(false)
const distribution = computed(() => typeDistribution(workouts.value, blocks.value))
const buckets = computed((): TypeBucket[] | undefined => mode.value === 'cycle' ? undefined :
  mode.value === 'month' ? distribution.value.month : distribution.value.week)
let generation = 0
let cancel: (() => void) | null = null
function choose(next: Mode): void {
  if (mode.value === next) return
  dismissChartSelection()
  mode.value = next
}
function reset(): void {
  generation++
  cancel?.()
  cancel = null
  loading.value = false; resolved.value = false; cycleName.value = ''; workouts.value = []; blocks.value = []; error.value = ''
}
async function load(): Promise<void> {
  reset()
  const current = generation, epoch = auth.epoch()
  loading.value = true
  try {
    const lifecycle = api.get<{ active_cycle: { id: number; name: string } | null }>('/training-cycles/lifecycle')
    cancel = () => lifecycle.cancel()
    const state = await lifecycle.promise
    if (current !== generation || epoch !== auth.epoch()) return
    const cycle = state.active_cycle
    if (cycle != null) {
      if (!Number.isSafeInteger(cycle.id) || cycle.id < 1) throw new Error('invalid cycle')
      cycleName.value = cycle.name
      const query = '?cycle_id=' + cycle.id
      const plan = api.get<CycleWorkout[]>('/planned-workouts' + query)
      const weeks = api.get<CycleBlock[]>('/training-blocks' + query)
      cancel = () => { plan.cancel(); weeks.cancel() }
      const [planRows, weekRows] = await Promise.all([plan.promise, weeks.promise])
      if (current !== generation || epoch !== auth.epoch()) return
      workouts.value = planRows; blocks.value = weekRows
    }
    resolved.value = true
  } catch {
    if (current === generation && epoch === auth.epoch()) {
      cancel?.()
      error.value = '训练类型分布读取失败，请重试。'
    }
  } finally { if (current === generation) { loading.value = false; cancel = null } }
}
const removeInvalidation = auth.onInvalidate?.(reset)
onMounted(load)
onUnmounted(() => { removeInvalidation?.(); reset() })
</script>
<style scoped>
.type-modes { display:flex;flex-direction:row; margin:8px 0; padding:3px; border-radius:9px; background-color:var(--tone-control); }
.type-mode { flex:1; line-height:32px; border-width:0; border-radius:7px; padding:0 4px; font-size:13px; color:var(--tone-muted); background-color:transparent; }
.type-mode::after { border:none; }
.type-mode-active { background-color:var(--tone-surface); color:var(--tone-primary-ink); font-weight:700; }
.type-context { color:var(--tone-muted); font-size:12px; line-height:18px; margin:3px 0; }
</style>
