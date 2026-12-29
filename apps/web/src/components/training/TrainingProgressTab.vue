<template>
  <div class="gl-tp-grid">
    <div class="gl-tp-col">
      <RollingMileageHeroCard
        :days="days"
        :total-distance-km="training?.summary.total_distance_km ?? null"
        :range-start="training?.range_start ?? null"
        :range-end="training?.range_end ?? null"
        :series="series"
        :loading="loading || seriesLoading"
        :error="seriesError"
        @change-days="$emit('changeDays', $event)"
      />

      <div class="gl-kpi-strip" aria-label="关键统计">
        <div class="gl-kpi-card">
          <span class="gl-kpi-label">已完成训练</span>
          <strong class="gl-num gl-kpi-val">
            <MetricDisplay
              :value="training?.summary.total_sessions ?? null"
              :decimals="0"
              size="md"
              unit="次"
              placeholder="—"
            />
          </strong>
        </div>
        <div class="gl-kpi-card">
          <span class="gl-kpi-label">平均用力程度</span>
          <strong class="gl-num gl-kpi-val gl-kpi-accent">
            {{ avgRpeLabel }}
          </strong>
        </div>
        <div class="gl-kpi-card">
          <span class="gl-kpi-label">RPE 覆盖率</span>
          <strong class="gl-num gl-kpi-val">
            {{ rpeCoverageLabel }}
          </strong>
        </div>
      </div>

      <DistanceTrendChart :series="series" :loading="seriesLoading" />
      <TrainingLoadChart :srpe-items="srpeItems" :native-items="nativeItems" :loading="loadLoading" />
    </div>

    <div class="gl-tp-col">
      <WeeklyReviewEntryCard />

      <TrainingTypeChart :items="training?.items ?? []" :loading="loading" />

      <nav class="gl-quick-card" aria-label="训练快捷入口">
        <button type="button" class="gl-quick-row" @click="$emit('switchTab', 'calendar')">
          <span class="gl-quick-left">
            <AppIcon name="cal" :size="17" color="var(--icon-accent)" />
            <span>训练日历</span>
          </span>
          <AppIcon name="right" :size="15" color="var(--dim)" />
        </button>
        <button type="button" class="gl-quick-row" @click="router.push('/runner-state')">
          <span class="gl-quick-left">
            <AppIcon name="pulse" :size="17" color="var(--icon-accent)" />
            <span>训练状态</span>
          </span>
          <AppIcon name="right" :size="15" color="var(--dim)" />
        </button>
        <button type="button" class="gl-quick-row" @click="router.push('/cycles')">
          <span class="gl-quick-left">
            <AppIcon name="cycle" :size="17" color="var(--icon-accent)" />
            <span>训练周期管理</span>
          </span>
          <AppIcon name="right" :size="15" color="var(--dim)" />
        </button>
        <button type="button" class="gl-quick-row" @click="router.push('/dashboard')">
          <span class="gl-quick-left">
            <AppIcon name="chart" :size="17" color="var(--icon-accent)" />
            <span>更多统计</span>
          </span>
          <AppIcon name="right" :size="15" color="var(--dim)" />
        </button>
      </nav>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from "vue";
import { useRouter } from "vue-router";
import { AppIcon, MetricDisplay } from "@/design-system";
import RollingMileageHeroCard from "./RollingMileageHeroCard.vue";
import DistanceTrendChart from "./DistanceTrendChart.vue";
import TrainingLoadChart from "./TrainingLoadChart.vue";
import TrainingTypeChart from "./TrainingTypeChart.vue";
import WeeklyReviewEntryCard from "./WeeklyReviewEntryCard.vue";
import type {
  DailyLoadPoint,
  MobileSeriesDay,
  MobileTrainingResponse,
  NativeLoadPoint,
} from "@/api/mobileTraining";
import type { RunnerStateSnapshot } from "@/types/runnerState";

const props = defineProps<{
  days: number;
  training: MobileTrainingResponse | null;
  series: MobileSeriesDay[];
  srpeItems: DailyLoadPoint[];
  nativeItems: NativeLoadPoint[];
  snapshot: RunnerStateSnapshot | null;
  loading: boolean;
  seriesLoading: boolean;
  loadLoading: boolean;
  seriesError: string;
}>();

defineEmits<{
  changeDays: [days: number];
  switchTab: [tab: "overview" | "calendar" | "records"];
}>();

const router = useRouter();

const avgRpeLabel = computed(() => {
  const val = props.days === 7
    ? props.snapshot?.recent_training?.average_rpe_7d
    : props.snapshot?.recent_training?.average_rpe_28d;
  return typeof val === "number" && Number.isFinite(val) ? val.toFixed(1) : "—";
});

const rpeCoverageLabel = computed(() => {
  const ratio = props.days === 7
    ? props.snapshot?.data_quality?.rpe_coverage_7d
    : props.snapshot?.data_quality?.rpe_coverage_28d;
  const sessions = props.training?.summary?.total_sessions ?? 0;
  return typeof ratio === "number" && sessions > 0 ? `${Math.round(ratio * 100)}%` : "暂无";
});
</script>

<style scoped>
.gl-tp-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 16px;
}

@media (min-width: 1024px) {
  .gl-tp-grid {
    grid-template-columns: minmax(0, 1.48fr) minmax(320px, 1fr);
    align-items: start;
    gap: 20px;
  }
}

.gl-tp-col {
  display: flex;
  flex-direction: column;
  gap: 16px;
  min-width: 0;
}

.gl-kpi-strip {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
}

.gl-kpi-card {
  background: var(--paper);
  border: 1px solid var(--edge);
  border-radius: var(--radius-md);
  padding: 14px 16px;
  box-shadow: var(--sh);
  transition: transform var(--dur-fast) var(--curve), border-color var(--dur-fast) ease, box-shadow var(--dur-fast) var(--curve);
}

.gl-kpi-card:hover {
  border-color: var(--mid);
  transform: translateY(-1px);
}

.gl-kpi-label {
  display: block;
  font-size: 12px;
  color: var(--dim);
}

.gl-kpi-val {
  display: block;
  margin-top: 4px;
  font-size: clamp(20px, 3vw, 26px);
  font-weight: 800;
  line-height: 1.1;
  color: var(--ink);
}

.gl-kpi-val small {
  font-size: 12px;
  font-weight: 550;
  color: var(--dim);
  margin-left: 3px;
}

.gl-kpi-accent {
  color: var(--a);
}

.gl-quick-card {
  background: var(--paper);
  border: 1px solid var(--edge);
  border-radius: var(--radius-lg);
  padding: 6px 16px;
  box-shadow: var(--sh);
}

.gl-quick-row {
  width: 100%;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 13px 2px;
  border: 0;
  border-bottom: 1px solid var(--rule);
  background: transparent;
  color: var(--ink);
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
  transition: color var(--dur-fast) ease, transform var(--dur-micro) var(--curve);
}

.gl-quick-row:last-child {
  border-bottom: 0;
}

.gl-quick-row:hover {
  color: var(--a);
}

.gl-quick-row:active {
  opacity: 0.86;
}

.gl-quick-left {
  display: flex;
  align-items: center;
  gap: 10px;
}

@media (max-width: 479px) {
  .gl-kpi-card { padding: 12px 10px; }
  .gl-kpi-strip { gap: 8px; }
}
</style>
