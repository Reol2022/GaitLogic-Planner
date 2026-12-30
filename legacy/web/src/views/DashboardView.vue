<template>
  <div class="page-stack dashboard-page">
    <PageHeader title="记录与趋势" :subtitle="`${currentCycleName} · 统计范围以所选周期为准；设备活动与计划完成情况分开查看。`">
      <template #actions>
        <div class="hero-actions">
          <template v-if="!hasNoCycles && !hasNoActiveCycle">
            <el-select
              v-model="cycleId"
              filterable
              placeholder="当前训练周期"
              style="width: 260px"
              @change="loadDashboard"
            >
              <el-option
                v-for="cycle in cycles"
                :key="cycle.id"
                :label="cycle.name"
                :value="cycle.id"
              />
            </el-select>
            <el-button :icon="Refresh" type="primary" @click="reloadAll">刷新</el-button>
            <el-button @click="router.push('/weekly-review')">周复盘</el-button>
          </template>
          <el-button @click="router.push('/runner-state')">训练状态</el-button>
        </div>
      </template>
    </PageHeader>
    <nav class="experience-links" aria-label="训练记录入口">
      <router-link to="/data-sync">查看实际设备活动</router-link><router-link to="/workout-import">导入训练记录</router-link><router-link to="/training-calendar">计划与完成日历</router-link><router-link to="/training-readiness">负荷与恢复</router-link><router-link to="/weekly-review">本周复盘</router-link><router-link :to="{ path: '/coach', query: { topic: 'recent' } }">分析最近训练</router-link>
    </nav>

    <RecentActivities />
    <section v-if="hasNoCycles" class="onboarding-card">
      <div class="onboarding-copy">
        <div class="onboarding-kicker">首次使用</div>
        <h3>欢迎使用 GaitLogic Planner</h3>
        <p>先选择一种方式建立你的第一份训练计划。导入现有课表更快，AI 教练适合从目标赛事开始生成草稿。</p>
      </div>
      <div class="onboarding-actions">
        <button class="start-option excel-option" type="button" @click="router.push('/plan-imports')">
          <span class="start-option-icon">IMP</span>
          <strong>导入课表</strong>
          <em>支持 Excel、CSV、TXT、Markdown 和 JSON，先生成草稿再确认应用。</em>
        </button>
        <button class="start-option ai-option" type="button" @click="router.push('/ai-plan')">
          <span class="start-option-icon">AI</span>
          <strong>用 AI 教练生成</strong>
          <em>输入当前能力、目标赛事和训练偏好，先生成可编辑草稿。</em>
        </button>
      </div>
    </section>

    <section v-else-if="hasCompletedCycle" class="empty-data-card">
      <h3>上一训练周期已完成</h3>
      <p>
        {{ lifecycle?.latest_completed_cycle?.name || "最近训练周期" }} 已结束。
        {{ lifecycle?.transition === "awaiting_next_cycle" ? "请创建或启用下一训练周期。" : "你可以查看下一训练周期安排。" }}
      </p>
      <div>
        <el-button type="primary" @click="router.push('/cycles')">管理训练周期</el-button>
      </div>
    </section>

    <section v-else-if="hasNoActiveCycle" class="empty-data-card">
      <h3>当前没有正在进行的训练周期</h3>
        <p>周期统计需要选择当前计划。实际设备活动仍可从上方“查看实际设备活动”进入，不代表没有训练。</p>
      <div>
        <el-button type="primary" @click="router.push('/cycles')">去启用周期</el-button>
      </div>
    </section>

    <section v-else-if="hasNoWorkoutData" class="empty-data-card">
      <h3>当前范围还没有训练计划</h3>
      <p>可以先导入外部课表，或到训练计划页面手动创建训练内容。</p>
      <div>
        <el-button type="primary" @click="router.push('/plan-imports')">去课表导入</el-button>
        <el-button @click="router.push('/workouts')">查看训练计划</el-button>
      </div>
    </section>

    <template v-else>
      <section class="metric-strip">
        <div class="metric-tile">
          <span>计划跑量</span>
          <strong class="gl-num">{{ fmt(summary?.planned_distance_km) }}<small>km</small></strong>
          <em>所选周期计划合计</em>
        </div>
        <div class="metric-tile is-actual">
          <span>实际跑量</span>
          <strong class="gl-num">{{ fmt(summary?.actual_distance_km) }}<small>km</small></strong>
          <em>已记录实际距离</em>
        </div>
        <div class="metric-tile highlight">
          <span>计划完成率</span>
          <strong class="gl-num">{{ fmt(summary?.completion_rate) }}<small>%</small></strong>
          <em>已完成 {{ summary?.completed_count ?? 0 }} / {{ summary?.workout_count ?? 0 }} 课</em>
        </div>
        <div class="metric-tile">
          <span>训练课次</span>
          <strong class="gl-num">{{ summary?.workout_count ?? 0 }}<small>次</small></strong>
          <em>缺课 {{ summary?.missed_count ?? 0 }} 次</em>
        </div>
        <div class="metric-tile">
          <span>平均 RPE</span>
          <strong class="gl-num">{{ fmt(summary?.avg_rpe) }}<small>/10</small></strong>
          <em>主观疲劳均分</em>
        </div>
        <div class="metric-tile pain">
          <span>最高疼痛等级</span>
          <strong class="gl-num">{{ summary?.max_pain_level ?? "—" }}<small v-if="summary?.max_pain_level != null">/10</small></strong>
          <em>周期内记录峰值</em>
        </div>
      </section>

 <section class="summary-table-card">
        <div class="chart-card-head">
          <div>
            <h3>执行摘要</h3>
          </div>
        </div>
        <table class="summary-table">
          <thead>
            <tr>
              <th>范围</th>
              <th>计划km</th>
              <th>实际km</th>
              <th>完成率</th>
              <th>训练次数</th>
              <th>完成</th>
              <th>缺课</th>
              <th>平均RPE</th>
              <th>最高疼痛</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>{{ currentCycleName }}</td>
              <td>{{ fmt(summary?.planned_distance_km) }}</td>
              <td>{{ fmt(summary?.actual_distance_km) }}</td>
              <td>{{ fmt(summary?.completion_rate) }}%</td>
              <td>{{ summary?.workout_count ?? 0 }}</td>
              <td>{{ summary?.completed_count ?? 0 }}</td>
              <td>{{ summary?.missed_count ?? 0 }}</td>
              <td>{{ fmt(summary?.avg_rpe) }}</td>
              <td>{{ summary?.max_pain_level ?? "" }}</td>
            </tr>
          </tbody>
        </table>
      </section>


      <section class="chart-grid">
        <article class="chart-card wide">
          <div class="chart-card-head"><div><h3>计划 vs 实际公里</h3><p>{{distanceModeHint}}</p></div><el-radio-group v-model="distanceMode" size="small" @change="renderDistanceChart"><el-radio-button label="cycle">当前周期</el-radio-button><el-radio-button label="month">月跑量</el-radio-button><el-radio-button label="week">周跑量</el-radio-button></el-radio-group></div>
          <div ref="distanceChartRef" class="chart"></div>
        </article>
        <article class="chart-card wide">
          <div class="chart-card-head">
            <div>
              <h3>训练类型分布</h3>
              <p>{{ typeModeHint }}</p>
            </div>
            <el-radio-group v-model="typeMode" size="small" @change="renderTypeChart">
              <el-radio-button label="cycle">当前周期</el-radio-button>
              <el-radio-button label="month">月跑量</el-radio-button>
              <el-radio-button label="week">周跑量</el-radio-button>
            </el-radio-group>
          </div>
          <div ref="typeChartRef" class="chart"></div>
        </article>

        <article class="chart-card">
          <div class="chart-card-head">
            <div>
              <h3>完成状态</h3>
              <p>完成、缺课与待完成</p>
            </div>
          </div>
          <div ref="statusChartRef" class="chart"></div>
        </article>

        <article class="chart-card">
          <div class="chart-card-head">
            <div>
              <h3>训练反馈雷达</h3>
              <p>完成率、RPE、疼痛等级综合查看</p>
            </div>
            <span class="chart-badge">反馈</span>
          </div>
          <div ref="healthChartRef" class="chart"></div>
        </article>
      </section>
    </template>
  </div>
