<template>
  <div class="gl-cal-tab">
    <div class="gl-cal-toolbar">
      <div class="gl-cal-filters">
        <el-date-picker
          v-model="monthModel"
          type="month"
          value-format="YYYY-MM"
          placeholder="选择月份"
          class="gl-cal-month-picker"
          @change="emit('reload')"
        />
        <el-select
          v-model="cycleModel"
          placeholder="当前训练周期"
          class="gl-cal-cycle-select"
          clearable
          @change="emit('reload')"
        >
          <el-option v-for="cycle in cycles" :key="cycle.id" :label="cycle.name" :value="cycle.id" />
        </el-select>
      </div>
      <div class="gl-cal-actions">
        <div class="gl-cal-mode" role="tablist" :style="{ '--seg-i': calMode === 'week' ? '1' : '0' }">
          <span class="gl-cal-mode__thumb" aria-hidden="true" />
          <button type="button" :class="{ 'is-active': calMode === 'month' }" @click="calMode = 'month'">月历</button>
          <button type="button" :class="{ 'is-active': calMode === 'week' }" @click="calMode = 'week'">所选周</button>
        </div>
        <el-button class="gl-cal-refresh" :icon="Refresh" :loading="loading" @click="emit('reload')">刷新</el-button>
      </div>
    </div>

    <section class="gl-cal-summary">
      <div class="gl-cs-card">
        <span>实际跑量</span>
        <strong class="gl-num gl-accent">{{ fmtKm(calendar?.summary.actual_distance_km) }}</strong>
        <small>计划 {{ fmtKm(calendar?.summary.planned_distance_km) }}</small>
      </div>
      <div class="gl-cs-card">
        <span>训练天数</span>
        <strong class="gl-num">{{ summaryTrainingDays }} 天</strong>
        <small>{{ summaryTotalActivities }} 条独立活动</small>
      </div>
      <div class="gl-cs-card">
        <span>课表完成</span>
        <strong class="gl-num">{{ summaryPlannedCompletedLabel }}</strong>
        <small>{{ summaryMissedSubtext }}</small>
      </div>
      <div class="gl-cs-card">
        <span>里程完成率</span>
        <strong class="gl-num">{{ fmtPct(calendar?.summary.completion_rate) }}</strong>
        <small>按计划里程计算</small>
      </div>
    </section>

    <section class="gl-cal-layout">
      <article
        class="gl-cal-panel"
        @touchstart.passive="onTouchStart"
        @touchend="onTouchEnd"
      >
        <RefreshingBar :active="loading && Boolean(calendar)" label="正在更新月历" />
        <div v-if="loading && !calendar" class="gl-skeleton" style="height: 300px; border-radius: 12px" />
        <template v-else>
        <div class="gl-cal-weekdays">
          <span v-for="w in weekdays" :key="w">{{ w }}</span>
        </div>
        <div class="gl-cal-grid">
          <div v-for="blank in visibleLeadingBlanks" :key="'b' + blank" class="gl-cal-cell is-blank" />
          <button
            v-for="day in visibleDays"
            :key="day.date"
            type="button"
            class="gl-cal-cell"
            :class="[
              cellStateClass(day),
              { 'is-selected': selectedDay?.date === day.date, 'is-today': day.date === todayString },
            ]"
            @click="selectDay(day)"
          >
            <span class="gl-cell-num gl-num">{{ Number(day.date.slice(8, 10)) }}</span>
            <span v-if="day.date === todayString" class="gl-today-tag">今天</span>
            <span v-if="cellBadge(day)" class="gl-cell-badge">{{ cellBadge(day) }}</span>
            <span v-if="day.planned_workout_id && day.main_type" class="gl-cell-type">{{ shortType(day.main_type) }}</span>
            <span v-if="hasActivity(day)" class="gl-cell-act-dot" title="有实际活动" />
            <em v-if="day.planned_distance_km" class="gl-num gl-cell-km">{{ Number(day.planned_distance_km).toFixed(1) }} km</em>
            <em v-else-if="Number(day.actual_distance_km ?? 0) > 0" class="gl-num gl-cell-km is-actual">{{ Number(day.actual_distance_km).toFixed(1) }} km</em>
          </button>
        </div>

        <div class="gl-cal-legend">
          <span><i class="dot dot-act" />有实际活动</span>
          <span><i class="dot dot-plan" />有正式计划</span>
          <span><i class="dot dot-rest" />已确认休息日</span>
        </div>
        </template>
      </article>

      <aside class="gl-cal-detail">
        <Transition name="gl-panel-fade" mode="out-in">
        <div v-if="selectedDay" :key="selectedDay.date">
          <div class="gl-cd-head">
            <div>
              <h3>{{ selectedDay.date }}</h3>
              <p>{{ selectedDay.weekday }}</p>
            </div>
            <span class="gl-badge" :class="detailBadgeClass(selectedDay)">{{ detailStateLabel(selectedDay) }}</span>
          </div>

          <dl class="gl-cd-dl">
            <div class="full">
              <dt>计划内容</dt>
              <dd v-if="selectedDay.sessions && selectedDay.sessions.length > 1">
                <div v-for="s in selectedDay.sessions" :key="s.planned_workout_id" class="gl-cd-session">
                  <strong>第 {{ s.session_index }} 堂</strong>
                  <span>{{ s.planned_content }}</span>
                  <el-button size="small" plain @click="emit('editLog', s.planned_workout_id)">编辑日志</el-button>
                </div>
              </dd>
              <dd v-else>{{ detailPlanText(selectedDay) }}</dd>
            </div>
            <div v-if="!selectedDay.has_plan && !selectedDay.planned_workout_id && hasActivity(selectedDay)" class="full">
              <dt>计划外活动摘要</dt>
              <dd>{{ selectedDay.activity_summary || `已记录 ${selectedDay.actual_activity_count ?? 1} 条计划外活动` }}</dd>
            </div>
            <div><dt>实际距离</dt><dd class="gl-num">{{ selectedDay.actual_distance_km != null ? `${selectedDay.actual_distance_km} km` : '—' }}</dd></div>
            <div>
              <dt>{{ paceLabel(selectedDay) }}</dt>
              <dd class="gl-num">{{ fmtPace(selectedDay.avg_pace_seconds_per_km) }}</dd>
            </div>
            <div><dt>均心率</dt><dd class="gl-num">{{ selectedDay.avg_heart_rate != null ? `${selectedDay.avg_heart_rate} bpm` : '—' }}</dd></div>
            <div><dt>RPE</dt><dd class="gl-num">{{ selectedDay.rpe ?? '—' }}</dd></div>
            <div v-if="showDurationBasisNote(selectedDay)" class="full">
              <dt>时间口径说明</dt>
              <dd class="gl-cd-duration-note">计时 {{ fmtDuration(selectedDay.total_duration_seconds) }} · 移动 {{ fmtDuration(selectedDay.moving_time_seconds) }}</dd>
            </div>
          </dl>

          <el-button
            v-if="selectedDay.planned_workout_id && (!selectedDay.sessions || selectedDay.sessions.length < 2)"
            type="primary"
            :icon="EditPen"
            style="width: 100%; margin-top: 10px"
            @click="emit('editLog', selectedDay.planned_workout_id)"
          >编辑日志</el-button>

          <div class="gl-cd-acts">
            <h4>当天活动</h4>
            <p v-if="selectedDay.date > todayString" class="gl-cd-muted">未来日期仅展示计划，不查询实际活动。</p>
            <div v-else-if="dayActsLoading" class="gl-skeleton" style="height: 54px; border-radius: 10px" />
            <p v-else-if="!dayActivities.length" class="gl-cd-muted">当天暂无已记录活动。</p>
            <button
              v-for="act in dayActivities"
              :key="act.id"
              type="button"
              class="gl-day-act-row"
              @click="emit('openActivity', act)"
            >
              <div>
                <strong>{{ act.title || shortType(act.training_type) || '跑步记录' }}</strong>
                <small>{{ timeLabel(act.start_time_local) }} {{ fmtDuration(act.duration_seconds) }} · {{ fmtPace(act.average_pace_seconds_per_km) }}</small>
              </div>
              <span class="gl-num gl-day-act-km">{{ act.distance_km != null ? `${act.distance_km.toFixed(2)} km` : '—' }}</span>
            </button>
          </div>
        </div>
        <el-empty v-else key="empty" description="请选择一个日期" />
        </Transition>
      </aside>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { EditPen, Refresh } from "@element-plus/icons-vue";
