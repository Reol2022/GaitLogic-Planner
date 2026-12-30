<template>
  <div class="page-stack calendar-page">
    <PageHeader title="训练日历" subtitle="按月查看每日计划和完成情况，点击日期可查看日志摘要。">
      <template #actions><el-button type="primary" @click="router.push('/weekly-review')">查看周复盘</el-button></template>
    </PageHeader>
    <TrainingPlanWriteInbox @refresh="load" />
    <WorkoutLibraryPanel />

    <div class="toolbar calendar-toolbar">
      <div class="filter-row">
        <el-date-picker v-model="month" type="month" value-format="YYYY-MM" placeholder="选择月份" @change="load" />
        <el-select v-model="cycleId" placeholder="当前训练周期" style="width: 220px" @change="load">
          <el-option v-for="cycle in cycles" :key="cycle.id" :label="cycle.name" :value="cycle.id" />
        </el-select>
      </div>
      <el-button :icon="Refresh" @click="load">刷新</el-button>
    </div>

    <div class="summary-heading">
      <strong>本月概览</strong>
      <button type="button" :aria-expanded="summaryExpanded" @click="summaryExpanded = !summaryExpanded">
        {{ summaryExpanded ? "收起" : "展开" }}
      </button>
    </div>
    <section class="calendar-summary" :class="{ 'is-collapsed': !summaryExpanded }">
      <div class="metric-card">
        <p class="metric-label">计划跑量</p>
        <div class="metric-value">{{ formatKm(calendar?.summary.planned_distance_km) }}</div>
      </div>
      <div class="metric-card">
        <p class="metric-label">已完成跑量</p>
        <div class="metric-value">{{ formatKm(calendar?.summary.actual_distance_km) }}</div>
      </div>
      <div class="metric-card">
        <p class="metric-label">完成率</p>
        <div class="metric-value">{{ formatPercent(calendar?.summary.completion_rate) }}</div>
      </div>
      <div class="metric-card">
        <p class="metric-label">完成天数</p>
        <div class="metric-value">{{ calendar?.summary.completed_days ?? 0 }}</div>
      </div>
      <div class="metric-card">
        <p class="metric-label">未完成天数</p>
        <div class="metric-value">{{ calendar?.summary.missed_days ?? 0 }}</div>
      </div>
    </section>

    <section class="calendar-layout">
      <article
        class="panel calendar-panel"
        v-loading="loading"
        @touchstart.passive="handleTouchStart"
        @touchmove.passive="handleTouchMove"
        @touchend="handleTouchEnd"
        @touchcancel="handleTouchCancel"
      >
        <div class="mobile-swipe-tip">左右滑动切换月份</div>
        <div class="weekday-grid">
          <span v-for="weekday in weekdays" :key="weekday">{{ weekday }}</span>
        </div>
        <div class="month-grid">
          <div v-for="blank in leadingBlankCount" :key="`blank-${blank}`" class="calendar-cell is-blank" />
          <button
            v-for="day in calendar?.days || []"
            :key="day.date"
            type="button"
            class="calendar-cell"
            :class="[
              dayStatusClass(day),
              { selected: selectedDay?.date === day.date, 'is-today': day.date === todayString },
            ]"
            @click="selectDay(day)"
          >
            <span class="day-number gl-num">{{ Number(day.date.slice(8, 10)) }}</span>
            <span v-if="day.date === todayString" class="today-badge">今天</span>
            <span v-if="dayStatusSymbol(day)" class="day-status">{{ dayStatusSymbol(day) }}</span>
            <span
              v-if="day.main_type"
              class="day-type-pill"
              :style="{
                '--pill-color': typeMeta(day.main_type).color,
                '--pill-bg': typeMeta(day.main_type).bg,
                '--pill-border': typeMeta(day.main_type).border,
              }"
            >
              <i class="day-type-dot" aria-hidden="true" />
              {{ shortMainType(day.main_type) }}
            </span>
            <em v-if="day.planned_distance_km" class="gl-num">{{ Number(day.planned_distance_km).toFixed(1) }} km</em>
          </button>
        </div>
      </article>

      <aside class="panel detail-panel">
        <div class="panel-head">
          <div>
            <h3>{{ selectedDay?.date || "选择日期" }}</h3>
            <p>{{ selectedDay?.weekday || "点击日历中的一天查看详情" }}</p>
          </div>
          <span v-if="selectedDay" class="detail-status" :class="dayStatusClass(selectedDay)">
            {{ dayStatusSymbol(selectedDay) || "待" }}
          </span>
        </div>

        <template v-if="selectedDay">
          <dl class="detail-list">
            <div>
              <dt>计划内容</dt>
              <dd v-if="selectedDay.sessions && selectedDay.sessions.length > 1">
                <div v-for="session in selectedDay.sessions" :key="session.planned_workout_id">
                  <strong>第 {{ session.session_index }} 堂</strong>
                  <div style="white-space: pre-wrap">{{ session.planned_content }}</div>
                  <el-button plain size="small" @click="editLog(session.planned_workout_id)">编辑第 {{ session.session_index }} 堂日志</el-button>
                </div>
              </dd>
              <dd v-else style="white-space: pre-wrap">{{ selectedDay.planned_content || "休息 / 无训练计划" }}</dd>
            </div>
            <div>
              <dt>{{ detailSessionIndex == null ? "实际距离" : `第 ${detailSessionIndex} 堂实际距离` }}</dt>
              <dd>{{ selectedDay.actual_distance_km ? `${selectedDay.actual_distance_km} km` : "-" }}</dd>
            </div>
            <div>
              <dt>均配</dt>
              <dd>{{ formatPace(selectedDay.avg_pace_seconds_per_km) }}</dd>
            </div>
            <div>
              <dt>均心率</dt>
              <dd>{{ selectedDay.avg_heart_rate || "-" }}</dd>
            </div>
            <div>
              <dt>RPE</dt>
              <dd>{{ selectedDay.rpe ?? "-" }}</dd>
            </div>
            <div class="full">
              <dt>一句复盘</dt>
              <dd>{{ selectedDay.review_note || "-" }}</dd>
            </div>
          </dl>
          <el-button
            v-if="!selectedDay.sessions || selectedDay.sessions.length < 2"
            type="primary"
            :icon="EditPen"
            :disabled="!selectedDay.planned_workout_id"
            @click="editSelectedLog"
          >
            编辑日志
          </el-button>
        </template>
        <el-empty v-else description="请选择一个日期" />
      </aside>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import TrainingPlanWriteInbox from "@/components/TrainingPlanWriteInbox.vue";