</template>

<script setup lang="ts">
import RecentActivities from '@/components/common/RecentActivities.vue';
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from "vue";
import { useRouter } from "vue-router";
import { Refresh } from "@element-plus/icons-vue";
import * as echarts from "echarts";

import { getDashboard } from "@/api/dashboard";
import { listPlannedWorkouts } from "@/api/plannedWorkouts";
import { listTrainingBlocks } from "@/api/trainingBlocks";
import { getActiveTrainingCycle, getTrainingCycleLifecycle, listTrainingCycles } from "@/api/trainingCycles";
import type { DashboardSummary, PlannedWorkout, TrainingBlock, TrainingCycle, TrainingCycleLifecycle } from "@/types/models";
import { labelFor, mainTypeOptions } from "@/types/options";
import {
  baseCategoryAxis,
  baseLegend,
  baseTooltip,
  baseValueAxis,
  CHART_COLORS,
  CHART_FONT_FAMILY,
  CHART_PALETTE,
} from "@/utils/chartTheme";
import { getTrainingTypeMeta, TRAINING_TYPE_HEX } from "@/utils/trainingTypeStyle";

type ChartMode = "cycle" | "month" | "week";

interface DistanceBucket {
  name: string;
  order: string | number;
  planned: number;
  actual: number;
}