import { RefreshingBar } from "@/design-system";
import { getMobileActivities, type MobileActivityItem } from "@/api/mobileTraining";
import type { TrainingCalendarDay, TrainingCalendarResult, TrainingCycle } from "@/types/models";

const props = defineProps<{
  calendar: TrainingCalendarResult | null;
  cycles: TrainingCycle[];
  month: string;
  cycleId: number | null;
  loading: boolean;
}>();

const emit = defineEmits<{
  "update:month": [val: string];
  "update:cycleId": [val: number | null];
  reload: [];
  editLog: [workoutId: number];
  openActivity: [item: MobileActivityItem];
}>();

const monthModel = computed({
  get: () => props.month,
  set: (v) => emit("update:month", v),
});
const cycleModel = computed({
  get: () => props.cycleId,
  set: (v) => emit("update:cycleId", v ?? null),
});

const weekdays = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"];
const todayString = (() => {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
})();

const calMode = ref<"month" | "week">("month");
const selectedDay = ref<TrainingCalendarDay | null>(null);
const dayActivities = ref<MobileActivityItem[]>([]);
const dayActsLoading = ref(false);
let touchStartX = 0;

function onTouchStart(e: TouchEvent) {
  touchStartX = e.touches[0]?.clientX ?? 0;
}
function onTouchEnd(e: TouchEvent) {
  const endX = e.changedTouches[0]?.clientX ?? 0;
  const dx = endX - touchStartX;
  if (Math.abs(dx) < 64) return;
  const [y, m] = props.month.split("-").map(Number);
  const next = new Date(y, m - 1 + (dx < 0 ? 1 : -1), 1);
  emit("update:month", `${next.getFullYear()}-${String(next.getMonth() + 1).padStart(2, "0")}`);
  emit("reload");
}