import WorkoutLibraryPanel from "@/components/WorkoutLibraryPanel.vue";
import { useRouter } from "vue-router";
import { EditPen, Refresh } from "@element-plus/icons-vue";

import { getTrainingCalendar } from "@/api/trainingCalendar";
import { getActiveTrainingCycle, listTrainingCycles } from "@/api/trainingCycles";
import { getTrainingTypeMeta } from "@/utils/trainingTypeStyle";
import type {
  TrainingCalendarDay,
  TrainingCalendarResult,
  TrainingCycle,
  WorkoutMainTypeNormalized,
  WorkoutStatusNormalized,
} from "@/types/models";

const router = useRouter();
const weekdays = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"];
const todayString = formatLocalDate(new Date());
const month = ref(todayString.slice(0, 7));
const cycleId = ref<number | null>(null);
const activeCycle = ref<TrainingCycle | null>(null);
const cycles = ref<TrainingCycle[]>([]);
const calendar = ref<TrainingCalendarResult | null>(null);
const selectedDay = ref<TrainingCalendarDay | null>(null);
const loading = ref(false);
const summaryExpanded = ref(false);
let touchStartX = 0;
let touchStartY = 0;
let touchLatestX = 0;
let touchLatestY = 0;
let touchActive = false;
let suppressNextClick = false;

function formatLocalDate(value: Date) {
  const year = value.getFullYear();
  const monthValue = String(value.getMonth() + 1).padStart(2, "0");
  const day = String(value.getDate()).padStart(2, "0");
  return `${year}-${monthValue}-${day}`;
}

