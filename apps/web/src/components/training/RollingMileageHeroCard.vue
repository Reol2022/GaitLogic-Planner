<template>
  <section class="gl-mileage-hero" :class="{ 'is-refreshing': loading && series.length > 0 }" aria-label="滚动跑量">
    <div class="gl-mh-top">
      <div class="gl-mh-title-wrap">
        <AppIcon name="chart" :size="17" color="var(--mileage-hero-bar-active)" />
        <h2>滚动 {{ days }} 天跑量</h2>
      </div>
      <div class="gl-mh-controls">
        <div
          v-if="allowChartTypeToggle"
          class="gl-mh-seg gl-mh-seg--mode"
          role="tablist"
          aria-label="图表类型"
          :style="{ '--seg-i': chartType === 'line' ? '1' : '0' }"
        >
          <span class="gl-mh-seg__thumb gl-mh-seg__thumb--subtle" aria-hidden="true" />
          <button
            type="button"
            role="tab"
            :aria-selected="chartType === 'bar'"
            :class="{ 'is-active': chartType === 'bar' }"
            @click="chartType = 'bar'"
          >柱状</button>
          <button
            type="button"
            role="tab"
            :aria-selected="chartType === 'line'"
            :class="{ 'is-active': chartType === 'line' }"
            @click="chartType = 'line'"
          >折线</button>
        </div>

        <div class="gl-mh-seg" role="tablist" aria-label="统计周期" :style="{ '--seg-i': days === 28 ? '1' : '0' }">
          <span class="gl-mh-seg__thumb" aria-hidden="true" />
          <button
            type="button"
            role="tab"
            :aria-selected="days === 7"
            :class="{ 'is-active': days === 7 }"
            @click="$emit('changeDays', 7)"
          >7天</button>
          <button
            type="button"
            role="tab"
            :aria-selected="days === 28"
            :class="{ 'is-active': days === 28 }"
            @click="$emit('changeDays', 28)"
          >28天</button>
        </div>
      </div>
    </div>

    <div class="gl-mh-meta">
      <div>
        <span class="gl-mh-range">{{ rangeStart || `近${days}天` }}{{ rangeEnd ? ` — ${rangeEnd}` : '' }}</span>
        <div class="gl-mh-num-row">
          <MetricDisplay
            class="gl-mh-big"
            :value="totalDistanceKm"
            :decimals="1"
            size="xl"
            italic
            placeholder="—"
          />
          <span class="gl-mh-unit">km</span>
        </div>
      </div>
      <span class="gl-mh-badge">{{ chartType === 'line' ? '缺失日断线' : `${days} 天累计` }}</span>
    </div>

    <div class="gl-mh-chart-wrap">
      <RefreshingBar :active="loading && series.length > 0" label="正在更新跑量图" />
      <div v-if="loading && !series.length" class="gl-skeleton" style="height: 184px; border-radius: 12px" />
      <p v-else-if="error && !series.length" class="gl-mh-empty">{{ error }}</p>
      <p v-else-if="!series.length" class="gl-mh-empty">暂无每日跑量数据</p>
      <div v-if="series.length" ref="chartEl" class="gl-mh-chart" :class="{ 'is-updating': loading }" />
    </div>
  </section>
</template>

<script setup lang="ts">
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";
import * as echarts from "echarts";
import { AppIcon, MetricDisplay, RefreshingBar, activeSeedHex, isDarkTheme, useTheme } from "@/design-system";
import type { MobileSeriesDay } from "@/api/mobileTraining";

const props = defineProps<{
  days: number;
  totalDistanceKm: number | null;
  rangeStart: string | null;
  rangeEnd: string | null;
  series: MobileSeriesDay[];
  loading: boolean;
  error: string;
  allowChartTypeToggle?: boolean;
}>();

defineEmits<{
  changeDays: [days: number];
}>();

const { preference } = useTheme();
const chartType = ref<"bar" | "line">("bar");
const chartEl = ref<HTMLElement | null>(null);
let chart: echarts.ECharts | null = null;
let resizeObserver: ResizeObserver | null = null;
let lastWidthBucket = -1;

function widthBucket(w: number): number {
  if (w < 300) return 0;
  if (w < 420) return 1;
  if (w < 640) return 2;
  return 3;
}

function xLabelInterval(count: number, width: number): number {
  if (count <= 1) return 0;
  const labelW = width < 340 ? 44 : 46;
  const maxLabels = Math.max(2, Math.floor((width - 44) / labelW));
  if (count <= maxLabels) return 0;
  return Math.ceil(count / maxLabels) - 1;
}

function cssVar(name: string, fallback: string): string {
  if (typeof window === "undefined") return fallback;
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim() || fallback;
}