const allDays = computed(() => props.calendar?.days ?? []);
const leadingBlankCount = computed(() => {
  const first = allDays.value[0]?.date;
  if (!first) return 0;
  const [y, m, d] = first.split("-").map(Number);
  const wd = new Date(y, m - 1, d).getDay();
  return wd === 0 ? 6 : wd - 1;
});

const visibleDays = computed(() => {
  if (calMode.value === "month" || !allDays.value.length) return allDays.value;
  const target = selectedDay.value?.date || allDays.value[0].date;
  const idx = Math.max(0, allDays.value.findIndex((d) => d.date === target));
  const [y, m, d] = target.split("-").map(Number);
  const wd = new Date(y, m - 1, d).getDay();
  const offset = wd === 0 ? 6 : wd - 1;
  const start = Math.max(0, idx - offset);
  return allDays.value.slice(start, Math.min(allDays.value.length, start + 7));
});

const visibleLeadingBlanks = computed(() => {
  if (calMode.value === "month") return leadingBlankCount.value;
  const first = visibleDays.value[0]?.date;
  if (!first) return 0;
  const [y, m, d] = first.split("-").map(Number);
  const wd = new Date(y, m - 1, d).getDay();
  return wd === 0 ? 6 : wd - 1;
});

function isConfirmedRest(day: TrainingCalendarDay) {
  if (day.day_state) return day.day_state === "confirmed_rest";
  return day.has_confirmed_rest === true || (Boolean(day.planned_workout_id) && day.main_type === "rest");
}
function hasActivity(day: TrainingCalendarDay) {
  return (day.actual_activity_count ?? 0) > 0 || Boolean(day.has_garmin_activity) || Number(day.actual_distance_km ?? 0) > 0 || day.day_state === "unplanned_activity";
}