const leadingBlankCount = computed(() => {
  const firstDay = calendar.value?.days[0]?.date;
  if (!firstDay) return 0;
  const [year, monthValue, day] = firstDay.split("-").map(Number);
  const jsDay = new Date(year, monthValue - 1, day).getDay();
  return jsDay === 0 ? 6 : jsDay - 1;
});

async function load() {
  loading.value = true;
  try {
    const selectedDate = selectedDay.value?.date;
    calendar.value = await getTrainingCalendar({ month: month.value, cycle_id: cycleId.value });
    selectedDay.value = calendar.value.days.find((day) => day.date === selectedDate)
      || calendar.value.days.find((day) => day.planned_workout_id) || calendar.value.days[0] || null;
  } finally {
    loading.value = false;
  }
}

function selectDay(day: TrainingCalendarDay) {
  if (suppressNextClick) {
    suppressNextClick = false;
    return;
  }
  selectedDay.value = day;
}

function shiftMonth(delta: number) {
  if (loading.value) return;
  const [year, monthValue] = month.value.split("-").map(Number);
  const target = new Date(year, monthValue - 1 + delta, 1);
  const nextYear = target.getFullYear();
  const nextMonth = String(target.getMonth() + 1).padStart(2, "0");
  month.value = `${nextYear}-${nextMonth}`;
  load();
}

function handleTouchStart(event: TouchEvent) {
  if (event.touches.length !== 1) return;
  const touch = event.touches[0];
  touchStartX = touch.clientX;
  touchStartY = touch.clientY;
  touchLatestX = touch.clientX;
  touchLatestY = touch.clientY;
  touchActive = true;
}

function handleTouchMove(event: TouchEvent) {
  if (!touchActive || event.touches.length !== 1) return;
  const touch = event.touches[0];
  touchLatestX = touch.clientX;
  touchLatestY = touch.clientY;
}

function handleTouchEnd() {
  if (!touchActive) return;
  const deltaX = touchLatestX - touchStartX;
  const deltaY = touchLatestY - touchStartY;
  touchActive = false;
  if (Math.abs(deltaX) < 64 || Math.abs(deltaX) < Math.abs(deltaY) * 1.25) return;
  suppressNextClick = true;
  window.setTimeout(() => {
    suppressNextClick = false;
  }, 260);
  shiftMonth(deltaX < 0 ? 1 : -1);
}

function handleTouchCancel() {
  touchActive = false;
}

function editSelectedLog() {
  if (!selectedDay.value?.planned_workout_id) return;
  editLog(selectedDay.value.planned_workout_id);
}
function editLog(workoutId: number) {
  router.push(`/workouts/${workoutId}/log`);
}
const detailSessionIndex = computed(() => {
  const day = selectedDay.value;
  return day?.sessions && day.sessions.length > 1
    ? day.sessions.find(session => session.planned_workout_id === day.planned_workout_id)?.session_index
    : undefined;
});

function isPastDay(day: TrainingCalendarDay) {
  return day.date < todayString;
}

function isUnfilledPastDay(day: TrainingCalendarDay) {
  return isPastDay(day) && (day.status_normalized === "not_started" || day.status_normalized === "unknown");
}

function dayStatusSymbol(day: TrainingCalendarDay) {
  if (isUnfilledPastDay(day)) return "×";
  return statusSymbol(day.status_normalized);
}

function statusSymbol(status: WorkoutStatusNormalized) {
  const symbols: Record<WorkoutStatusNormalized, string> = {
    completed_high: "√",
    completed_normal: "√",
    completed_adjusted: "半√",
    missed: "×",
    rest: "休",
    rest_or_cancelled: "休",
    skipped: "×",
    not_started: "",
    unknown: "",
  };
  return symbols[status] || "";
}

function dayStatusClass(day: TrainingCalendarDay) {
  if (isUnfilledPastDay(day)) return "is-missed";
  return statusClass(day.status_normalized);
}

function statusClass(status: WorkoutStatusNormalized) {
  if (status === "completed_high" || status === "completed_normal") return "is-done";
  if (status === "completed_adjusted") return "is-adjusted";
  if (status === "missed" || status === "skipped") return "is-missed";
  if (status === "rest" || status === "rest_or_cancelled") return "is-rest";
  return "is-pending";
}

