<template>
  <section class="metrics-section" aria-labelledby="runner-metrics-title">
    <div class="section-heading">
      <span>训练记录</span>
      <h2 id="runner-metrics-title">核心指标</h2>
    </div>
    <div class="metrics-groups">
      <article class="metrics-group">
        <h3>最近 7 天</h3>
        <div class="metric-grid-local">
          <div v-for="item in recentItems" :key="item.label" class="metric-item">
            <span>{{ item.label }}</span>
            <strong>{{ item.value }}</strong>
            <small v-if="item.note" class="metric-note">{{ item.note }}</small>
          </div>
        </div>
      </article>
      <article class="metrics-group">
        <h3>最近 28 天</h3>
        <div class="metric-grid-local">
          <div v-for="item in monthlyItems" :key="item.label" class="metric-item">
            <span>{{ item.label }}</span>
            <strong>{{ item.value }}</strong>
            <small v-if="item.note" class="metric-note">{{ item.note }}</small>
          </div>
        </div>
      </article>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed } from "vue";
import type { RunnerStateSnapshot } from "@/types/runnerState";
import { formatCount, formatDistance, formatMinutes, formatPercent, formatRpe } from "@/utils/runnerStateFormat";

const props = defineProps<{ snapshot: RunnerStateSnapshot }>();

const recentItems = computed(() => [
  { label: "总跑量", value: formatDistance(props.snapshot.recent_training.distance_7d_km) },
  { label: "总训练时长", value: formatMinutes(props.snapshot.recent_training.duration_7d_minutes) },
  {
    label: "已完成训练",
    value: formatCount(props.snapshot.recent_training.completed_sessions_7d ?? props.snapshot.recent_training.sessions_7d),
    note:
      props.snapshot.recent_training.sessions_7d !== props.snapshot.recent_training.completed_sessions_7d
        ? `含未完成/待核对共 ${props.snapshot.recent_training.sessions_7d} 条`
        : "",
  },
  { label: "高强度次数", value: formatCount(props.snapshot.derived_metrics?.high_intensity_sessions_7d) },
  { label: "平均 RPE", value: formatRpe(props.snapshot.recent_training.average_rpe_7d) },
  { label: "计划完成率", value: formatPercent(props.snapshot.recent_training.completion_rate_7d) },
]);

const monthlyItems = computed(() => [
  { label: "总跑量", value: formatDistance(props.snapshot.recent_training.distance_28d_km) },
  {
    label: "周均跑量",
    value: formatDistance(
      props.snapshot.recent_training.distance_28d_km === null || props.snapshot.recent_training.distance_28d_km === undefined
        ? null
        : props.snapshot.recent_training.distance_28d_km / 4,
    ),
  },
  {
    label: "已完成训练",
    value: formatCount(props.snapshot.recent_training.completed_sessions_28d ?? props.snapshot.recent_training.sessions_28d),
    note:
      props.snapshot.recent_training.sessions_28d !== props.snapshot.recent_training.completed_sessions_28d
        ? `含未完成/待核对共 ${props.snapshot.recent_training.sessions_28d} 条`
        : "",
  },
  { label: "活跃 7 日桶", value: formatCount(props.snapshot.derived_metrics?.active_weeks_28d, "个") },
  { label: "关键课次数", value: formatCount(props.snapshot.intensity.quality_sessions_28d) },
  { label: "高强度距离比例", value: formatPercent(props.snapshot.intensity.hard_distance_ratio_28d) },
  { label: "计划完成率", value: formatPercent(props.snapshot.recent_training.completion_rate_28d) },
]);
</script>

<style scoped>
.metrics-section { padding: 18px; border: 1px solid var(--edge); border-radius: var(--radius-lg); background: var(--paper); box-shadow: var(--sh); }
.section-heading span { color: var(--a); font-size: 12px; font-weight: 700; }
.section-heading h2 { margin: 4px 0 0; font-size: 19px; color: var(--ink); }
.metrics-groups { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; margin-top: 16px; }
.metrics-group { min-width: 0; padding: 14px; border: 1px solid var(--rule); border-radius: var(--radius-md); background: var(--subtle); }
.metrics-group h3 { margin: 0 0 12px; color: var(--ink); font-size: 15px; }
.metric-grid-local { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
.metric-item { min-width: 0; padding: 10px 12px; border-radius: var(--radius-sm); background: var(--paper); border: 1px solid var(--rule); }
.metric-item span { display: block; color: var(--dim); font-size: 11.5px; }
.metric-item strong { display: block; margin-top: 5px; overflow-wrap: anywhere; color: var(--ink); font-size: 16px; font-family: var(--font-num); }
.metric-note { display: block; margin-top: 2px; font-size: 11px; color: var(--mut); }

@media (max-width: 900px) { .metrics-groups { grid-template-columns: 1fr; } }
@media (max-width: 420px) { .metric-grid-local { grid-template-columns: 1fr; } }
</style>