function cellStateClass(day: TrainingCalendarDay) {
  if (day.day_state === "planned_completed" || day.day_state === "unplanned_activity") return "state-done";
  if (day.day_state === "planned_partial") return "state-partial";
  if (day.day_state === "planned_missed") return "state-missed";
  if (day.day_state === "confirmed_rest") return "state-rest";
  return "state-empty";
}
function cellBadge(day: TrainingCalendarDay) {
  if (day.day_state === "planned_completed") return "✓";
  if (day.day_state === "planned_partial") return "◐";
  if (day.day_state === "planned_missed") return "×";
  if (day.day_state === "confirmed_rest") return "休";
  if (day.day_state === "unplanned_activity") return "跑";
  return "";
}
function detailStateLabel(day: TrainingCalendarDay) {
  const map: Record<string, string> = {
    planned_completed: "已完成",
    planned_partial: "调整完成",
    planned_missed: "未完成",
    planned_upcoming: "待执行",
    unplanned_activity: "计划外活动",
    confirmed_rest: "已确认休息日",
    no_plan_no_record: "无计划无记录",
  };
  if (day.day_state && map[day.day_state]) return map[day.day_state];
  if (isConfirmedRest(day)) return "已确认休息日";
  if (hasActivity(day)) return "有实际活动";
  return "无计划无记录";
}
function detailBadgeClass(day: TrainingCalendarDay) {
  if (day.day_state === "planned_completed" || day.day_state === "unplanned_activity") return "gl-badge--ok";
  if (day.day_state === "planned_partial") return "gl-badge--warn";
  if (day.day_state === "planned_missed") return "gl-badge--err";
  return "";
}
const summaryTrainingDays = computed(() => {
  const s = props.calendar?.summary;
  if (s?.training_days != null) return s.training_days;
  return allDays.value.filter((d) => hasActivity(d)).length;
});
const summaryTotalActivities = computed(() => {
  const s = props.calendar?.summary;
  if (s?.total_activities != null) return s.total_activities;
  return allDays.value.reduce((acc, d) => acc + (d.actual_activity_count ?? (hasActivity(d) ? 1 : 0)), 0);
});
const summaryPlannedDays = computed(() => {
  const s = props.calendar?.summary;
  if (s?.planned_days != null) return s.planned_days;
  return allDays.value.filter((d) => d.planned_workout_id != null && !isConfirmedRest(d)).length;
});
const summaryPlannedCompletedLabel = computed(() => {
  const s = props.calendar?.summary;
  const done =
    s?.planned_completed_days ??
    allDays.value.filter(
      (d) => d.day_state === "planned_completed" || d.day_state === "planned_partial",
    ).length;
  return summaryPlannedDays.value > 0 ? `${done}/${summaryPlannedDays.value} 天` : `${done} 天`;
});
const summaryMissedSubtext = computed(() => {
  if (summaryPlannedDays.value === 0) return "本月无正式排课";
  return `未完成 ${props.calendar?.summary.missed_days ?? 0} 天`;
});

function detailPlanText(day: TrainingCalendarDay) {
  if (day.has_plan || day.planned_workout_id) return day.planned_content || "计划内容暂无";
  if (isConfirmedRest(day)) return "已确认休息日";
  return "当日无正式训练计划";
}

function paceLabel(day: TrainingCalendarDay) {
  if ((day.actual_activity_count ?? 0) > 1) return "汇总均配";
  if (day.pace_basis === "timer") return "均配（计时）";
  return "均配";
}

function showDurationBasisNote(day: TrainingCalendarDay) {
  return (
    day.total_duration_seconds != null &&
    day.moving_time_seconds != null &&
    day.total_duration_seconds !== day.moving_time_seconds
  );
}

function shortType(type?: string | null) {
  const map: Record<string, string> = {
    easy: "轻松跑", easy_with_speed: "轻松+", interval_speed: "间歇", tempo: "节奏",
    threshold: "阈值", recovery: "恢复", long_run: "长距离", rest: "休息", mixed: "混合",
  };
  return type ? map[type.toLowerCase()] || "" : "";
}
function fmtKm(v?: number | string | null) {
  const n = Number(v ?? 0);
  return Number.isFinite(n) ? `${n.toFixed(1)} km` : "—";
}
function fmtPct(v?: number | string | null) {
  const n = Number(v ?? 0);
  return Number.isFinite(n) && Number(props.calendar?.summary.planned_distance_km ?? 0) > 0 ? `${Math.round(n * 100)}%` : "—";
}
function fmtPace(sec?: number | null) {
  if (!sec || sec <= 0) return "—";
  const rounded = Math.round(sec);
  return `${Math.floor(rounded / 60)}:${String(rounded % 60).padStart(2, "0")}/km`;
}
function fmtDuration(sec?: number | null) {
  if (sec == null || sec < 0) return "—";
  const h = Math.floor(sec / 3600);
  const m = Math.floor((sec % 3600) / 60);
  const s = Math.round(sec % 60);
  return h > 0 ? `${h}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}` : `${m}:${String(s).padStart(2, "0")}`;
}
function timeLabel(raw?: string | null) {
  const m = raw ? /T(\d{2}:\d{2})/.exec(raw) : null;
  return m ? `${m[1]} ·` : "";
}

async function loadDayActivities(dateStr: string) {
  if (!dateStr || dateStr > todayString) {
    dayActivities.value = [];
    return;
  }
  dayActsLoading.value = true;
  try {
    const res = await getMobileActivities({ start_date: dateStr, end_date: dateStr, limit: 50 });
    dayActivities.value = res.items;
  } catch {
    dayActivities.value = [];
  } finally {
    dayActsLoading.value = false;
  }
}

