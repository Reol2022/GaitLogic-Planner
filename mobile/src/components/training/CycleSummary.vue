<template>
  <view v-if="cycle" class="cycle-overview cycle-hero" @click="platform.navigate('/pages/workspace/resources?kind=cycles')">
    <view class="cycle-head">
      <text class="cycle-title">{{ cycle }}</text>
      <text class="cycle-manage">管理周期 ›</text>
    </view>
    <text class="cycle-label">最近 28 天累计</text>
    <view class="cycle-foot">
      <view class="cycle-num-wrap">
        <text class="cycle-number">{{ metric(summary?.total_distance_km) }}</text>
        <text class="cycle-unit">km</text>
      </view>
      <text class="cycle-sessions">{{ metric(summary?.total_sessions, ' 次训练') }}</text>
    </view>
  </view>
</template>

<script setup lang="ts">
import { computed, ref, onMounted, onUnmounted } from 'vue'
import { api, auth, platform, requireAuth } from '../../services/runtime'
import { metric } from '../../utils/display'
import { PageScope } from '../../services/page-scope'
import type { OnboardingStatusDto } from '../../domain/today-state'

const scope = new PageScope(() => auth.epoch())
const status = ref<OnboardingStatusDto>()
type Summary = { total_distance_km: number | null; total_sessions: number }
const summary = ref<Summary>()
const cycle = computed(() => status.value?.active_cycle_name)

async function load() {
  const run = scope.begin()
  try {
    if (!(await requireAuth()) || !scope.current(run)) return
    const value = await scope.wait(api.get<OnboardingStatusDto>('/onboarding/status'))
    if (!scope.current(run)) return
    status.value = value
    const training = await scope.wait(api.get<{ summary: Summary }>('/mobile/training?days=28&limit=20'))
    if (scope.current(run)) summary.value = training.summary
  } catch {
    if (scope.current(run)) status.value = undefined
  }
}
function clear() {
  scope.stop()
  status.value = undefined
  summary.value = undefined
}
onMounted(load)
onUnmounted(clear)
</script>

<style scoped>
.cycle-overview {
  cursor: pointer;
  margin-bottom: 14px;
}
.cycle-hero {
  background-color: var(--mileage-hero-bg-start);
  background-image: linear-gradient(148deg, var(--mileage-hero-bg-start) 0%, var(--mileage-hero-bg-end) 100%);
  border: 1px solid var(--mileage-hero-border);
  border-radius: var(--gl-radius-lg);
  padding: 18px 20px;
  box-shadow: var(--sh);
}
.cycle-head {
  display: flex;
  flex-direction: row;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}
.cycle-title {
  font-weight: 720;
  font-size: 16px;
  color: var(--mileage-hero-ink);
}
.cycle-manage {
  font-size: 12px;
  font-weight: 600;
  color: var(--a);
  white-space: nowrap;
}
.cycle-label {
  display: block;
  margin: 18px 0 4px;
  font-size: 12px;
  color: var(--mileage-hero-muted);
}
.cycle-foot {
  display: flex;
  flex-direction: row;
  align-items: baseline;
  justify-content: space-between;
  gap: 10px;
  padding-top: 8px;
  border-top: 1px solid var(--mileage-hero-grid);
}
.cycle-num-wrap {
  display: flex;
  flex-direction: row;
  align-items: baseline;
  gap: 5px;
}
.cycle-number {
  font-family: var(--gl-number);
  font-size: 38px;
  line-height: 1.08;
  font-weight: 800;
  letter-spacing: -0.03em;
  color: var(--num-lg-ink);
  font-variant-numeric: tabular-nums;
}
.cycle-unit {
  font-size: 13px;
  color: var(--mileage-hero-muted);
}
.cycle-sessions {
  font-size: 12.5px;
  font-weight: 600;
  color: var(--a);
  background-color: var(--mileage-hero-badge-bg);
  padding: 4px 10px;
  border-radius: 999px;
}
</style>
