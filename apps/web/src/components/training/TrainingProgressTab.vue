<template>
  <div class="gl-tp-grid">
    <div class="gl-tp-col">
      <RollingMileageHeroCard
        allow-chart-type-toggle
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
          <span class="gl-kpi-label">训练天数</span>
          <strong class="gl-num gl-kpi-val">
            <MetricDisplay
              :value="trainingDaysValue"
              :decimals="0"
              size="md"
              unit="天"
              placeholder="—"
            />
          </strong>
          <small class="gl-kpi-sub">近 {{ days }} 天有记录日</small>
        </div>
        <div class="gl-kpi-card">
          <span class="gl-kpi-label">独立活动</span>
          <strong class="gl-num gl-kpi-val">
            <MetricDisplay
              :value="activityCountValue"
              :decimals="0"
              size="md"
              unit="条"
              placeholder="—"
            />
          </strong>
          <small class="gl-kpi-sub">{{ activityCountSubtext }}</small>
        </div>
        <div class="gl-kpi-card">
          <span class="gl-kpi-label">平均用力程度</span>
          <strong class="gl-num gl-kpi-val gl-kpi-accent">
            {{ avgRpeLabel }}
          </strong>
          <small class="gl-kpi-sub">Session RPE</small>
        </div>
        <div class="gl-kpi-card">
          <span class="gl-kpi-label">RPE 覆盖率</span>
          <strong class="gl-num gl-kpi-val">
            {{ rpeCoverageLabel }}
          </strong>
          <small class="gl-kpi-sub">按已完成日志</small>
        </div>
      </div>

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
import TrainingLoadChart from "./TrainingLoadChart.vue";
import TrainingTypeChart from "./TrainingTypeChart.vue";
import WeeklyReviewEntryCard from "./WeeklyReviewEntryCard.vue";
import type {
  DailyLoadPoint,
  MobileActivitiesResponse,
  MobileSeriesDay,
  MobileTrainingResponse,
  NativeLoadPoint,
} from "@/api/mobileTraining";
import type { RunnerStateSnapshot } from "@/types/runnerState";

const props = defineProps<{
  days: number;
  training: MobileTrainingResponse | null;
  activitiesSummary?: MobileActivitiesResponse["summary"] | null;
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

const trainingDaysValue = computed<number | null>(() => {
  if (props.activitiesSummary?.training_days != null) return props.activitiesSummary.training_days;
  if (props.series.length > 0) {
    return props.series.filter((d) => d.status === "RECORDED_TRAINING" || d.session_count > 0).length;
  }
  return null;
});

const activityCountValue = computed<number | null>(() => {
  if (props.activitiesSummary?.total_activities != null) return props.activitiesSummary.total_activities;
  return props.training?.summary.total_sessions ?? null;
});

const activityCountSubtext = computed(() => {
  const sum = props.activitiesSummary;
  const logs = sum?.completed_workout_logs ?? props.training?.summary.total_sessions ?? null;
  const unresolved = sum?.unresolved_activity_count ?? props.training?.summary.unresolved_activity_count ?? 0;
  if (unresolved > 0) return `含 ${unresolved} 条待核对`;
  if (logs != null && sum?.total_activities != null && logs !== sum.total_activities) {
    return `日志 ${logs} 条`;
  }
  if (sum?.planned_completed_sessions) return `课表完成 ${sum.planned_completed_sessions} 次`;
  return logs != null ? `日志 ${logs} 条` : "独立跑步记录";
});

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
  width: 100%;
  min-width: 0;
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
  width: 100%;
  min-width: 0;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
}

.gl-kpi-card {
  width: 100%;
  min-width: 0;
  background: var(--paper);
  border: 1px solid var(--edge);
  border-radius: var(--radius-md);
  padding: 13px 14px;
  box-shadow: var(--sh);
  display: flex;
  flex-direction: column;
  transition: transform var(--dur-fast) var(--curve), border-color var(--dur-fast) ease, box-shadow var(--dur-fast) var(--curve);
}

.gl-kpi-card:hover {
  border-color: var(--mid);
  transform: translateY(-1px);
}

.gl-kpi-label {
  display: block;
  font-size: 11.5px;
  color: var(--dim);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.gl-kpi-val {
  display: block;
  margin-top: 4px;
  font-size: clamp(20px, 2.4vw, 25px);
  font-weight: 800;
  line-height: 1.1;
  color: var(--ink);
}

.gl-kpi-sub {
  display: block;
  margin-top: 4px;
  font-size: 11px;
  color: var(--dim);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.gl-kpi-accent {
  color: var(--a);
}

.gl-quick-card {
  width: 100%;
  min-width: 0;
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

@media (max-width: 767px) {
  .gl-kpi-strip {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 10px;
  }
}

@media (max-width: 359px) {
  .gl-kpi-strip {
    gap: 8px;
  }

  .gl-kpi-card {
    padding: 11px 10px;
  }
}
</style>