interface TypeBucket {
  name: string;
  order: string | number;
  values: Map<string, number>;
}

const router = useRouter();
const cycleId = ref<number | null>(null);
const activeCycle = ref<TrainingCycle | null>(null);
const lifecycle = ref<TrainingCycleLifecycle | null>(null);
const cycles = ref<TrainingCycle[]>([]);
const blocks = ref<TrainingBlock[]>([]);
const workouts = ref<PlannedWorkout[]>([]);
const summary = ref<DashboardSummary | null>(null);
const distanceMode = ref<ChartMode>("cycle");
const typeMode = ref<ChartMode>("cycle");

const distanceChartRef = ref<HTMLDivElement | null>(null);
const typeChartRef = ref<HTMLDivElement | null>(null);
const statusChartRef = ref<HTMLDivElement | null>(null);
const healthChartRef = ref<HTMLDivElement | null>(null);

let distanceChart: echarts.ECharts | null = null;
let typeChart: echarts.ECharts | null = null;
let statusChart: echarts.ECharts | null = null;
let healthChart: echarts.ECharts | null = null;

const palette = CHART_PALETTE;

const hasNoCycles = computed(() => cycles.value.length === 0);
const hasCompletedCycle = computed(() => !hasNoCycles.value && lifecycle.value?.state === "completed" && !activeCycle.value);
const hasNoActiveCycle = computed(() => !hasNoCycles.value && !activeCycle.value && !hasCompletedCycle.value);
const hasNoWorkoutData = computed(() => !hasNoCycles.value && !hasNoActiveCycle.value && !!summary.value && summary.value.workout_count === 0);

const currentCycleName = computed(() => {
  if (activeCycle.value && cycleId.value === activeCycle.value.id) return activeCycle.value.name;
  if (!cycleId.value) return "当前没有正在进行的训练周期";
  return cycles.value.find((cycle) => cycle.id === cycleId.value)?.name || "当前周期";
});

const distanceModeHint = computed(() => {
  if (distanceMode.value === "month") return "按月份统计计划公里和实际公里";
  if (distanceMode.value === "week") return "按训练块 / 周统计计划公里和实际公里";
  return "当前训练周期总量对比";
});

