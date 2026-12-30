<template>
  <div class="page-stack gl-training-center">
    <div class="gl-tc-top">
      <div class="gl-tc-seg" role="tablist" aria-label="训练中心视图" :style="{ '--seg-i': String(activeTabIndex) }">
        <span class="gl-tc-seg__thumb" aria-hidden="true" />
        <button
          type="button"
          role="tab"
          :aria-selected="activeTab === 'overview'"
          :class="{ 'is-active': activeTab === 'overview' }"
          @click="switchTab('overview')"
        >进度</button>
        <button
          type="button"
          role="tab"
          :aria-selected="activeTab === 'calendar'"
          :class="{ 'is-active': activeTab === 'calendar' }"
          @click="switchTab('calendar')"
        >日历</button>
        <button
          type="button"
          role="tab"
          :aria-selected="activeTab === 'records'"
          :class="{ 'is-active': activeTab === 'records' }"
          @click="switchTab('records')"
        >活动</button>
      </div>

      <nav class="gl-tc-links" aria-label="相关页面">
        <button type="button" class="gl-btn-ghost" @click="router.push('/workouts')">每日课表</button>
        <button type="button" class="gl-btn-ghost" @click="router.push('/dashboard')">更多统计 ›</button>
      </nav>
    </div>

    <Transition :name="tabTransition" mode="out-in">
      <TrainingProgressTab
        v-if="activeTab === 'overview'"
        key="overview"
        :days="days"
        :training="training"
        :activities-summary="activities?.summary ?? null"
        :series="series"
        :srpe-items="srpeItems"
        :native-items="nativeItems"
        :snapshot="snapshot"
        :loading="trainingLoading"
        :series-loading="seriesLoading"
        :load-loading="loadLoading"
        :series-error="seriesError"
        @change-days="changeDays"
        @switch-tab="switchTab"
      />

      <TrainingCalendarTab
        v-else-if="activeTab === 'calendar'"
        key="calendar"
        v-model:month="month"
        v-model:cycle-id="cycleId"
        :calendar="calendar"
        :cycles="cycles"
        :loading="calendarLoading"
        @reload="loadCalendar"
        @edit-log="editLog"
        @open-activity="openActivity"
      />

      <TrainingActivitiesTab
        v-else
        key="records"
        :days="days"
        :range-start="activities?.range_start || ''"
        :range-end="activities?.range_end || ''"
        :items="activities?.items || []"
        :loading="activitiesLoading"
        :error="activitiesError"
        @change-days="changeDays"
        @retry="loadActivities"
        @open-activity="openActivity"
      />
    </Transition>

    <ActivityDetailDrawer
      v-model:open="detailOpen"
      :record-ref="detailRecordRef"
      :activity-ref="detailActivityRef"
    />
  </div>
</template>