function selectDay(day: TrainingCalendarDay) {
  selectedDay.value = day;
  void loadDayActivities(day.date);
}

watch(
  () => props.calendar,
  (cal) => {
    if (!cal?.days.length) {
      selectedDay.value = null;
      return;
    }
    const prev = selectedDay.value?.date;
    const picked =
      cal.days.find((d) => d.date === prev) ||
      cal.days.find((d) => d.date === todayString) ||
      cal.days.find((d) => hasActivity(d) || d.planned_workout_id) ||
      cal.days[0];
    selectedDay.value = picked;
    void loadDayActivities(picked.date);
  },
  { immediate: true },
);
</script>

<style scoped>
.gl-cal-tab { display: flex; flex-direction: column; gap: 14px; }
.gl-cal-toolbar { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px; }
.gl-cal-filters, .gl-cal-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.gl-cal-cycle-select { width: 210px; }
@media (max-width: 767px) {
  .gl-cal-toolbar { flex-direction: column; align-items: stretch; gap: 8px; }
  .gl-cal-filters {
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(0, 1.15fr);
    gap: 8px;
    width: 100%;
  }
  .gl-cal-filters :deep(.el-date-editor),
  .gl-cal-cycle-select { width: 100% !important; min-width: 0; }
  .gl-cal-actions { display: flex; flex-wrap: nowrap; width: 100%; gap: 8px; }
  .gl-cal-mode { flex: 1; }
  .gl-cal-refresh { flex-shrink: 0; width: auto !important; }
}
.gl-cal-mode {
  position: relative;
  display: inline-grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  padding: 3px;
  border-radius: 10px;
  background: var(--wash);
  border: 1px solid var(--rule);
  --seg-i: 0;
}
.gl-cal-mode__thumb {
  position: absolute;
  top: 3px;
  bottom: 3px;
  left: 3px;
  width: calc((100% - 6px) / 2);
  border-radius: 7px;
  background: var(--paper);
  box-shadow: 0 1px 4px rgba(0,0,0,0.08);
  transform: translateX(calc(var(--seg-i, 0) * 100%));
  transition: transform var(--dur-base) var(--curve);
  pointer-events: none;
  z-index: 0;
}
.gl-cal-mode button {
  position: relative;
  z-index: 1;
  padding: 0 12px; height: 28px; border: 0; border-radius: 7px; background: transparent;
  font-size: 12.5px; font-weight: 600; color: var(--mut); cursor: pointer;
  transition: color var(--dur-fast) ease;
}
.gl-cal-mode button.is-active { color: var(--ink); }

.gl-cal-summary { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px; }
@media (max-width: 767px) { .gl-cal-summary { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; } }
.gl-cs-card { background: var(--paper); border: 1px solid var(--edge); border-radius: var(--radius-md); padding: 12px 14px; box-shadow: var(--sh); min-width: 0; }
.gl-cs-card span { display: block; font-size: 11.5px; color: var(--dim); }
.gl-cs-card strong { display: block; margin-top: 3px; font-size: 18px; font-weight: 800; color: var(--ink); }
.gl-cs-card small { display: block; margin-top: 3px; font-size: 11px; color: var(--dim); }
.gl-cs-card .gl-accent { color: var(--a); }
.gl-cd-duration-note { font-size: 12.5px !important; font-weight: 550 !important; color: var(--mut) !important; }