const typeModeHint = computed(() => {
  if (typeMode.value === "month") return "按月份查看各训练类型公里堆叠";
  if (typeMode.value === "week") return "按训练块 / 周查看各训练类型公里堆叠";
  return "悬停查看各训练类型公里数和次数";
});

const cycleNameMap = computed(() => new Map(cycles.value.map((cycle) => [cycle.id, cycle.name])));
const blockMap = computed(() => new Map(blocks.value.map((block) => [block.id, block])));

const statusRows = computed(() => {
  const total = summary.value?.workout_count ?? 0;
  const done = summary.value?.completed_count ?? 0;
  const missed = summary.value?.missed_count ?? 0;
  const pending = Math.max(total - done - missed, 0);
  return [
    { name: "已完成", value: done },
    { name: "缺课", value: missed },
    { name: "待完成", value: pending },
  ];
});

function numeric(value?: number | string | null) {
  const parsed = Number(value ?? 0);
  return Number.isFinite(parsed) ? parsed : 0;
}

function fmt(value?: number | string | null) {
  return numeric(value).toFixed(1);
}

function workoutKm(workout: PlannedWorkout) {
  const actual = numeric(workout.workout_log?.actual_distance_km);
  return actual > 0 ? actual : numeric(workout.planned_distance_km);
}

function monthKey(dateText?: string | null) {
  if (!dateText) return "未填日期";
  return dateText.slice(0, 7);
}

function blockLabel(workout: PlannedWorkout) {
  const block = blockMap.value.get(workout.block_id);
  return block?.block_name || workout.phase_name || `训练块 ${workout.block_id}`;
}

function blockOrder(workout: PlannedWorkout) {
  return blockMap.value.get(workout.block_id)?.sort_order ?? workout.block_id;
}

function addToBucket(map: Map<string, DistanceBucket>, key: string, name: string, order: string | number, workout: PlannedWorkout) {
  const bucket = map.get(key) || { name, order, planned: 0, actual: 0 };
  bucket.planned += numeric(workout.planned_distance_km);
  bucket.actual += numeric(workout.workout_log?.actual_distance_km);
  map.set(key, bucket);
}

function buildDistanceBuckets() {
  const map = new Map<string, DistanceBucket>();
  for (const workout of workouts.value) {
    if (distanceMode.value === "month") {
      const key = monthKey(workout.workout_date);
      addToBucket(map, key, key, key, workout);
      continue;
    }
    if (distanceMode.value === "week") {
      const key = String(workout.block_id);
      addToBucket(map, key, blockLabel(workout), blockOrder(workout), workout);
      continue;
    }
    const key = String(workout.cycle_id);
    const name = cycleNameMap.value.get(workout.cycle_id) || currentCycleName.value;
    addToBucket(map, key, name, workout.cycle_id, workout);
  }

  return Array.from(map.values()).sort((a, b) =>
    String(a.order).localeCompare(String(b.order), "zh-Hans-CN", { numeric: true }),
  );
}

function resolveTypeLabel(raw?: string | null) {
  const fromOptions = labelFor(mainTypeOptions, raw as never);
  if (fromOptions && fromOptions !== raw) return fromOptions;
  return getTrainingTypeMeta(raw).label;
}

function buildTypeRows() {
  const map = new Map<string, { key: string; name: string; count: number; km: number }>();
  for (const workout of workouts.value) {
    const key = workout.main_type_normalized;
    const current = map.get(key) || {
      key,
      name: resolveTypeLabel(key),
      count: 0,
      km: 0,
    };
    current.count += 1;
    current.km += workoutKm(workout);
    map.set(key, current);
  }
  return Array.from(map.values()).sort((a, b) => b.km - a.km);
}

function addTypeBucket(map: Map<string, TypeBucket>, key: string, name: string, order: string | number, workout: PlannedWorkout) {
  const typeName = resolveTypeLabel(workout.main_type_normalized);
  const bucket = map.get(key) || { name, order, values: new Map<string, number>() };
  bucket.values.set(typeName, (bucket.values.get(typeName) || 0) + workoutKm(workout));
  map.set(key, bucket);
}