function typeMeta(type?: string | null) {
  return getTrainingTypeMeta(type);
}

function shortMainType(type?: WorkoutMainTypeNormalized | string | null) {
  if (!type) return "";
  return getTrainingTypeMeta(type).shortLabel;
}

function formatKm(value?: number | string | null) {
  return `${Number(value || 0).toFixed(1)} km`;
}

function formatPercent(value?: number | string | null) {
  return `${Math.round(Number(value || 0) * 100)}%`;
}

function formatPace(seconds?: number | null) {
  if (!seconds) return "-";
  const minute = Math.floor(seconds / 60);
  const second = seconds % 60;
  return `${minute}:${String(second).padStart(2, "0")}/km`;
}

onMounted(async () => {
  cycles.value = await listTrainingCycles();
  try {
    activeCycle.value = await getActiveTrainingCycle();
    cycleId.value = activeCycle.value.id;
  } catch {
    activeCycle.value = null;
    cycleId.value = null;
  }
  await load();
});
</script>

<style scoped>
.calendar-page {
  gap: 14px;
}

.calendar-layout {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: 16px;
  align-items: start;
}

.calendar-summary {
  display: grid;
  grid-template-columns: repeat(5, minmax(120px, 1fr));
  gap: 10px;
}

.summary-heading {
  display: none;
}

.calendar-layout {
  grid-template-columns: minmax(0, 1fr) 340px;
}

.calendar-panel,
.detail-panel {
  padding: 16px;
}

.mobile-swipe-tip {
  display: none;
}

.weekday-grid,
.month-grid {
  display: grid;
  grid-template-columns: repeat(7, minmax(0, 1fr));
  gap: 6px;
}

.weekday-grid {
  margin-bottom: 8px;
  color: #667085;
  font-size: 12px;
  font-weight: 700;
  text-align: center;
}

.calendar-cell {
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 5px;
  min-height: 102px;
  padding: 9px;
  overflow: hidden;
  border: 1px solid var(--gl-border);
  border-radius: var(--gl-radius-sm);
  color: var(--gl-text-primary);
  background: var(--gl-bg-surface);
  text-align: left;
  cursor: pointer;
  transition:
    border-color var(--gl-duration-fast) var(--gl-ease),
    box-shadow var(--gl-duration-fast) var(--gl-ease),
    transform var(--gl-duration-fast) var(--gl-ease),
    background-color var(--gl-duration-fast) var(--gl-ease);
}

@media (hover: hover) {
  .calendar-cell:not(.is-blank):hover {
    transform: translateY(-1px);
    border-color: var(--gl-brand-border);
    box-shadow: var(--gl-shadow-sm);
  }
}

.calendar-cell.is-blank {
  border-color: transparent;
  background: transparent;
  cursor: default;
}

.calendar-cell.selected {
  border-color: var(--gl-brand);
  box-shadow: 0 0 0 2px rgba(25, 118, 210, 0.18);
}

.calendar-cell.is-today {
  border-color: var(--gl-brand);
  background: var(--gl-brand-soft);
  box-shadow: inset 0 0 0 1px var(--gl-brand);
}

.calendar-cell.is-today.selected {
  box-shadow:
    inset 0 0 0 1px var(--gl-brand),
    0 0 0 2px rgba(25, 118, 210, 0.22);
}

.day-number {
  position: relative;
  z-index: 1;
  color: var(--gl-text-primary);
  font-size: 14px;
  font-weight: 700;
  line-height: 1.2;
}

.day-status {
  position: absolute;
  top: 7px;
  right: 7px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 22px;
  height: 20px;
  padding: 0 5px;
  border-radius: 6px;
  color: var(--gl-text-muted);
  background: rgba(255, 255, 255, 0.85);
  font-size: 11px;
  font-weight: 700;
  line-height: 1;
}

.today-badge {
  position: absolute;
  right: 7px;
  bottom: 7px;
  z-index: 2;
  padding: 2px 7px;
  border-radius: var(--gl-radius-pill);
  color: #ffffff !important;
  background: var(--gl-brand) !important;
  font-size: 10px;
  font-weight: 700;
  line-height: 1.3;
}

