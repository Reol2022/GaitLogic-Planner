<template>
  <section class="history-card" aria-labelledby="volume-chart-title">
    <header><div><h2 id="volume-chart-title">跑量趋势</h2><p>缺失值保持为空，不补成 0。</p></div><span>km</span></header>
    <div v-if="items.length" ref="chartRef" class="volume-chart" role="img" aria-label="最近7天与最近28天周均跑量趋势图" />
    <el-empty v-else :image-size="60" description="当前范围没有跑量记录" />
    <div v-if="items.length" class="accessible-table-wrap">
      <table>
        <caption>跑量趋势数据表</caption>
        <thead><tr><th>截止日期</th><th>最近7天</th><th>28天周均</th></tr></thead>
        <tbody><tr v-for="item in items" :key="item.id"><td>{{ formatDate(item.data_cutoff_date) }}</td><td>{{ formatDistance(item.distance_7d_km) }}</td><td>{{ formatDistance(item.distance_28d_weekly_average_km) }}</td></tr></tbody>
      </table>
    </div>
  </section>
</template>

<script setup lang="ts">
import * as echarts from "echarts";
import type { ECharts } from "echarts";
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";
import type { RunnerStateTimelineItem } from "@/types/runnerState";
import { formatDate, formatDistance } from "@/utils/runnerStateFormat";
import { baseCategoryAxis, baseLegend, baseTooltip, baseValueAxis, CHART_COLORS } from "@/utils/chartTheme";

const props = defineProps<{ items: RunnerStateTimelineItem[] }>();
const chartRef = ref<HTMLDivElement | null>(null);
let chart: ECharts | null = null;

async function renderChart() {
  await nextTick();
  if (!chartRef.value || !props.items.length) return;
  chart ||= echarts.init(chartRef.value);
  chart.setOption({
    color: [CHART_COLORS.brand, CHART_COLORS.actual],
    tooltip: baseTooltip({ valueFormatter: (value: number | null) => value === null ? "暂无数据" : `${value} km` }),
    legend: baseLegend({ data: ["最近7天", "28天周均"] }),
    grid: { left: 46, right: 20, top: 44, bottom: 40 },
    xAxis: baseCategoryAxis(
      props.items.map((item) => item.data_cutoff_date.slice(5)),
      { axisLabel: { interval: props.items.length > 12 ? "auto" : 0, color: CHART_COLORS.textMuted, fontSize: 11 } },
    ),
    yAxis: baseValueAxis("km", { min: 0 }),
    series: [
      { name: "最近7天", type: "line", connectNulls: false, smooth: 0.2, symbolSize: 7, lineStyle: { width: 2.5 }, data: props.items.map((item) => item.distance_7d_km ?? null) },
      { name: "28天周均", type: "line", connectNulls: false, smooth: 0.2, symbolSize: 6, lineStyle: { width: 2, type: "dashed" }, data: props.items.map((item) => item.distance_28d_weekly_average_km ?? null) },
    ],
  }, true);
}

function resize() { chart?.resize(); }
watch(() => props.items, renderChart, { deep: true });
onMounted(() => { renderChart(); window.addEventListener("resize", resize); });
onBeforeUnmount(() => { window.removeEventListener("resize", resize); chart?.dispose(); chart = null; });
</script>

<style scoped>
.history-card {
  min-width: 0;
  padding: 18px 20px;
  border: 1px solid var(--edge);
  border-radius: var(--radius-lg);
  background: var(--paper);
  box-shadow: var(--sh);
}
header {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  gap: 16px;
}
h2 {
  margin: 0;
  color: var(--ink);
  font-size: 16.5px;
  font-weight: 700;
}
header p {
  margin: 4px 0 0;
  color: var(--mut);
  font-size: 12.5px;
}
header span {
  color: var(--dim);
  font-size: 12px;
  font-weight: 600;
}
.volume-chart-wrap {
  overflow-x: auto;
  -webkit-overflow-scrolling: touch;
}
.volume-chart {
  width: 100%;
  height: 300px;
  margin-top: 12px;
}
.accessible-table-wrap {
  overflow-x: auto;
  -webkit-overflow-scrolling: touch;
  margin-top: 12px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
}
table {
  width: 100%;
  min-width: 420px;
  border-collapse: collapse;
  font-size: 12.5px;
  font-variant-numeric: tabular-nums;
}
caption {
  padding: 8px 12px;
  color: var(--mut);
  text-align: left;
  font-size: 12px;
  background: var(--wash);
  border-bottom: 1px solid var(--rule);
}
th, td {
  padding: 9px 12px;
  border-bottom: 1px solid var(--rule);
  text-align: left;
  white-space: nowrap;
}
th:not(:first-child), td:not(:first-child) {
  text-align: right;
}
tbody tr:last-child td {
  border-bottom: 0;
}
th {
  color: var(--mut);
  background: var(--wash);
  font-weight: 680;
}
td {
  color: var(--ink);
}
@media (max-width: 680px) {
  .history-card { padding: 14px; }
  .volume-chart { height: 240px; }
}
</style>