function buildTypeBuckets() {
  const map = new Map<string, TypeBucket>();
  for (const workout of workouts.value) {
    if (typeMode.value === "month") {
      const key = monthKey(workout.workout_date);
      addTypeBucket(map, key, key, key, workout);
      continue;
    }
    if (typeMode.value === "week") {
      const key = String(workout.block_id);
      addTypeBucket(map, key, blockLabel(workout), blockOrder(workout), workout);
      continue;
    }
    const key = String(workout.cycle_id);
    const name = cycleNameMap.value.get(workout.cycle_id) || currentCycleName.value;
    addTypeBucket(map, key, name, workout.cycle_id, workout);
  }
  return Array.from(map.values()).sort((a, b) =>
    String(a.order).localeCompare(String(b.order), "zh-Hans-CN", { numeric: true }),
  );
}

function renderDistanceChart() {
  if (!distanceChartRef.value || !summary.value || hasNoWorkoutData.value) return;
  distanceChart ||= echarts.init(distanceChartRef.value);
  const buckets = buildDistanceBuckets();
  distanceChart.setOption({
    color: [CHART_COLORS.brand, CHART_COLORS.actual],
    tooltip: baseTooltip({ valueFormatter: (value: number) => `${fmt(value)} km` }),
    legend: baseLegend({ data: ["计划公里", "实际公里"] }),
    grid: { left: 46, right: 20, top: 44, bottom: 38 },
    xAxis: baseCategoryAxis(
      buckets.map((item) => item.name),
      { axisLabel: { interval: 0, rotate: buckets.length > 6 ? 28 : 0, color: CHART_COLORS.textMuted, fontSize: 11 } },
    ),
    yAxis: baseValueAxis("km"),
    series: [
      {
        name: "计划公里",
        type: "bar",
        barMaxWidth: 32,
        barGap: "24%",
        data: buckets.map((item) => Number(item.planned.toFixed(1))),
        itemStyle: { borderRadius: [5, 5, 0, 0] },
      },
      {
        name: "实际公里",
        type: "bar",
        barMaxWidth: 32,
        data: buckets.map((item) => Number(item.actual.toFixed(1))),
        itemStyle: { borderRadius: [5, 5, 0, 0] },
      },
    ],
  });
}

function renderTypeChart() {
  if (!typeChartRef.value || !summary.value || hasNoWorkoutData.value) return;
  typeChart ||= echarts.init(typeChartRef.value);

  if (typeMode.value === "cycle") {
    const data = buildTypeRows().map((row, idx) => ({
      name: row.name,
      value: Number(row.km.toFixed(1)),
      count: row.count,
      itemStyle: { color: TRAINING_TYPE_HEX[row.key] || palette[idx % palette.length] },
    }));
    typeChart.setOption(
      {
        color: palette,
        tooltip: baseTooltip({
          trigger: "item",
          formatter: (params: any) =>
            `<strong>${params.name}</strong><br/>跑量：${fmt(params.value)} km（${params.percent}%）<br/>课次：${params.data.count} 次`,
        }),
        legend: baseLegend({ top: undefined, bottom: 0, right: undefined, type: "scroll" }),
        series: [
          {
            name: "训练类型",
            type: "pie",
            radius: ["52%", "74%"],
            center: ["50%", "44%"],
            itemStyle: { borderColor: "#ffffff", borderWidth: 2, borderRadius: 4 },
            data,
            label: { color: CHART_COLORS.textSecondary, fontSize: 12, fontFamily: CHART_FONT_FAMILY, formatter: "{b} {d}%" },
          },
        ],
      },
      true,
    );
    return;
  }

  const buckets = buildTypeBuckets();
  const typeNames = Array.from(new Set(buckets.flatMap((bucket) => Array.from(bucket.values.keys()))));
  typeChart.setOption(
    {
      color: palette,
      tooltip: baseTooltip({ axisPointer: { type: "shadow" }, valueFormatter: (value: number) => `${fmt(value)} km` }),
      legend: baseLegend({ type: "scroll", data: typeNames }),
      grid: { left: 46, right: 20, top: 48, bottom: 38 },
      xAxis: baseCategoryAxis(
        buckets.map((bucket) => bucket.name),
        { axisLabel: { interval: 0, rotate: buckets.length > 6 ? 28 : 0, color: CHART_COLORS.textMuted, fontSize: 11 } },
      ),
      yAxis: baseValueAxis("km"),
      series: typeNames.map((name) => ({
        name,
        type: "bar",
        stack: "type-km",
        barMaxWidth: 34,
        emphasis: { focus: "series" },
        data: buckets.map((bucket) => Number((bucket.values.get(name) || 0).toFixed(1))),
      })),
    },
    true,
  );
}