.day-type-pill {
  position: relative;
  z-index: 1;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  margin-top: 4px;
  padding: 2px 7px;
  border: 1px solid var(--pill-border);
  border-radius: var(--gl-radius-pill);
  background: var(--pill-bg);
  color: var(--pill-color);
  font-size: 11px;
  font-weight: 650;
  line-height: 1.3;
  max-width: 100%;
  white-space: nowrap;
}

.day-type-dot {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: var(--pill-color);
  flex-shrink: 0;
}

.calendar-cell em {
  position: relative;
  z-index: 1;
  margin-top: auto;
  color: var(--gl-text-secondary);
  font-size: 11px;
  font-weight: 600;
  font-style: normal;
}

.is-done {
  border-color: #c7e4d1;
  background: #f6fcf8;
}

.is-done .day-status {
  color: #12764f;
  background: #e6f6ec;
}

.is-adjusted {
  border-color: #ead9a8;
  background: #fffaf2;
}

.is-adjusted .day-status {
  color: #8a5a10;
  background: #f6ebc8;
}

.is-missed {
  border-color: #ecc7c7;
  background: #fff7f7;
}

.is-missed .day-status {
  color: #a73636;
  background: #f8e4e4;
}

.is-rest {
  color: #7a4d12;
  border-color: #ead9a8;
  background: #fffaf0;
}

.is-rest .day-status {
  color: #8a5a10;
  background: #f6ebc8;
}

.is-pending {
  border-color: #d9e2ec;
  background: #ffffff;
}

.panel-head {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 14px;
}

.panel-head h3 {
  margin: 0;
  font-size: 18px;
}

.panel-head p {
  margin: 5px 0 0;
  color: #667085;
  font-size: 13px;
}

.detail-status {
  display: grid;
  place-items: center;
  width: 42px;
  height: 42px;
  border-radius: 8px;
  font-weight: 800;
}

.detail-list {
  display: grid;
  gap: 12px;
  margin: 0 0 16px;
}

.detail-list div {
  display: grid;
  gap: 4px;
  padding-bottom: 10px;
  border-bottom: 1px solid #edf0f3;
}

.detail-list dt {
  color: #667085;
  font-size: 12px;
}

.detail-list dd {
  margin: 0;
  color: #172033;
  line-height: 1.6;
}

@media (max-width: 900px) {
  .calendar-summary {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .calendar-layout {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 640px) {
  .summary-heading {
    display: flex;
    align-items: center;
    justify-content: space-between;
    min-height: 42px;
    padding: 0 12px;
    border: 1px solid var(--card-border);
    border-radius: var(--card-radius);
    background: #ffffff;
    box-shadow: var(--card-shadow);
  }

  .summary-heading strong {
    color: var(--text);
    font-size: 14px;
  }

  .summary-heading button {
    padding: 6px 0;
    border: 0;
    color: var(--primary);
    background: transparent;
    font: inherit;
    font-size: 13px;
    cursor: pointer;
  }

  .calendar-summary.is-collapsed {
    display: none;
  }

  .calendar-summary {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .calendar-panel,
  .detail-panel {
    padding: 12px;
  }

  .calendar-panel {
    touch-action: pan-y;
  }

  .mobile-swipe-tip {
    display: block;
    margin: -2px 0 8px;
    color: #667085;
    font-size: 12px;
    text-align: center;
  }

  .weekday-grid,
  .month-grid {
    gap: 4px;
  }

  .calendar-cell {
    min-height: 74px;
    padding: 5px 4px;
    gap: 3px;
    border-radius: 7px;
  }

  .day-number {
    font-size: 12px;
  }

  .day-status {
    top: 3px;
    right: 3px;
    min-width: 15px;
    height: 16px;
    padding: 0 3px;
    font-size: 9px;
  }

  .day-type-pill {
    margin-top: 4px;
    padding: 1px 4px;
    gap: 3px;
    font-size: 10px;
  }

  .day-type-dot {
    display: none;
  }

  .calendar-cell em {
    display: none;
  }

  .today-badge {
    right: 3px;
    bottom: 3px;
    padding: 1px 4px;
    font-size: 9px;
  }
}
</style>
