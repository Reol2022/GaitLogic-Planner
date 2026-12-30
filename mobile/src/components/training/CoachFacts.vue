<template>
  <view class="coach-facts">
    <view class="facts-head">
      <AppIcon name="pulse" :size="16" :color="accentInk" />
      <text class="facts-title">训练上下文</text>
    </view>
    <StatePanel :loading="loading" :error="error" @retry="load" />
    <view class="facts-list">
      <view v-for="item in facts" :key="item.name" class="data-line">
        <text class="data-name">{{ item.name }}</text>
        <text class="data-val">{{ item.value }}</text>
      </view>
    </view>
    <view class="facts-links">
      <button class="fact-link" @click="platform.navigate('/pages/profile/runner-memory')">
        <text>教练记忆</text>
        <AppIcon name="right" :size="14" :color="dimInk" />
      </button>
      <button class="fact-link" @click="platform.navigate('/pages/workspace/weekly')">
        <text>每周复盘</text>
        <AppIcon name="right" :size="14" :color="dimInk" />
      </button>
      <button class="fact-link" @click="platform.navigate('/pages/profile/mcp-plan-write')">
        <text>课表提案</text>
        <AppIcon name="right" :size="14" :color="dimInk" />
      </button>
    </view>
  </view>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted } from 'vue'
import { api, auth, platform } from '../../services/runtime'
import { themeTokens } from '../../services/theme'
import { PageScope } from '../../services/page-scope'
import { metric } from '../../utils/display'
import StatePanel from '../common/StatePanel.vue'
import AppIcon from '../common/AppIcon.vue'

const scope = new PageScope(() => auth.epoch())
const facts = ref<{ name: string; value: string }[]>([])
const error = ref('')
const loading = ref(false)
const accentInk = computed(() => themeTokens.value['--a'])
const dimInk = computed(() => themeTokens.value['--dim'])

async function load() {
  const version = scope.begin()
  error.value = ''
  loading.value = true
  try {
    type Summary = { as_of: string; summary: { total_distance_km: number | null; total_sessions: number } }
    const week = await scope.wait(api.get<Summary>('/mobile/training?days=7&limit=20'))
    if (!scope.current(version)) return
    const range = '?start_date=' + week.as_of + '&end_date=' + week.as_of
    const [day, plans, state] = await Promise.all([
      scope.wait(api.get<Summary>('/mobile/training' + range + '&limit=20')),
      scope.wait(api.get<{ planned_content: string | null }[]>('/planned-workouts' + range)),
      scope.wait(api.get<{ snapshot: { recovery: { hrv_value: number | null } } }>('/runner-state/current')),
    ])
    if (!scope.current(version)) return
    facts.value = [
      { name: '今日计划', value: plans.length ? plans.map((p) => p.planned_content || '训练').join('、') : '暂无' },
      { name: '今日活动', value: metric(day.summary.total_distance_km, ' km') },
      { name: '近 7 天跑量', value: metric(week.summary.total_distance_km, ' km') },
      { name: '近 7 天训练', value: metric(week.summary.total_sessions, ' 次') },
      { name: '最近 HRV', value: metric(state.snapshot.recovery.hrv_value, ' ms') },
    ]
  } catch {
    if (scope.current(version)) error.value = '训练数据暂时无法读取。'
  } finally {
    if (scope.current(version)) loading.value = false
  }
}
onMounted(load)
onUnmounted(() => scope.stop())
</script>

<style scoped>
.coach-facts {
  padding: 16px;
  display: flex;
  flex-direction: column;
}
.facts-head {
  display: flex;
  flex-direction: row;
  align-items: center;
  gap: 7px;
  padding-bottom: 12px;
  border-bottom: 1px solid var(--rule);
}
.facts-title {
  font-size: 14px;
  font-weight: 700;
  color: var(--ink);
}
.facts-list {
  margin-top: 4px;
}
.data-line {
  display: flex;
  flex-direction: row;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 12px 0;
  border-bottom: 1px solid var(--rule);
}
.data-name {
  font-size: 12.5px;
  color: var(--dim);
  flex-shrink: 0;
}
.data-val {
  font-size: 13px;
  text-align: right;
  font-weight: 680;
  color: var(--ink);
  max-width: 60%;
  font-variant-numeric: tabular-nums;
}
.facts-links {
  margin-top: 14px;
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.fact-link {
  width: 100%;
  display: flex;
  flex-direction: row;
  align-items: center;
  justify-content: space-between;
  height: 38px;
  line-height: 38px;
  margin: 0;
  padding: 0 10px;
  border-radius: 10px;
  border: 0;
  background-color: transparent;
  color: var(--mut);
  font-size: 13px;
  font-weight: 550;
}
/* #ifdef H5 */
.fact-link:hover {
  background-color: var(--wash);
  color: var(--a);
}
/* #endif */
</style>