function renderStatusChart() {
  if (!statusChartRef.value || !summary.value || hasNoWorkoutData.value) return;
  statusChart ||= echarts.init(statusChartRef.value);
  statusChart.setOption({
    color: [CHART_COLORS.success, CHART_COLORS.danger, CHART_COLORS.brand],
    tooltip: baseTooltip({ trigger: "item", formatter: "{b}：{c} 次（{d}%）" }),
    legend: baseLegend({ top: undefined, bottom: 0, right: undefined, data: ["已完成", "缺课", "待完成"] }),
    series: [
      {
        name: "完成状态",
        type: "pie",
        radius: ["50%", "72%"],
        center: ["50%", "44%"],
        itemStyle: { borderColor: "#ffffff", borderWidth: 2, borderRadius: 4 },
        data: statusRows.value,
        label: { color: CHART_COLORS.textSecondary, fontSize: 12, fontFamily: CHART_FONT_FAMILY, formatter: "{b} {c}" },
      },
    ],
  });
}

function renderHealthChart() {
  if (!healthChartRef.value || !summary.value || hasNoWorkoutData.value) return;
  healthChart ||= echarts.init(healthChartRef.value);
  const completion = Math.min(numeric(summary.value.completion_rate), 100);
  const rpe = Math.min(numeric(summary.value.avg_rpe) * 10, 100);
  const pain = Math.min(numeric(summary.value.max_pain_level) * 10, 100);
  const doneRate =
    (summary.value.workout_count ?? 0) > 0
      ? ((summary.value.completed_count ?? 0) / (summary.value.workout_count ?? 1)) * 100
      : 0;

  healthChart.setOption({
    color: [CHART_COLORS.brand],
    tooltip: baseTooltip({ trigger: "item" }),
    radar: {
      radius: "66%",
      indicator: [
        { name: "完成率", max: 100 },
        { name: "完成课次", max: 100 },
        { name: "RPE 强度", max: 100 },
        { name: "疼痛信号", max: 100 },
      ],
      splitArea: { areaStyle: { color: ["#ffffff", "#f8fafc"] } },
      splitLine: { lineStyle: { color: CHART_COLORS.axisLine } },
      axisLine: { lineStyle: { color: CHART_COLORS.axisLine } },
      axisName: { color: CHART_COLORS.textSecondary, fontSize: 12, fontFamily: CHART_FONT_FAMILY },
    },
    series: [
      {
        name: "训练反馈",
        type: "radar",
        symbolSize: 6,
        lineStyle: { width: 2 },
        data: [{ name: "训练反馈", value: [completion, doneRate, rpe, pain] }],
        areaStyle: { color: CHART_COLORS.brandSoft },
      },
    ],
  });
}

function renderCharts() {
  renderDistanceChart();
  renderTypeChart();
  renderStatusChart();
  renderHealthChart();
}

function disposeCharts(){
  distanceChart?.dispose();
  typeChart?.dispose();
  statusChart?.dispose();
  healthChart?.dispose();
  distanceChart = null;
  typeChart = null;
  statusChart = null;
  healthChart = null;
}