.gl-cal-layout { display: grid; grid-template-columns: minmax(0, 1fr); gap: 16px; }
@media (min-width: 1024px) {
  .gl-cal-layout { grid-template-columns: minmax(0, 1.55fr) minmax(320px, 1fr); align-items: start; }
}
.gl-cal-panel, .gl-cal-detail {
  background: var(--paper); border: 1px solid var(--edge); border-radius: var(--radius-lg); padding: 18px; box-shadow: var(--sh);
}
.gl-cal-weekdays { display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); margin-bottom: 6px; text-align: center; font-size: 12px; color: var(--dim); font-weight: 600; }
.gl-cal-grid { display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); gap: 6px; }
.gl-cal-cell {
  position: relative; min-height: 76px; padding: 7px 6px; border-radius: 12px;
  border: 1px solid var(--rule); background: var(--subtle); color: var(--ink);
  display: flex; flex-direction: column; align-items: flex-start; gap: 2px;
  cursor: pointer; text-align: left;
  transition: border-color 160ms ease, background-color 160ms ease, transform var(--dur-micro) var(--curve), box-shadow var(--dur-fast) var(--curve);
}
.gl-cal-cell:active:not(.is-blank) { opacity: 0.86; }
.gl-cal-cell.is-blank { background: transparent; border-color: transparent; pointer-events: none; }
.gl-cal-cell.state-done { background: var(--ok-bg); border-color: rgba(13, 148, 136, 0.25); }
.gl-cal-cell.state-partial { background: var(--warn-bg); border-color: var(--warn-border); }
.gl-cal-cell.state-missed { background: var(--err-bg); border-color: rgba(225, 29, 72, 0.25); }
.gl-cal-cell.state-rest { background: var(--wash); }
.gl-cal-cell.is-today { border-color: var(--vivid); }
.gl-cal-cell.is-selected { box-shadow: 0 0 0 2px var(--vivid); }
.gl-cell-num { font-size: 13px; font-weight: 700; }
.gl-today-tag { position: absolute; top: 5px; right: 5px; font-size: 10px; font-weight: 700; color: var(--a); }
.gl-cell-badge { font-size: 11px; font-weight: 700; color: var(--mut); }
.gl-cell-type { font-size: 11px; color: var(--ink); font-weight: 560; }
.gl-cell-km { font-style: normal; font-size: 11px; color: var(--mut); margin-top: auto; }
.gl-cell-km.is-actual { color: var(--ok); font-weight: 650; }
.gl-cell-act-dot { position: absolute; bottom: 6px; right: 6px; width: 6px; height: 6px; border-radius: 50%; background: var(--ok); }
@media (max-width: 767px) {
  .gl-cal-cell { min-height: 54px; padding: 6px 3px; align-items: center; justify-content: flex-start; gap: 3px; }
  .gl-cell-type, .gl-cell-km, .gl-today-tag { display: none; }
  .gl-cell-act-dot { position: static; margin-top: 1px; }
  .gl-cell-badge { display: none; }
}
.gl-cal-legend { display: flex; flex-wrap: wrap; justify-content: center; gap: 16px; margin-top: 12px; padding-top: 10px; border-top: 1px solid var(--rule); font-size: 12px; color: var(--mut); }
.gl-cal-legend span { display: inline-flex; align-items: center; gap: 6px; }
.dot { display: inline-block; width: 7px; height: 7px; border-radius: 50%; }
.dot-act { background: var(--ok); }
.dot-plan { border: 1.5px solid var(--vivid); }
.dot-rest { width: 10px; height: 2px; border-radius: 2px; background: var(--dim); }

.gl-cd-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 8px; margin-bottom: 12px; }
.gl-cd-head h3 { margin: 0; font-size: 17px; color: var(--ink); }
.gl-cd-head p { margin: 2px 0 0; font-size: 12.5px; color: var(--dim); }
.gl-cd-dl { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; margin: 0; }
.gl-cd-dl > div { background: var(--wash); border-radius: var(--radius-sm); padding: 10px 12px; }
.gl-cd-dl > div.full { grid-column: 1 / -1; }
.gl-cd-dl dt { font-size: 11.5px; color: var(--dim); }
.gl-cd-dl dd { margin: 3px 0 0; font-size: 14px; font-weight: 650; color: var(--ink); }
.gl-cd-session { display: flex; align-items: center; justify-content: space-between; gap: 8px; padding: 4px 0; }
.gl-cd-acts { margin-top: 16px; padding-top: 14px; border-top: 1px solid var(--rule); }
.gl-cd-acts h4 { margin: 0 0 8px; font-size: 14px; font-weight: 700; color: var(--ink); }
.gl-cd-muted { margin: 0; font-size: 12.5px; color: var(--dim); }
.gl-day-act-row {
  width: 100%; display: flex; align-items: center; justify-content: space-between; gap: 10px;
  padding: 10px 12px; margin-bottom: 8px; border: 1px solid var(--rule); border-radius: var(--radius-sm);
  background: var(--subtle); text-align: left; cursor: pointer;
}
.gl-day-act-row:hover { border-color: var(--mid); background: var(--soft); }
.gl-day-act-row strong { display: block; font-size: 13.5px; color: var(--ink); }
.gl-day-act-row small { display: block; font-size: 11.5px; color: var(--mut); }
.gl-day-act-km { font-size: 15px; font-weight: 800; color: var(--a); white-space: nowrap; }
</style>