function renderChart() {
  if (!chartEl.value || !props.series.length) return;
  if (!chart || chart.getDom() !== chartEl.value) {
    if (chart) chart.dispose();
    chart = echarts.init(chartEl.value);
  }

  const barColor = cssVar("--mileage-hero-bar", "#6ec5b8");
  const activeColor = cssVar("--mileage-hero-bar-active", "#ee6a24");
  const axisColor = cssVar("--mileage-hero-muted", "#635b55");
  const gridColor = cssVar("--mileage-hero-grid", "rgba(31, 36, 44, 0.10)");
  const inkColor = cssVar("--mileage-hero-ink", "#1f242c");

  const values = props.series.map((d) =>
    d.status === "RECORDED_TRAINING" && typeof d.distance_km === "number" ? d.distance_km : null,
  );
  const peak = Math.max(0, ...values.filter((v): v is number => v !== null));
  const step = peak > 20 ? 10 : peak > 10 ? 5 : peak > 4 ? 5 : 2;
  const yMax = Math.max(step * 2, Math.ceil(peak / step) * step);
  const width = chartEl.value.clientWidth || 320;
  lastWidthBucket = widthBucket(width);
  const labelInterval = xLabelInterval(props.series.length, width);
  const labelFontSize = width < 340 ? 10 : 11;
  const allowAnim = !preference.value.reducedMotion;

  const isLine = chartType.value === "line";

  chart.setOption(
    {
      animation: allowAnim,
      animationDuration: allowAnim ? 340 : 0,
      animationDurationUpdate: allowAnim ? 260 : 0,
      animationEasing: "cubicOut",
      animationEasingUpdate: "cubicOut",
      grid: { left: 32, right: 12, top: 18, bottom: 26 },
      tooltip: {
        trigger: "axis",
        transitionDuration: allowAnim ? 0.18 : 0,
        axisPointer: isLine
          ? { type: "line", lineStyle: { color: activeColor, width: 1, type: "dashed" } }
          : { type: "shadow", shadowStyle: { color: "rgba(238, 106, 36, 0.08)" } },
        backgroundColor: cssVar("--paper", "#ffffff"),
        borderColor: cssVar("--mileage-hero-border", "rgba(238, 106, 36, 0.2)"),
        textStyle: { color: inkColor, fontSize: 12 },
        formatter: (params: unknown) => {
          const list = Array.isArray(params) ? params : [params];
          const idx = (list[0] as { dataIndex?: number } | undefined)?.dataIndex ?? 0;
          const day = props.series[idx];
          if (!day) return "";
          if (day.status === "NO_RECORDED_TRAINING") {
            return `<div><strong>${day.date}</strong><br/>无已归档训练（非自动判定休息）</div>`;
          }
          if (day.distance_km == null || day.missing_distance_count > 0) {
            return `<div><strong>${day.date}</strong><br/>已记录 ${day.session_count} 次 · 距离缺失</div>`;
          }
          return `<div><strong>${day.date}</strong><br/>跑量：<b>${day.distance_km.toFixed(2)} km</b>（${day.session_count} 次）</div>`;
        },
      },
      xAxis: {
        type: "category",
        data: props.series.map((d) => d.date.slice(5).replace("-", "/")),
        axisLine: { lineStyle: { color: gridColor } },
        axisTick: { show: false },
        axisLabel: {
          color: axisColor,
          fontSize: labelFontSize,
          interval: labelInterval,
          hideOverlap: true,
          showMaxLabel: true,
        },
      },
      yAxis: {
        type: "value",
        min: 0,
        max: yMax,
        interval: yMax / 2,
        axisLabel: { color: axisColor, fontSize: 11 },
        splitLine: { lineStyle: { color: gridColor, type: "dashed" } },
      },
      series: isLine
        ? [
            {
              name: "每日跑量",
              type: "line",
              connectNulls: false,
              smooth: false,
              symbol: "circle",
              symbolSize: props.days === 7 ? 7 : 5,
              lineStyle: { color: activeColor, width: 2.3 },
              itemStyle: { color: activeColor, borderColor: cssVar("--paper", "#ffffff"), borderWidth: 1.5 },
              data: values,
            },
          ]
        : [
            {
              name: "每日跑量",
              type: "bar",
              barMaxWidth: props.days === 7 ? 32 : 14,
              data: props.series.map((d, i) => ({
                value: values[i],
                itemStyle: {
                  color: i === props.series.length - 1 ? activeColor : barColor,
                  borderRadius: [5, 5, 2, 2],
                },
              })),
              emphasis: {
                itemStyle: { color: activeColor },
              },
            },
          ],
    },
    true,
  );
}

watch(
  () => [props.series, props.days, props.loading, chartType.value],
  async () => {
    if (props.series.length) {
      await nextTick();
      if (!chartEl.value) return;
      renderChart();
      chart?.resize();
      if (resizeObserver) {
        resizeObserver.disconnect();
        resizeObserver.observe(chartEl.value);
      }
    } else if (!props.loading && chart) {
      chart.dispose();
      chart = null;
    }
  },
  { deep: true },
);