async function loadDashboard() {
  if (hasNoCycles.value || hasNoActiveCycle.value) {
    summary.value = null;
    workouts.value = [];
    blocks.value = [];
    disposeCharts();
    return;
  }

  summary.value = await getDashboard(cycleId.value);
  workouts.value = await listPlannedWorkouts({ cycle_id: cycleId.value });
  blocks.value = await listTrainingBlocks(cycleId.value);

  if (hasNoWorkoutData.value) {
    disposeCharts();
    return;
  }
  await nextTick();
  renderCharts();
}

async function loadCycles() {
  cycles.value = await listTrainingCycles();
  lifecycle.value = await getTrainingCycleLifecycle();
  try {
    activeCycle.value = await getActiveTrainingCycle();
    cycleId.value = activeCycle.value.id;
  } catch {
    activeCycle.value = null;
    cycleId.value = null;
  }
}

async function reloadAll() {
  await loadCycles();
  await loadDashboard();
}

function resizeCharts() {
  distanceChart?.resize();
  typeChart?.resize();
  statusChart?.resize();
  healthChart?.resize();
}

onMounted(async () => {
  await reloadAll();
  window.addEventListener("resize", resizeCharts);
});

onBeforeUnmount(() => {
  window.removeEventListener("resize", resizeCharts);
  disposeCharts();
});
</script>

<style scoped>
.dashboard-page {
  gap: var(--gl-space-5);
}

.hero-actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}

.onboarding-card,
.empty-data-card {
  border: 1px solid var(--gl-border);
  border-radius: var(--gl-radius-md);
  background: var(--gl-bg-surface);
  box-shadow: var(--gl-shadow-xs);
}

.onboarding-kicker {
  margin-bottom: 8px;
  color: var(--gl-brand);
  font-size: 12px;
  font-weight: 700;
}

.onboarding-card h3,
.empty-data-card h3 {
  margin: 0;
  color: var(--gl-text-primary);
  font-size: 22px;
  line-height: 1.25;
}

.onboarding-card p,
.empty-data-card p {
  margin: 8px 0 0;
  color: var(--gl-text-muted);
}

.onboarding-card {
  display: grid;
  grid-template-columns: minmax(260px, 0.78fr) minmax(360px, 1fr);
  gap: 24px;
  align-items: stretch;
  padding: 28px;
}

.onboarding-copy {
  display: flex;
  flex-direction: column;
  justify-content: center;
}

.onboarding-actions {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14px;
}

.start-option {
  min-height: 160px;
  padding: 18px;
  border: 1px solid var(--gl-border);
  border-radius: var(--gl-radius-md);
  background: var(--gl-bg-subtle);
  color: var(--gl-text-primary);
  text-align: left;
  cursor: pointer;
  transition:
    transform var(--gl-duration-fast) var(--gl-ease),
    border-color var(--gl-duration-fast) var(--gl-ease),
    box-shadow var(--gl-duration-fast) var(--gl-ease),
    background var(--gl-duration-fast) var(--gl-ease);
}

.start-option:hover {
  transform: translateY(-2px);
  border-color: var(--gl-brand);
  background: var(--gl-bg-surface);
  box-shadow: var(--gl-shadow-md);
}

.start-option-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 40px;
  height: 40px;
  margin-bottom: 14px;
  border-radius: var(--gl-radius-sm);
  color: #ffffff;
  font-size: 12px;
  font-weight: 800;
}

.excel-option .start-option-icon {
  background: var(--gl-primary);
}

.ai-option .start-option-icon {
  background: var(--gl-brand);
}

.start-option strong {
  display: block;
  color: var(--gl-text-primary);
  font-size: 16px;
}

.start-option em {
  display: block;
  margin-top: 8px;
  color: var(--gl-text-muted);
  font-size: 13px;
  font-style: normal;
  line-height: 1.65;
}

.empty-data-card {
  padding: 32px;
  text-align: center;
}

.empty-data-card div {
  margin-top: 18px;
}

.metric-strip {
  display: grid;
  grid-template-columns: repeat(6, minmax(130px, 1fr));
  gap: 12px;
}

