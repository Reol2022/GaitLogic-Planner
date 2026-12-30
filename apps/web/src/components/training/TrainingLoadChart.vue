<template>
  <section class="gl-chart-card">
    <div class="gl-chart-head">
      <h3>训练负荷</h3>
      <div class="gl-load-seg" role="tablist" aria-label="负荷来源" :style="{ '--seg-i': mode === 'garmin' ? '1' : '0' }">
        <span class="gl-load-seg__thumb" aria-hidden="true" />
        <button
          type="button"
          role="tab"
          :aria-selected="mode === 'srpe'"
          :class="{ 'is-active': mode === 'srpe' }"
          @click="mode = 'srpe'"
        >sRPE</button>
        <button
          type="button"
          role="tab"
          :aria-selected="mode === 'garmin'"
          :class="{ 'is-active': mode === 'garmin' }"
          @click="mode = 'garmin'"
        >Garmin</button>
      </div>
    </div>

    <p class="gl-load-note">
      {{ mode === 'srpe' ? '训练分钟 × 主观用力评分（AU）；未评分的训练不会补为 0。' : '设备原生负荷与推荐区间，仅在已同步数据时展示。' }}
    </p>

    <RefreshingBar :active="Boolean(loading && hasData)" label="正在更新训练负荷" />
    <div v-if="loading && !hasData" class="gl-skeleton" style="height: 186px; border-radius: 12px" />
    <p v-else-if="!hasData" class="gl-chart-empty">
      {{ mode === 'srpe' ? '所选周期暂无 sRPE 负荷记录。' : '暂无设备原生负荷数据。' }}
    </p>
    <div v-else ref="chartEl" class="gl-chart-canvas" :class="{ 'is-updating': loading }" />
  </section>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";
import * as echarts from "echarts";
import { RefreshingBar, activeSeedHex, isDarkTheme, useTheme } from "@/design-system";
import type { DailyLoadPoint, NativeLoadPoint } from "@/api/mobileTraining";

const props = defineProps<{
  srpeItems: DailyLoadPoint[];
  nativeItems: NativeLoadPoint[];
  loading?: boolean;
}>();

const { preference } = useTheme();
const mode = ref<"srpe" | "garmin">("srpe");
const chartEl = ref<HTMLElement | null>(null);
let chart: echarts.ECharts | null = null;
let ro: ResizeObserver | null = null;
let lastWidthBucket = -1;

function widthBucket(w: number): number {
  if (w < 300) return 0;
  if (w < 420) return 1;
  if (w < 640) return 2;
  return 3;
}

function xLabelInterval(count: number, width: number): number {
  if (count <= 1) return 0;
  const maxLabels = Math.max(2, Math.floor((width - 48) / 46));
  if (count <= maxLabels) return 0;
  return Math.ceil(count / maxLabels) - 1;
}

const hasData = computed(() =>
  mode.value === "srpe"
    ? props.srpeItems.some((d) => typeof d.srpe_load_au === "number")
    : props.nativeItems.some((d) => typeof d.device_load === "number"),
);

function cssVar(name: string, fallback: string): string {
  if (typeof window === "undefined") return fallback;
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim() || fallback;
}