watch([isDarkTheme, activeSeedHex, () => preference.value.reducedMotion], () => {
  if (props.series.length && chart) renderChart();
});

onMounted(() => {
  if (props.series.length) {
    renderChart();
    if (typeof window !== "undefined") {
      window.requestAnimationFrame(() => {
        if (chartEl.value) renderChart();
        chart?.resize();
      });
    }
  }
  if (typeof ResizeObserver !== "undefined") {
    resizeObserver = new ResizeObserver(() => {
      if (!chart || !chartEl.value) return;
      chart.resize();
      const nextBucket = widthBucket(chartEl.value.clientWidth || 320);
      if (nextBucket !== lastWidthBucket && props.series.length) {
        renderChart();
      }
    });
    if (chartEl.value) resizeObserver.observe(chartEl.value);
  }
});

onBeforeUnmount(() => {
  resizeObserver?.disconnect();
  chart?.dispose();
  chart = null;
});
</script>

<style scoped>
.gl-mileage-hero {
  width: 100%;
  min-width: 0;
  background-color: var(--mileage-hero-bg-start);
  background-image: linear-gradient(148deg, var(--mileage-hero-bg-start) 0%, var(--mileage-hero-bg-end) 100%);
  border: 1px solid var(--mileage-hero-border);
  border-radius: var(--radius-lg);
  padding: 20px;
  color: var(--mileage-hero-ink);
  box-shadow: var(--sh);
  transition: background-color var(--dur-theme) var(--curve), border-color var(--dur-theme) var(--curve), color var(--dur-theme) var(--curve);
}

.gl-mh-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 8px 10px;
}

.gl-mh-controls {
  display: inline-flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
}

.gl-mh-title-wrap {
  display: flex;
  align-items: center;
  gap: 8px;
}

.gl-mh-title-wrap h2 {
  margin: 0;
  font-size: 15.5px;
  font-weight: 720;
  color: var(--mileage-hero-ink);
}

.gl-mh-seg {
  position: relative;
  display: inline-grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  padding: 3px;
  border-radius: 10px;
  background: var(--mileage-hero-seg-bg);
  border: 1px solid var(--mileage-hero-grid);
  --seg-i: 0;
}

.gl-mh-seg__thumb {
  position: absolute;
  top: 3px;
  bottom: 3px;
  left: 3px;
  width: calc((100% - 6px) / 2);
  border-radius: 7px;
  background: var(--mileage-hero-bar-active);
  transform: translateX(calc(var(--seg-i, 0) * 100%));
  transition: transform var(--dur-base) var(--curve), background-color var(--dur-theme) var(--curve);
  pointer-events: none;
  z-index: 0;
}

.gl-mh-seg button {
  position: relative;
  z-index: 1;
  padding: 0 12px;
  height: 26px;
  border: 0;
  border-radius: 7px;
  background: transparent;
  font-size: 12px;
  font-weight: 600;
  color: var(--mileage-hero-muted);
  cursor: pointer;
  transition: color var(--dur-fast) ease, transform var(--dur-micro) var(--curve);
}

.gl-mh-seg button:active {
  opacity: 0.86;
}

.gl-mh-seg button.is-active {
  color: var(--on);
}

.gl-mh-seg__thumb.gl-mh-seg__thumb--subtle {
  background: var(--paper);
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.12);
}

.gl-mh-seg--mode button.is-active {
  color: var(--ink);
}

.gl-mh-meta {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  margin: 14px 0 10px;
}

.gl-mh-range {
  display: block;
  font-size: 12px;
  color: var(--mileage-hero-muted);
}

.gl-mh-num-row {
  display: flex;
  align-items: baseline;
  gap: 6px;
  margin-top: 2px;
}

.gl-mh-big {
  font-size: clamp(40px, 5vw, 52px);
  line-height: 1.02;
  color: var(--mileage-hero-ink);
}

.gl-mh-unit {
  font-size: 14px;
  font-weight: 600;
  color: var(--mileage-hero-muted);
}

.gl-mh-badge {
  padding: 4px 10px;
  border-radius: 999px;
  background: var(--mileage-hero-badge-bg);
  color: var(--a);
  font-size: 11.5px;
  font-weight: 680;
}

.gl-mh-chart-wrap {
  padding-top: 10px;
  border-top: 1px solid var(--mileage-hero-grid);
}

.gl-mh-chart {
  width: 100%;
  height: 184px;
  transition: opacity var(--dur-fast) ease;
}

.gl-mh-chart.is-updating {
  opacity: 0.72;
}

.gl-mh-empty {
  margin: 24px 0;
  text-align: center;
  font-size: 13px;
  color: var(--mileage-hero-muted);
}
</style>