<script setup lang="ts">
import { computed, onActivated, onMounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { getTrainingCalendar } from "@/api/trainingCalendar";
import { getActiveTrainingCycle, listTrainingCycles } from "@/api/trainingCycles";
import { getCurrentRunnerState } from "@/api/runnerState";
import {
  getDailyTrainingLoad,
  getMobileActivities,
  getMobileSeries,
  getMobileTraining,
  getNativeTrainingLoad,
  type DailyLoadPoint,
  type MobileActivitiesResponse,
  type MobileActivityItem,
  type MobileSeriesDay,
  type MobileTrainingResponse,
  type NativeLoadPoint,
} from "@/api/mobileTraining";
import type { TrainingCalendarResult, TrainingCycle } from "@/types/models";
import type { RunnerStateSnapshot } from "@/types/runnerState";
import TrainingProgressTab from "@/components/training/TrainingProgressTab.vue";
import TrainingCalendarTab from "@/components/training/TrainingCalendarTab.vue";
import TrainingActivitiesTab from "@/components/training/TrainingActivitiesTab.vue";
import ActivityDetailDrawer from "@/components/training/ActivityDetailDrawer.vue";

type TrainingTab = "overview" | "calendar" | "records";
const TAB_ORDER: TrainingTab[] = ["overview", "calendar", "records"];

const route = useRoute();
const router = useRouter();

function parseTab(raw: unknown): TrainingTab {
  if (raw === "calendar" || raw === "records" || raw === "overview") return raw;
  return "overview";
}

const activeTab = ref<TrainingTab>(parseTab(route?.query?.tab));
const activeTabIndex = computed(() => Math.max(0, TAB_ORDER.indexOf(activeTab.value)));
const tabTransition = ref<"gl-tab-pane-left" | "gl-tab-pane-right">("gl-tab-pane-right");
const days = ref(7);

const training = ref<MobileTrainingResponse | null>(null);
const trainingLoading = ref(false);
const series = ref<MobileSeriesDay[]>([]);
const seriesLoading = ref(false);
const seriesError = ref("");
const srpeItems = ref<DailyLoadPoint[]>([]);
const nativeItems = ref<NativeLoadPoint[]>([]);
const loadLoading = ref(false);
const snapshot = ref<RunnerStateSnapshot | null>(null);

const activities = ref<MobileActivitiesResponse | null>(null);
const activitiesLoading = ref(false);
const activitiesError = ref("");

const now = new Date();
const linkedMonth = route?.query?.month;
const linkedCycle = Number(route?.query?.cycle_id);
const month = ref(typeof linkedMonth === "string" && /^\d{4}-(0[1-9]|1[0-2])$/.test(linkedMonth)
  ? linkedMonth : `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}`);
const cycleId = ref<number | null>(Number.isSafeInteger(linkedCycle) && linkedCycle > 0 ? linkedCycle : null);
const cycles = ref<TrainingCycle[]>([]);
const calendar = ref<TrainingCalendarResult | null>(null);
const calendarLoading = ref(false);

const detailOpen = ref(false);
const detailRecordRef = ref<string | null>(null);
const detailActivityRef = ref<string | null>(null);

let progressSeq = 0;
let activitiesSeq = 0;
let calendarSeq = 0;

function dateOffset(baseIso: string, deltaDays: number): string {
  const [y, m, d] = baseIso.split("-").map(Number);
  const dt = new Date(Date.UTC(y, m - 1, d + deltaDays));
  return dt.toISOString().slice(0, 10);
}

function switchTab(next: TrainingTab) {
  if (next !== activeTab.value) {
    tabTransition.value =
      TAB_ORDER.indexOf(next) >= TAB_ORDER.indexOf(activeTab.value)
        ? "gl-tab-pane-right"
        : "gl-tab-pane-left";
  }
  activeTab.value = next;
  if (router?.replace) {
    void router.replace({ query: { ...(route?.query || {}), tab: next } });
  }
  if (next === "calendar" && !calendar.value) void loadCalendar();
  if (next === "records" && !activities.value) void loadActivities();
}

function changeDays(next: number) {
  if (days.value === next) return;
  days.value = next;
  void loadProgress();
  void loadActivities();
}

async function loadProgress() {
  const seq = ++progressSeq;
  trainingLoading.value = true;
  seriesLoading.value = true;
  loadLoading.value = true;
  seriesError.value = "";
  try {
    const res = await getMobileTraining({ days: days.value, limit: 20 });
    if (seq !== progressSeq) return;
    training.value = res;
    const end = res.as_of;
    const start = dateOffset(end, 1 - days.value);

    const [serRes, loadRes, nativeRes] = await Promise.allSettled([
      getMobileSeries({ start_date: start, end_date: end }),
      getDailyTrainingLoad({ start_date: start, end_date: end }),
      getNativeTrainingLoad({ days: days.value, as_of_date: end }),
    ]);
    if (seq !== progressSeq) return;

    if (serRes.status === "fulfilled") {
      series.value = serRes.value.items;
    } else {
      if (!series.value.length) series.value = [];
      seriesError.value = "跑量序列读取失败，请稍后重试。";
    }
    srpeItems.value = loadRes.status === "fulfilled" ? loadRes.value.items || [] : srpeItems.value;
    nativeItems.value =
      nativeRes.status === "fulfilled" && Array.isArray(nativeRes.value.items)
        ? nativeRes.value.items
        : nativeItems.value;
  } catch {
    if (seq !== progressSeq) return;
    if (!training.value) series.value = [];
    seriesError.value = "训练进度数据暂不可用。";
  } finally {
    if (seq === progressSeq) {
      trainingLoading.value = false;
      seriesLoading.value = false;
      loadLoading.value = false;
    }
  }

  try {
    const st = await getCurrentRunnerState();
    if (seq === progressSeq) snapshot.value = st.snapshot;
  } catch {
    if (seq === progressSeq && !snapshot.value) snapshot.value = null;
  }
}

async function loadActivities() {
  const seq = ++activitiesSeq;
  activitiesLoading.value = true;
  activitiesError.value = "";
  try {
    const res = await getMobileActivities({ days: days.value, limit: 100 });
    if (seq !== activitiesSeq) return;
    activities.value = res;
  } catch {
    if (seq !== activitiesSeq) return;
    activitiesError.value = "活动列表读取失败，请稍后重试。";
  } finally {
    if (seq === activitiesSeq) activitiesLoading.value = false;
  }
}

async function loadCalendar() {
  const seq = ++calendarSeq;
  calendarLoading.value = true;
  try {
    const res = await getTrainingCalendar({ month: month.value, cycle_id: cycleId.value });
    if (seq === calendarSeq) calendar.value = res;
  } finally {
    if (seq === calendarSeq) calendarLoading.value = false;
  }
}

function editLog(workoutId: number) {
  void router.push(`/workouts/${workoutId}/log`);
}

function openActivity(item: MobileActivityItem) {
  detailRecordRef.value = item.record_ref;
  detailActivityRef.value = item.activity_ref;
  detailOpen.value = true;
}

function applyLinkedCalendarQuery(): boolean {
  let changed = false;
  const linkedMonth = route?.query?.month;
  if (typeof linkedMonth === "string" && /^\d{4}-(0[1-9]|1[0-2])$/.test(linkedMonth) && month.value !== linkedMonth) {
    month.value = linkedMonth;
    changed = true;
  }
  const linkedCycle = Number(route?.query?.cycle_id);
  if (Number.isSafeInteger(linkedCycle) && linkedCycle > 0 && cycleId.value !== linkedCycle) {
    cycleId.value = linkedCycle;
    changed = true;
  }
  return changed;
}

async function refreshCyclesAndCalendar() {
  try {
    const [active, list] = await Promise.all([getActiveTrainingCycle(), listTrainingCycles()]);
    cycles.value = list || [];
    if (active && cycleId.value == null) cycleId.value = active.id;
  } catch {
    /* Optional cycle list */
  }
  if (activeTab.value === "calendar") void loadCalendar();
}

watch(
  () => route?.query?.tab,
  (val) => {
    const parsed = parseTab(val);
    if (parsed !== activeTab.value) {
      tabTransition.value =
        TAB_ORDER.indexOf(parsed) >= TAB_ORDER.indexOf(activeTab.value)
          ? "gl-tab-pane-right"
          : "gl-tab-pane-left";
      activeTab.value = parsed;
    }
  },
);

watch(
  [() => route?.query?.cycle_id, () => route?.query?.month],
  () => {
    if (applyLinkedCalendarQuery()) {
      void refreshCyclesAndCalendar();
    }
  },
);

onMounted(async () => {
  void loadProgress();
  void loadActivities();
  await refreshCyclesAndCalendar();
});

onActivated(() => {
  const hasLinkedQuery = route?.query?.cycle_id != null || route?.query?.month != null;
  if (applyLinkedCalendarQuery() || hasLinkedQuery || activeTab.value === "calendar") {
    void refreshCyclesAndCalendar();
  }
});
</script>

<style scoped>
.gl-training-center {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.gl-tc-top {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.gl-tc-seg {
  position: relative;
  display: inline-grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  padding: 4px;
  border-radius: 14px;
  background: var(--wash);
  border: 1px solid var(--rule);
  --seg-i: 0;
}

.gl-tc-seg__thumb {
  position: absolute;
  top: 4px;
  bottom: 4px;
  left: 4px;
  width: calc((100% - 8px) / 3);
  border-radius: 10px;
  background: var(--paper);
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.08);
  transform: translateX(calc(var(--seg-i, 0) * 100%));
  transition: transform var(--dur-base) var(--curve), background-color var(--dur-theme) var(--curve);
  pointer-events: none;
  z-index: 0;
}

.gl-tc-seg button {
  position: relative;
  z-index: 1;
  min-width: 82px;
  height: 34px;
  padding: 0 18px;
  border: 0;
  border-radius: 10px;
  background: transparent;
  font-size: 13.5px;
  font-weight: 560;
  color: var(--mut);
  cursor: pointer;
  transition: color var(--dur-fast) ease, transform var(--dur-micro) var(--curve);
}

.gl-tc-seg button:active {
  opacity: 0.86;
}

.gl-tc-seg button.is-active {
  color: var(--ink);
  font-weight: 700;
}

@media (max-width: 639px) {
  .gl-tc-seg { width: 100%; }
  .gl-tc-seg button { min-width: 0; }
}

.gl-tc-links {
  display: flex;
  align-items: center;
  gap: 6px;
}
</style>
