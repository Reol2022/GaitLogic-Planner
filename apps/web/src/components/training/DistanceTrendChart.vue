<template>
  <section class="gl-chart-card">
    <div class="gl-chart-head">
      <h3>跑量趋势</h3>
      <span class="gl-chart-sub">缺失或无记录日期自动断线</span>
    </div>
    <RefreshingBar :active="Boolean(loading && hasPoints)" label="正在更新跑量趋势" />
    <div v-if="loading && !hasPoints" class="gl-skeleton" style="height: 186px; border-radius: 12px" />
    <p v-else-if="!hasPoints" class="gl-chart-empty">暂无可绘制的跑量走势。</p>
    <div v-else ref="chartEl" class="gl-chart-canvas" :class="{ 'is-updating': loading }" />
  </section>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";
import * as echarts from "echarts";
import { RefreshingBar, activeSeedHex, isDarkTheme, useTheme } from "@/design-system";
import type { MobileSeriesDay } from "@/api/mobileTraining";

const props = defineProps<{
  series: MobileSeriesDay[];
  loading?: boolean;
}>();

const { preference } = useTheme();
const chartEl = ref<HTMLElement | null>(null);
let chart: echarts.ECharts | null = null;
let ro: ResizeObserver | null = null;

const hasPoints = computed(() =>
  props.series.some((d) => d.status === "RECORDED_TRAINING" && typeof d.distance_km === "number"),
);

function cssVar(name: string, fallback: string): string {
  if (typeof window === "undefined") return fallback;
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim() || fallback;
}

function render() {
  if (!chartEl.value || !hasPoints.value) return;
  if (!chart) chart = echarts.init(chartEl.value);
  const lineColor = cssVar("--info", "#2563eb");
  const axisColor = cssVar("--dim", "#737a84");
  const gridColor = cssVar("--rule", "rgba(20,25,33,0.09)");
  const inkColor = cssVar("--ink", "#141921");
  const allowAnim = !preference.value.reducedMotion;

  chart.setOption(
    {
      animation: allowAnim,
      animationDuration: allowAnim ? 320 : 0,
      animationDurationUpdate: allowAnim ? 260 : 0,
      animationEasing: "cubicOut",
      grid: { left: 36, right: 14, top: 18, bottom: 26 },
      tooltip: {
        trigger: "axis",
        transitionDuration: allowAnim ? 0.18 : 0,
        backgroundColor: cssVar("--paper", "#ffffff"),
        borderColor: cssVar("--edge", "rgba(20,30,45,0.08)"),
        textStyle: { color: inkColor, fontSize: 12 },
        formatter: (params: unknown) => {
          const list = Array.isArray(params) ? params : [params];
          const idx = (list[0] as { dataIndex?: number } | undefined)?.dataIndex ?? 0;
          const day = props.series[idx];
          if (!day) return "";
          if (day.status === "NO_RECORDED_TRAINING") return `<strong>${day.date}</strong><br/>无已归档训练`;
          if (day.distance_km == null) return `<strong>${day.date}</strong><br/>距离缺失`;
          return `<strong>${day.date}</strong><br/>跑量：<b>${day.distance_km.toFixed(2)} km</b>`;
        },
      },
      xAxis: {
        type: "category",
        data: props.series.map((d) => d.date.slice(5).replace("-", "/")),
        axisLine: { lineStyle: { color: gridColor } },
        axisTick: { show: false },
        axisLabel: { color: axisColor, fontSize: 11, interval: props.series.length > 14 ? 3 : 0 },
      },
      yAxis: {
        type: "value",
        min: 0,
        splitNumber: 3,
        axisLabel: { color: axisColor, fontSize: 11 },
        splitLine: { lineStyle: { color: gridColor, type: "dashed" } },
      },
      series: [
        {
          type: "line",
          connectNulls: false,
          smooth: false,
          symbol: "circle",
          symbolSize: 6,
          lineStyle: { color: lineColor, width: 2.2 },
          itemStyle: { color: lineColor },
          data: props.series.map((d) =>
            d.status === "RECORDED_TRAINING" && typeof d.distance_km === "number" ? d.distance_km : null,
          ),
        },
      ],
    },
    { notMerge: false },
  );
}

watch(
  () => [props.series],
  async () => {
    if (hasPoints.value) {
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
  if (hasPoints.value && chart) render();
});

onMounted(() => {
  if (hasPoints.value) render();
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
.gl-chart-canvas {
  width: 100%;
  height: 186px;
  transition: opacity var(--dur-fast) ease;
}
.gl-chart-canvas.is-updating {
  opacity: 0.72;
}
.gl-chart-empty {
  margin: 28px 0;
  text-align: center;
  font-size: 13px;
  color: var(--dim);
}
</style>