.metric-tile {
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  min-height: 108px;
  padding: 16px 18px;
  border: 1px solid var(--gl-border);
  border-radius: var(--gl-radius-md);
  background: var(--gl-bg-surface);
  box-shadow: var(--gl-shadow-xs);
}

.metric-tile span {
  display: block;
  color: var(--gl-text-muted);
  font-size: 12px;
  font-weight: 600;
}

.metric-tile strong {
  display: block;
  margin-top: 8px;
  color: var(--gl-text-primary);
  font-size: 26px;
  font-weight: 700;
  line-height: 1.1;
  letter-spacing: -0.02em;
}

.metric-tile strong small {
  margin-left: 3px;
  color: var(--gl-text-muted);
  font-size: 13px;
  font-weight: 500;
}

.metric-tile em {
  display: block;
  margin-top: 8px;
  color: var(--gl-text-muted);
  font-size: 11px;
  font-style: normal;
}

.metric-tile.is-actual strong {
  color: var(--gl-primary-strong);
}

.metric-tile.highlight {
  border-color: var(--gl-brand-border);
  background: var(--gl-brand-soft);
}

.metric-tile.highlight strong {
  color: var(--gl-brand-strong);
}

.metric-tile.pain strong {
  color: var(--gl-danger);
}

.chart-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px;
}

.chart-card,
.summary-table-card {
  min-width: 0;
  overflow-x: auto;
  padding: 18px 20px;
  border: 1px solid var(--gl-border);
  border-radius: var(--gl-radius-md);
  background: var(--gl-bg-surface);
  box-shadow: var(--gl-shadow-xs);
}

.chart-card.wide {
  min-height: 360px;
}

.chart-card-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 12px;
}

.chart-card-head h3 {
  margin: 0;
  color: var(--gl-text-primary);
  font-size: 15px;
  font-weight: 650;
}

.chart-card-head p {
  margin: 4px 0 0;
  color: var(--gl-text-muted);
  font-size: 12px;
}

.chart-badge {
  padding: 3px 10px;
  border: 1px solid var(--gl-brand-border);
  border-radius: var(--gl-radius-pill);
  color: var(--gl-brand-strong);
  background: var(--gl-brand-soft);
  font-size: 11px;
  font-weight: 650;
}

.chart {
  width: 100%;
  height: 300px;
}

.summary-table {
  width: 100%;
  min-width: 720px;
  border-collapse: separate;
  border-spacing: 0;
  overflow: hidden;
  border: 1px solid var(--gl-border-subtle);
  border-radius: var(--gl-radius-sm);
  font-size: 13px;
  font-variant-numeric: tabular-nums;
}

.summary-table th {
  padding: 10px 10px;
  color: var(--gl-text-secondary);
  background: var(--gl-bg-subtle);
  font-size: 12px;
  font-weight: 650;
  text-align: center;
}

.summary-table td {
  padding: 11px 10px;
  border-top: 1px solid var(--gl-border-subtle);
  background: var(--gl-bg-surface);
  color: var(--gl-text-primary);
  text-align: center;
}

.summary-table td:first-child {
  color: var(--gl-brand-strong);
  background: var(--gl-brand-soft);
  font-weight: 650;
  text-align: left;
  padding-left: 14px;
}

@media (max-width: 1200px) {
  .metric-strip {
    grid-template-columns: repeat(3, minmax(130px, 1fr));
  }
}

@media (max-width: 980px) {
  .hero-actions,
  .onboarding-card {
    align-items: stretch;
    grid-template-columns: 1fr;
    flex-direction: column;
  }

  .onboarding-actions,
  .chart-grid {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 680px) {
  .metric-strip {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 8px;
  }

  .metric-tile {
    min-height: 82px;
    padding: 12px 14px;
  }

  .metric-tile strong {
    margin-top: 6px;
    font-size: 22px;
  }

  .summary-table-card,
  .chart-card {
    padding: 14px;
  }

  .summary-table {
    min-width: 640px;
    font-size: 12px;
  }
}
</style>
