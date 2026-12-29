<template>
  <section class="gl-chart-card">
    <div class="gl-chart-head">
      <h3>训练类型分布</h3>
      <span class="gl-chart-sub">按实际类型汇总（未分类独立保留）</span>
    </div>
    <RefreshingBar :active="Boolean(loading && buckets.length)" label="正在更新训练类型分布" />
    <div v-if="loading && !buckets.length" class="gl-skeleton" style="height: 170px; border-radius: 12px" />
    <p v-else-if="!buckets.length" class="gl-chart-empty">所选周期暂无可统计跑量。</p>
    <div v-else class="gl-type-body" :class="{ 'is-updating': loading }">
      <div ref="chartEl" class="gl-type-donut" />
      <ul class="gl-type-legend">
        <li v-for="b in buckets" :key="b.key">
          <span class="gl-type-dot" :style="{ background: b.color }" />
          <span class="gl-type-label">{{ b.label }}</span>
          <strong class="gl-num">{{ b.km.toFixed(1) }} km</strong>
          <span class="gl-type-pct">{{ b.pct }}%</span>
        </li>
      </ul>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";
import * as echarts from "echarts";
import { RefreshingBar, activeSeedHex, isDarkTheme, useTheme } from "@/design-system";
import type { MobileTrainingItem } from "@/api/mobileTraining";

const props = defineProps<{
  items: MobileTrainingItem[];
  loading?: boolean;
}>();

const { preference } = useTheme();
const chartEl = ref<HTMLElement | null>(null);
let chart: echarts.ECharts | null = null;
let ro: ResizeObserver | null = null;

const TYPE_META: Record<string, { label: string; color: string }> = {
  recovery: { label: "恢复跑", color: "#38bdf8" },
  easy: { label: "轻松跑", color: "#10b981" },
  easy_with_speed: { label: "轻松跑+加速", color: "#34d399" },
  long_run: { label: "长距离", color: "#3b82db" },
  long: { label: "长距离", color: "#3b82db" },
  tempo: { label: "节奏跑", color: "#f59e0b" },
  threshold: { label: "阈值跑", color: "#f97316" },
  interval_speed: { label: "间歇跑", color: "#e11d48" },
  interval: { label: "间歇跑", color: "#e11d48" },
  race: { label: "比赛", color: "#8b5cf6" },
  race_test: { label: "比赛", color: "#8b5cf6" },
  mixed: { label: "混合训练", color: "#64748b" },
  unknown: { label: "未分类", color: "#94a3b8" },
};

const buckets = computed(() => {
  const map = new Map<string, number>();
  for (const item of props.items) {
    if (typeof item.distance_km !== "number" || !Number.isFinite(item.distance_km) || item.distance_km <= 0) continue;
    const raw = (item.actual_training_type || "unknown").toLowerCase();
    const key = TYPE_META[raw] ? raw : "unknown";
    map.set(key, (map.get(key) ?? 0) + item.distance_km);
  }
  const total = [...map.values()].reduce((s, v) => s + v, 0);
  if (total <= 0) return [];
  return [...map.entries()]
    .map(([key, km]) => ({
      key,
      label: TYPE_META[key].label,
      color: TYPE_META[key].color,
      km,
      pct: Math.round((km / total) * 100),
    }))
    .sort((a, b) => b.km - a.km);
});

function cssVar(name: string, fallback: string): string {
  if (typeof window === "undefined") return fallback;
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim() || fallback;
}

function render() {
  if (!chartEl.value || !buckets.value.length) return;
  if (!chart) chart = echarts.init(chartEl.value);
  const paper = cssVar("--paper", "#ffffff");
  const ink = cssVar("--ink", "#141921");
  const allowAnim = !preference.value.reducedMotion;

  chart.setOption(
    {
      animation: allowAnim,
      animationDuration: allowAnim ? 320 : 0,
      animationDurationUpdate: allowAnim ? 260 : 0,
      tooltip: {
        trigger: "item",
        transitionDuration: allowAnim ? 0.18 : 0,
        backgroundColor: paper,
        borderColor: cssVar("--edge", "rgba(20,30,45,0.08)"),
        textStyle: { color: ink, fontSize: 12 },
        formatter: "{b}：{c} km ({d}%)",
      },
      series: [
        {
          type: "pie",
          radius: ["54%", "82%"],
          center: ["50%", "50%"],
          label: { show: false },
          itemStyle: { borderColor: paper, borderWidth: 2 },
          data: buckets.value.map((b) => ({
            name: b.label,
            value: Number(b.km.toFixed(2)),
            itemStyle: { color: b.color },
          })),
        },
      ],
    },
    { notMerge: false },
  );
}

watch(
  () => [buckets.value],
  async () => {
    if (buckets.value.length) {
      await nextTick();
      render();
      if (chartEl.value && ro) {
        ro.disconnect();
        ro.observe(chartEl.value);
      }
    } else if (!props.loading && chart) {
      chart.dispose();
      chart = null;
    }
  },
  { deep: true },
);

watch([isDarkTheme, activeSeedHex, () => preference.value.reducedMotion], () => {
  if (buckets.value.length && chart) render();
});

onMounted(() => {
  if (buckets.value.length) render();
  if (typeof ResizeObserver !== "undefined") {
    ro = new ResizeObserver(() => chart?.resize());
    if (chartEl.value) ro.observe(chartEl.value);
  }
});

onBeforeUnmount(() => {
  ro?.disconnect();
  chart?.dispose();
  chart = null;
});
</script>

<style scoped>
.gl-chart-card {
  background: var(--paper);
  border: 1px solid var(--edge);
  border-radius: var(--radius-lg);
  padding: 18px 20px;
  box-shadow: var(--sh);
}
.gl-chart-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 10px;
}
.gl-chart-head h3 {
  margin: 0;
  font-size: 15px;
  font-weight: 720;
  color: var(--ink);
}
.gl-chart-sub {
  font-size: 11.5px;
  color: var(--dim);
}
.gl-type-body {
  display: grid;
  grid-template-columns: 120px minmax(0, 1fr);
  align-items: center;
  gap: 14px;
  transition: opacity var(--dur-fast) ease;
}
.gl-type-body.is-updating {
  opacity: 0.72;
}
.gl-type-donut {
  width: 120px;
  height: 120px;
}
.gl-type-legend {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 7px;
}
.gl-type-legend li {
  display: grid;
  grid-template-columns: 10px minmax(0, 1fr) auto 38px;
  align-items: center;
  gap: 8px;
  font-size: 12.5px;
}
.gl-type-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
}
.gl-type-label {
  color: var(--ink);
  font-weight: 560;
}
.gl-type-pct {
  text-align: right;
  color: var(--dim);
  font-size: 11.5px;
}
.gl-chart-empty {
  margin: 28px 0;
  text-align: center;
  font-size: 13px;
  color: var(--dim);
}
</style>
