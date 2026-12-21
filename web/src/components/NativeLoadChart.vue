<template>
  <div class="panel-body native-panel">
    <el-radio-group v-model="days" size="small">
      <el-radio-button :label="28">28 天</el-radio-button>
      <el-radio-button :label="90">90 天</el-radio-button>
    </el-radio-group>
    <p>每根柱代表一条 Garmin 活动，单位为设备负荷分，不与主观负荷合计。</p>
    <p v-if="loading" role="status">正在读取已同步的活动负荷…</p>
    <p v-else-if="error">暂时无法读取。<button type="button" @click="load">重试</button></p>
    <p v-else-if="!items.length">{{ status === 'NOT_ENABLED' ? '此来源未启用。' : '此时间范围内没有已同步的 Garmin 负荷或训练效果。' }}</p>
    <div ref="chartRoot" v-show="!loading && !error && items.some(item => item.exercise_load !== null)" class="native-chart" role="img" aria-label="Garmin 单次活动负荷柱状图"></div>
    <p v-if="!loading && !error && items.length && items.every(item => item.exercise_load === null)">仅有训练效果，未记录活动负荷分。</p>
    <details v-if="items.length && !loading && !error">
      <summary>逐活动明细（{{ items.length }} 条{{ truncated ? '，已截断' : '' }}）</summary>
      <ul>
        <li v-for="item in items" :key="item.activity_ref">
          {{ item.activity_date }} · 负荷 {{ item.exercise_load ?? '—' }}
          · 有氧效果 {{ item.aerobic_effect ?? '—' }} · 无氧效果 {{ item.anaerobic_effect ?? '—' }}
        </li>
      </ul>
    </details>
    <p>急慢性负荷、最佳区间与负荷重点尚未验证，未用活动负荷推算。</p>
  </div>
</template>

<script setup lang="ts">
import { nextTick, onMounted, onUnmounted, ref, watch } from "vue";
import * as echarts from "echarts";
import { getNativeTrainingLoad, type NativeActivityLoad } from "@/api/trainingReadiness";
import { baseCategoryAxis, baseTooltip, baseValueAxis, CHART_COLORS, nullableMetric } from "@/utils/chartTheme";

const days = ref(28);
const loading = ref(false), error = ref(false), truncated = ref(false);
const status = ref("");
const items = ref<NativeActivityLoad[]>([]);
const chartRoot = ref<HTMLElement | null>(null);
let chart: echarts.ECharts | undefined;
let observer: ResizeObserver | undefined;
let generation = 0;

async function load() {
  const current = ++generation;
  loading.value = true;
  error.value = false;
  items.value = [];
  try {
    const data = await getNativeTrainingLoad(days.value);
    if (current !== generation) return;
    status.value = data.status;
    items.value = [...data.items].reverse();
    truncated.value = data.truncated;
  } catch {
    if (current === generation) error.value = true;
  } finally {
    if (current === generation) loading.value = false;
  }
  await nextTick();
  if (current !== generation || !chartRoot.value || !items.value.some(item => item.exercise_load !== null)) return;
  chart ??= echarts.init(chartRoot.value);
  chart.resize();
  chart.setOption({
    grid: { left: 52, right: 20, top: 36, bottom: 38 },
    tooltip: baseTooltip({ valueFormatter: (v: unknown) => (v === "-" || v == null ? "暂无" : `${v} 分`) }),
    xAxis: baseCategoryAxis(items.value.map(item => item.activity_date.slice(5))),
    yAxis: baseValueAxis("设备负荷分", { min: 0 }),
    series: [{
      name: "活动负荷",
      type: "bar",
      barMaxWidth: 26,
      data: items.value.map(item => nullableMetric(item.exercise_load)),
      itemStyle: { color: CHART_COLORS.actual, borderRadius: [5, 5, 0, 0] },
    }],
  });
}

watch(days, load);
onMounted(() => {
  if (chartRoot.value && typeof ResizeObserver !== "undefined") {
    observer = new ResizeObserver(() => chart?.resize());
    observer.observe(chartRoot.value);
  }
  void load();
});
onUnmounted(() => { generation++; observer?.disconnect(); chart?.dispose(); });
</script>

<style scoped>
.native-chart { width: 100%; min-height: 260px; }
.native-panel p { margin: 10px 0; color: var(--gl-text-muted); font-size: 13px; line-height: 1.6; }
.native-panel ul { max-height: 220px; overflow: auto; padding-left: 18px; color: var(--gl-text-secondary); font-size: 13px; font-variant-numeric: tabular-nums; }
.native-panel details { margin: 10px 0; padding: 10px 14px; border: 1px solid var(--gl-border-subtle); border-radius: var(--gl-radius-sm); background: var(--gl-bg-subtle); }
.native-panel summary { cursor: pointer; font-size: 13px; font-weight: 600; color: var(--gl-text-secondary); }
</style>