function render() {
  if (!chartEl.value || !hasData.value) return;
  if (!chart) chart = echarts.init(chartEl.value);

  const axisColor = cssVar("--dim", "#737a84");
  const gridColor = cssVar("--rule", "rgba(20,25,33,0.09)");
  const inkColor = cssVar("--ink", "#141921");
  const accentColor = cssVar("--vivid", "#ee6a24");
  const infoColor = cssVar("--info", "#2563eb");
  const width = chartEl.value.clientWidth || 320;
  lastWidthBucket = widthBucket(width);
  const labelFontSize = width < 340 ? 10 : 11;
  const allowAnim = !preference.value.reducedMotion;

  if (mode.value === "srpe") {
    chart.setOption(
      {
        animation: allowAnim,
        animationDuration: allowAnim ? 300 : 0,
        animationDurationUpdate: allowAnim ? 240 : 0,
        animationEasing: "cubicOut",
        grid: { left: 38, right: 12, top: 18, bottom: 26 },
        tooltip: {
          trigger: "axis",
          transitionDuration: allowAnim ? 0.18 : 0,
          backgroundColor: cssVar("--paper", "#ffffff"),
          borderColor: cssVar("--edge", "rgba(20,30,45,0.08)"),
          textStyle: { color: inkColor, fontSize: 12 },
          valueFormatter: (v: unknown) => (v == null ? "暂无" : `${Number(v).toFixed(0)} AU`),
        },
        xAxis: {
          type: "category",
          data: props.srpeItems.map((d) => d.load_date.slice(5).replace("-", "/")),
          axisLine: { lineStyle: { color: gridColor } },
          axisTick: { show: false },
          axisLabel: {
            color: axisColor,
            fontSize: labelFontSize,
            interval: xLabelInterval(props.srpeItems.length, width),
            hideOverlap: true,
            showMaxLabel: true,
          },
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
            name: "sRPE 负荷",
            type: "line",
            connectNulls: false,
            symbol: "circle",
            symbolSize: 6,
            lineStyle: { color: accentColor, width: 2.2 },
            itemStyle: { color: accentColor },
            data: props.srpeItems.map((d) => d.srpe_load_au),
          },
        ],
      },
      true,
    );
  } else {
    chart.setOption(
      {
        animation: allowAnim,
        animationDuration: allowAnim ? 300 : 0,
        animationDurationUpdate: allowAnim ? 240 : 0,
        animationEasing: "cubicOut",
        grid: { left: 42, right: 14, top: 18, bottom: 26 },
        tooltip: {
          trigger: "axis",
          transitionDuration: allowAnim ? 0.18 : 0,
          backgroundColor: cssVar("--paper", "#ffffff"),
          borderColor: cssVar("--edge", "rgba(20,30,45,0.08)"),
          textStyle: { color: inkColor, fontSize: 12 },
        },
        xAxis: {
          type: "category",
          data: props.nativeItems.map((d) => d.date.slice(5).replace("-", "/")),
          axisLine: { lineStyle: { color: gridColor } },
          axisTick: { show: false },
          axisLabel: {
            color: axisColor,
            fontSize: labelFontSize,
            interval: xLabelInterval(props.nativeItems.length, width),
            hideOverlap: true,
            showMaxLabel: true,
          },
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
            name: "Garmin 负荷",
            type: "line",
            connectNulls: false,
            symbol: "circle",
            symbolSize: 6,
            lineStyle: { color: infoColor, width: 2.2 },
            itemStyle: { color: infoColor },
            data: props.nativeItems.map((d) => d.device_load),
          },
        ],
      },
      true,
    );
  }
}

watch(
  () => [mode.value, props.srpeItems, props.nativeItems],
  async () => {
    if (hasData.value) {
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
  if (hasData.value && chart) render();
});

onMounted(() => {
  if (hasData.value) render();
  if (typeof ResizeObserver !== "undefined") {
    ro = new ResizeObserver(() => {
      if (!chart || !chartEl.value) return;
      chart.resize();
      const nextBucket = widthBucket(chartEl.value.clientWidth || 320);
      if (nextBucket !== lastWidthBucket && hasData.value) render();
    });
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
  width: 100%;
  min-width: 0;
  background: var(--paper);
  border: 1px solid var(--edge);
  border-radius: var(--radius-lg);
  padding: 18px 20px;
  box-shadow: var(--sh);
}
.gl-chart-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.gl-chart-head h3 {
  margin: 0;
  font-size: 15px;
  font-weight: 720;
  color: var(--ink);
}
.gl-load-seg {
  position: relative;
  display: inline-grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  padding: 3px;
  border-radius: 10px;
  background: var(--wash);
  border: 1px solid var(--rule);
  --seg-i: 0;
}
.gl-load-seg__thumb {
  position: absolute;
  top: 3px;
  bottom: 3px;
  left: 3px;
  width: calc((100% - 6px) / 2);
  border-radius: 7px;
  background: var(--paper);
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.08);
  transform: translateX(calc(var(--seg-i, 0) * 100%));
  transition: transform var(--dur-base) var(--spring-snappy);
  pointer-events: none;
  z-index: 0;
}
.gl-load-seg button {
  position: relative;
  z-index: 1;
  padding: 0 11px;
  height: 26px;
  border: 0;
  border-radius: 7px;
  background: transparent;
  font-size: 12px;
  font-weight: 600;
  color: var(--mut);
  cursor: pointer;
  transition: color var(--dur-fast) ease;
}
.gl-load-seg button.is-active {
  color: var(--ink);
}
.gl-load-note {
  margin: 6px 0 10px;
  font-size: 12px;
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
