<template>
  <section class="plan-preview-workspace gl-content-fade" aria-label="课表预览工作区">
    <!-- Top Overview Card -->
    <header class="preview-hero panel gl-glass--frosted">
      <div class="preview-hero__top">
        <div class="preview-hero__title-group">
          <div class="preview-hero__badges">
            <span class="preview-status-badge" :class="`is-${draft.status}`">
              {{ statusText }}
            </span>
            <span v-if="intensityStyleLabel" class="preview-meta-pill">
              {{ intensityStyleLabel }}风格
            </span>
            <span
              v-for="phase in schedule.summary.phases"
              :key="phase"
              class="preview-phase-pill"
            >
              {{ phase }}
            </span>
          </div>
          <h2 class="preview-hero__title">{{ draft.title }}</h2>
          <p v-if="draft.summary" class="preview-hero__summary">{{ draft.summary }}</p>
        </div>

        <div class="preview-hero__actions">
          <el-button
            type="primary"
            size="large"
            :disabled="draft.status !== 'draft' || draft.is_current_version === false || applying"
            :loading="applying"
            @click="$emit('apply', draft.id, true)"
          >
            保存并启用
          </el-button>
          <el-button
            size="large"
            :disabled="generating"
            @click="$emit('back-to-edit')"
          >
            返回修改
          </el-button>
          <el-dropdown trigger="click" @command="onMoreCommand">
            <el-button size="large" class="preview-more-btn">
              更多
              <el-icon class="el-icon--right"><MoreFilled /></el-icon>
            </el-button>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item
                  command="save_only"
                  :disabled="draft.status !== 'draft' || draft.is_current_version === false || applying"
                >
                  仅保存，暂不启用
                </el-dropdown-item>
                <el-dropdown-item command="regenerate" :disabled="generating">
                  重新生成
                </el-dropdown-item>
                <el-dropdown-item
                  v-for="item in exportOptions"
                  :key="item.value"
                  :command="`export:${item.value}`"
                  :divided="item.value === exportOptions[0]?.value"
                >
                  导出：{{ item.label }}
                </el-dropdown-item>
                <el-dropdown-item
                  command="reject"
                  divided
                  class="is-danger-item"
                  :disabled="draft.status !== 'draft' || draft.is_current_version === false"
                >
                  拒绝草稿
                </el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
        </div>
      </div>

      <!-- Summary KPI Strip -->
      <div class="preview-kpi-grid">
        <div class="preview-kpi-item">
          <span class="preview-kpi-label">目标</span>
          <strong class="preview-kpi-value">
            {{ draft.target_race_name || draft.goal || "规律训练" }}
            <em v-if="draft.target_result" class="preview-kpi-sub">{{ draft.target_result }}</em>
          </strong>
        </div>
        <div class="preview-kpi-item">
          <span class="preview-kpi-label">计划周期</span>
          <strong class="preview-kpi-value">
            {{ schedule.summary.startDate || draft.start_date || "—" }} 至 {{ schedule.summary.endDate || draft.end_date || "—" }}
          </strong>
          <span class="preview-kpi-meta">
            共 {{ schedule.summary.totalDays }} 天 · {{ schedule.summary.totalNaturalWeeks }} 个自然周
          </span>
        </div>
        <div class="preview-kpi-item">
          <span class="preview-kpi-label">总计划跑量</span>
          <strong class="preview-kpi-value is-accent">
            {{ formatPlanKm(schedule.summary.totalDistanceKm, { estimated: schedule.summary.hasEstimatedDistance, digits: 1 }) }}
          </strong>
          <span v-if="schedule.summary.avgWeeklyDistanceKm != null" class="preview-kpi-meta">
            完整周均约 {{ formatPlanKm(schedule.summary.avgWeeklyDistanceKm, { digits: 1 }) }}
          </span>
        </div>
        <div class="preview-kpi-item">
          <span class="preview-kpi-label">训练结构</span>
          <strong class="preview-kpi-value">
            {{ schedule.summary.totalTrainingDays }} 天 / {{ schedule.summary.totalTrainingSessions }} 次
          </strong>
          <span class="preview-kpi-meta">
            关键课 {{ schedule.summary.totalKeyWorkouts }} 次 · 休息 {{ schedule.summary.totalRestDays }} 天
          </span>
        </div>
      </div>

      <p class="preview-export-note">
        Garmin / 高驰参考 CSV 仅用于手动录入或二次转换，不会直连设备账号。
      </p>
    </header>

    <!-- Always-Visible Risks & Knowledge Notices -->
    <div v-if="hasVisibleNotices" class="preview-notices">
      <el-alert
        v-if="draft.knowledge_retrieval_status === 'UNAVAILABLE' || draft.knowledge_retrieval_status === 'EMPTY'"
        type="info"
        :closable="false"
        show-icon
        :title="draft.knowledge_retrieval_status === 'UNAVAILABLE'
          ? '训练知识暂时不可用，本次草稿仍按计划规则生成。'
          : '本次检索未找到适用的训练知识，草稿仍按计划规则生成。'"
      />
      <el-alert
        v-if="draft.prescription_validation?.status === 'PARTIAL_UNSTRUCTURED'"
        type="info"
        :closable="false"
        show-icon
        title="部分训练仅为文字处方，结构化分段与距离统计尚待人工核对。"
      />
      <el-alert
        v-if="draft.risk_notes?.length"
        type="warning"
        :closable="false"
        show-icon
        :title="draft.risk_notes.join('；')"
      />
    </div>

    <!-- Collapsible Technical Basis & Prescription Validation -->
    <div v-if="hasTechnicalDetails" class="preview-collapsible-meta">
      <details v-if="draft.plan_context" class="meta-details panel">
        <summary class="meta-details__summary">本次生成依据与约束</summary>
        <div class="meta-details__body">
          <p>生成时快照：{{ draft.plan_context.as_of_date }}，不是最新恢复结论。</p>
          <template v-if="draft.plan_context.hard_constraints">
            <p>
              每周最多 {{ draft.plan_context.hard_constraints.available_training_days_per_week }} 天；
              固定休息日：{{ draft.plan_context.hard_constraints.fixed_rest_days.join("、") || "未指定" }}；
              双跑：{{ draft.plan_context.hard_constraints.can_double_run ? "允许" : "不允许" }}。
            </p>
            <p>
              每日时间上限：{{ formatDailyAvailableMinutes(draft.plan_context.hard_constraints.daily_available_minutes) }}；
              禁用课型：{{ draft.plan_context.hard_constraints.excluded_workout_types.join("、") || "未指定" }}。
            </p>
          </template>
          <p v-for="issue in draft.plan_context.feasibility" :key="issue.code" class="meta-details__issue">
            {{ issue.message }}
          </p>
        </div>
      </details>

      <details v-if="draft.prescription_validation" class="meta-details panel">
        <summary class="meta-details__summary">
          训练处方校验
          <span class="meta-details__chip" :class="draft.prescription_validation.status === 'STRUCTURED_CHECKED' ? 'is-ok' : 'is-warn'">
            {{ draft.prescription_validation.status === "STRUCTURED_CHECKED" ? "已校验结构化分段" : "部分待核对" }}
          </span>
        </summary>
        <div class="meta-details__body">
          <p>
            {{ draft.prescription_validation.status === "STRUCTURED_CHECKED"
              ? "已校验结构化分段和数值，强度为计划区间。"
              : "部分训练只有文字处方，分段和强度分布尚无法完整核对。" }}
          </p>
          <p v-for="(week, index) in draft.prescription_validation.weeks" :key="index">
            {{ week.block_name || "第 " + (index + 1) + " 周" }} ·
            {{ formatPlanKm(week.planned_distance_km, {
              estimated: week.distance_kind === "ESTIMATED",
            }) }}
            <template v-if="week.distance_kind === 'ESTIMATED' && week.distance_bounds_km?.length === 2">
              （区间 {{ formatPlanKm(week.distance_bounds_km[0]) }}–{{ formatPlanKm(week.distance_bounds_km[1]) }}）
            </template>
            <template v-else-if="week.distance_kind === 'UNKNOWN' && week.planned_distance_km != null">
              （分段待核对）
            </template>
            · {{ week.training_days }} 天 / {{ week.training_sessions }} 次 ·
            质量课分段 {{ week.planned_quality_distance_km === null ? "待核对" : formatPlanKm(week.planned_quality_distance_km) }}
          </p>
        </div>
      </details>

      <details v-if="draft.knowledge_references?.length" class="meta-details panel">
        <summary class="meta-details__summary">
          训练知识参考依据（{{ draft.knowledge_references.length }} 条）
        </summary>
        <div class="meta-details__body">
          <div v-for="(ref, idx) in draft.knowledge_references" :key="idx" class="knowledge-ref-item">
            <strong>{{ ref.title || ref.source_title || `参考 ${idx + 1}` }}</strong>
            <span v-if="ref.source_title" class="muted"> · {{ ref.source_title }}</span>
            <span v-if="ref.knowledge_version" class="muted"> · v{{ ref.knowledge_version }}</span>
            <span v-if="ref.evidence_level" class="muted"> · {{ ref.evidence_level }}</span>
          </div>
        </div>
      </details>
    </div>

    <!-- Week Toolbar & Quick Jump -->
    <div v-if="schedule.weeks.length" class="week-toolbar panel gl-glass--frosted">
      <div class="week-toolbar__nav" role="tablist" aria-label="周次快速定位">
        <button
          v-for="week in schedule.weeks"
          :key="week.weekNumber"
          type="button"
          class="week-jump-pill"
          :class="{
            'is-open': expandedWeeks.has(week.weekNumber),
            'is-partial': week.isPartialWeek,
          }"
          @click="jumpToWeek(week.weekNumber)"
        >
          <span>{{ week.weekLabel }}</span>
          <em v-if="week.isPartialWeek">短周</em>
          <small>{{ formatPlanKm(week.plannedDistanceKm, { emptyText: "—" }) }}</small>
        </button>
      </div>
      <div class="week-toolbar__actions">
        <el-button size="small" @click="expandAllWeeks">展开全部</el-button>
        <el-button size="small" @click="collapseAllWeeks">折叠全部</el-button>
      </div>
    </div>

    <!-- Unified Natural-Week Cards (Identical component for ALL weeks) -->
    <div v-if="schedule.weeks.length" class="natural-weeks-list">
      <article
        v-for="week in schedule.weeks"
        :id="`plan-week-${week.weekNumber}`"
        :key="week.weekNumber"
        class="week-card panel"
        :class="{ 'is-open': expandedWeeks.has(week.weekNumber) }"
      >
        <button
          type="button"
          class="week-card__header"
          :aria-expanded="expandedWeeks.has(week.weekNumber)"
          @click="toggleWeek(week.weekNumber)"
        >
          <div class="week-card__headline">
            <div class="week-card__title-row">
              <strong class="week-card__num">{{ week.weekLabel }}</strong>
              <span
                v-for="phase in week.phaseNames"
                :key="phase"
                class="week-phase-chip"
              >
                {{ phase }}
              </span>
              <span v-if="week.isPartialWeek" class="week-partial-chip">
                {{ partialWeekLabel(week.partialReason) }}（{{ week.coveredDaysCount }} 天）
              </span>
              <span v-if="week.isCrossYear" class="week-tag-chip">跨年</span>
              <span v-else-if="week.isCrossMonth" class="week-tag-chip">跨月</span>
            </div>
            <div class="week-card__dates">
              <span>自然周：{{ week.calendarRangeLabel }}</span>
              <span class="week-card__sep">·</span>
              <span>实际覆盖：{{ week.coverageRangeLabel }}（{{ week.coveredDaysCount }} 天）</span>
            </div>
          </div>

          <div class="week-card__stats">
            <div class="week-stat-main">
              <strong>{{ formatPlanKm(week.plannedDistanceKm, { estimated: week.hasEstimatedDistance }) }}</strong>
              <span>周计划跑量</span>
            </div>
            <div class="week-stat-sub">
              <span>关键课 <b>{{ week.keyWorkoutCount }}</b> 次</span>
              <span>休息 <b>{{ week.restDayCount }}</b> 天</span>
              <span v-if="week.trainingSessionCount > week.trainingDayCount" class="week-double-note">
                {{ week.trainingDayCount }} 天 / {{ week.trainingSessionCount }} 练
              </span>
            </div>
            <span class="week-card__caret" :class="{ 'is-open': expandedWeeks.has(week.weekNumber) }" aria-hidden="true">⌄</span>
          </div>
        </button>

        <div class="gl-accordion-body" :class="{ 'is-open': expandedWeeks.has(week.weekNumber) }">
          <div class="gl-accordion-inner">
            <div class="week-days-grid">
              <div
                v-for="slot in week.days"
                :key="slot.date"
                class="day-slot"
                :class="`is-${slot.dayKind}`"
              >
                <!-- Out-of-range slot: explicitly marked, NO fake rest or workout -->
                <div v-if="slot.dayKind === 'out_of_range'" class="day-row is-out-of-range">
                  <div class="day-row__date">
                    <span class="day-row__weekday">{{ slot.weekday }}</span>
                    <span class="day-row__iso">{{ slot.date }}</span>
                  </div>
                  <div class="day-row__body">
                    <span class="out-of-range-pill">不在计划范围内</span>
                    <span class="muted">计划起止范围之外，未安排训练或休息日。</span>
                  </div>
                  <div class="day-row__distance">—</div>
                </div>

                <!-- In-range rest day (explicit Rest or no workout assigned) -->
                <div v-else-if="slot.dayKind === 'rest'" class="day-row is-rest">
                  <div class="day-row__date">
                    <span class="day-row__weekday">{{ slot.weekday }}</span>
                    <span class="day-row__iso">{{ slot.date }}</span>
                  </div>
                  <div class="day-row__body">
                    <div class="day-row__summary-head">
                      <span class="type-pill is-rest">休息日</span>
                      <span class="day-row__content">
                        {{ slot.workouts[0]?.planned_content || "安排休息" }}
                      </span>
                    </div>
                    <p v-if="slot.workouts[0]?.focus_note" class="day-row__tip">
                      {{ slot.workouts[0].focus_note }}
                    </p>
                  </div>
                  <div class="day-row__distance">0 km</div>
                </div>

                <!-- In-range training day (single or double run; sessions strictly separated) -->
                <template v-else>
                  <div
                    v-for="(workout, sIdx) in getNonRestWorkouts(slot)"
                    :key="sessionKey(slot.date, workout, sIdx)"
                    class="day-session-wrap"
                    :class="{ 'is-double-item': slot.nonRestCount >= 2 }"
                  >
                    <div class="day-row is-training" :class="{ 'is-expanded': expandedSessions.has(sessionKey(slot.date, workout, sIdx)) }">
                      <div class="day-row__date">
                        <template v-if="sIdx === 0">
                          <span class="day-row__weekday">{{ slot.weekday }}</span>
                          <span class="day-row__iso">{{ slot.date }}</span>
                        </template>
                        <template v-else>
                          <span class="day-row__weekday is-cont">{{ slot.weekday }}</span>
                          <span class="day-row__iso is-cont">同日续练</span>
                        </template>
                      </div>

                      <div class="day-row__body">
                        <div class="day-row__summary-head">
                          <span v-if="slot.nonRestCount >= 2" class="session-index-pill">
                            第 {{ sIdx + 1 }} 练
                          </span>
                          <span
                            class="type-pill"
                            :style="typePillStyle(workout)"
                          >
                            {{ typeMeta(workout).label }}
                          </span>
                          <span class="day-row__content">
                            {{ workoutDetails(workout).summaryLine }}
                          </span>
                        </div>
                        <div class="day-row__meta-line">
                          <span v-if="workoutDetails(workout).paceAndIntensity.length" class="pace-chip">
                            {{ workoutDetails(workout).paceAndIntensity.join(" · ") }}
                          </span>
                          <span v-if="workoutDetails(workout).purposeAndTips" class="day-row__tip-inline">
                            {{ workoutDetails(workout).purposeAndTips }}
                          </span>
                        </div>
                      </div>

                      <div class="day-row__side">
                        <div class="day-row__distance">
                          {{ formatPlanKm(workout.planned_distance_km, {
                            estimated: workout.prescription_totals?.distance_m?.kind === "ESTIMATED",
                          }) }}
                        </div>
                        <button
                          type="button"
                          class="day-expand-btn"
                          :aria-expanded="expandedSessions.has(sessionKey(slot.date, workout, sIdx))"
                          @click="toggleSession(sessionKey(slot.date, workout, sIdx))"
                        >
                          {{ expandedSessions.has(sessionKey(slot.date, workout, sIdx)) ? "收起详情" : "展开详情" }}
                        </button>
                      </div>
                    </div>

                    <!-- Expanded Single-Day Structured Detail -->
                    <div
                      class="gl-accordion-body"
                      :class="{ 'is-open': expandedSessions.has(sessionKey(slot.date, workout, sIdx)) }"
                    >
                      <div class="gl-accordion-inner">
                        <div class="session-detail-panel">
                          <template v-if="workoutDetails(workout).hasStructured">
                            <div class="detail-grid">
                              <div class="detail-block">
                                <span class="detail-block__label">热身</span>
                                <p v-if="workoutDetails(workout).warmup.length" class="detail-block__val">
                                  {{ workoutDetails(workout).warmup.join("；") }}
                                </p>
                                <p v-else class="detail-block__empty">未单独拆分</p>
                              </div>
                              <div class="detail-block">
                                <span class="detail-block__label">主课</span>
                                <p v-if="workoutDetails(workout).main.length" class="detail-block__val">
                                  {{ workoutDetails(workout).main.join("；") }}
                                </p>
                                <p v-else class="detail-block__empty">—</p>
                              </div>
                              <div v-if="workoutDetails(workout).intervals.length" class="detail-block is-highlight">
                                <span class="detail-block__label">间歇组数与距离</span>
                                <ul class="detail-list">
                                  <li v-for="(itv, iIdx) in workoutDetails(workout).intervals" :key="iIdx">
                                    {{ itv.label }}
                                  </li>
                                </ul>
                              </div>
                              <div class="detail-block">
                                <span class="detail-block__label">组间恢复</span>
                                <p v-if="workoutDetails(workout).recovery.length" class="detail-block__val">
                                  {{ workoutDetails(workout).recovery.join("；") }}
                                </p>
                                <p v-else class="detail-block__empty">无组间恢复段</p>
                              </div>
                              <div class="detail-block">
                                <span class="detail-block__label">冷身</span>
                                <p v-if="workoutDetails(workout).cooldown.length" class="detail-block__val">
                                  {{ workoutDetails(workout).cooldown.join("；") }}
                                </p>
                                <p v-else class="detail-block__empty">未单独拆分</p>
                              </div>
                              <div class="detail-block">
                                <span class="detail-block__label">配速 / 强度要求</span>
                                <p v-if="workoutDetails(workout).paceAndIntensity.length" class="detail-block__val">
                                  {{ workoutDetails(workout).paceAndIntensity.join(" · ") }}
                                </p>
                                <p v-else class="detail-block__empty">按体感控制（未下达数值配速）</p>
                              </div>
                            </div>
                          </template>
                          <template v-else>
                            <div class="detail-block">
                              <span class="detail-block__label">训练内容（文字处方）</span>
                              <p class="detail-block__val detail-preserve-lines">{{ workout.planned_content }}</p>
                            </div>
                            <div v-if="workoutDetails(workout).paceAndIntensity.length" class="detail-block">
                              <span class="detail-block__label">配速 / 强度要求</span>
                              <p class="detail-block__val">{{ workoutDetails(workout).paceAndIntensity.join(" · ") }}</p>
                            </div>
                          </template>

                          <div v-if="workoutDetails(workout).description" class="detail-block detail-full-row">
                            <span class="detail-block__label">课表说明</span>
                            <p class="detail-block__val">{{ workoutDetails(workout).description }}</p>
                          </div>
                          <div class="detail-block detail-full-row">
                            <span class="detail-block__label">训练目的及执行提示</span>
                            <p class="detail-block__val detail-preserve-lines">
                              {{ workoutDetails(workout).purposeAndTips || "暂无补充说明。" }}
                            </p>
                          </div>
                        </div>
                      </div>
                    </div>
                  </div>
                </template>
              </div>
            </div>
          </div>
        </div>
      </article>
    </div>

    <el-empty v-else description="当前草稿暂无可展示的训练课表" />
  </section>
</template>

<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { MoreFilled } from "@element-plus/icons-vue";
import {
  extractStructuredWorkoutDetails,
  formatPlanKm,
  groupPlanByNaturalWeeks,
  isRestWorkout,
  type NaturalWeekDaySlot,
  type StructuredWorkoutDetails,
} from "@gaitlogic/shared";
import type { AIPlanDraft, AIPlanDraftWorkout, AIPlanExportFormat } from "@/types/models";
import { statusLabel } from "@/utils/statusLabels";
import { getTrainingTypeMeta, TRAINING_TYPE_HEX } from "@/utils/trainingTypeStyle";

const props = defineProps<{
  draft: AIPlanDraft;
  intensityStyleLabel?: string;
  applying?: boolean;
  generating?: boolean;
  exportOptions: Array<{ label: string; value: AIPlanExportFormat; extension: string }>;
}>();

const emit = defineEmits<{
  (e: "apply", id: number, activate: boolean): void;
  (e: "back-to-edit"): void;
  (e: "regenerate"): void;
  (e: "reject", id: number): void;
  (e: "export", format: string): void;
}>();

const schedule = computed(() =>
  groupPlanByNaturalWeeks<AIPlanDraftWorkout>(
    props.draft.workouts || [],
    props.draft.start_date,
    props.draft.end_date,
  ),
);

const expandedWeeks = ref<Set<number>>(new Set([1]));
const expandedSessions = ref<Set<string>>(new Set());

watch(
  () => props.draft.id,
  () => {
    expandedWeeks.value = new Set(schedule.value.weeks.length ? [schedule.value.weeks[0].weekNumber] : []);
    expandedSessions.value = new Set();
  },
  { immediate: true },
);

const statusText = computed(() => statusLabel(props.draft.status));
const hasVisibleNotices = computed(
  () =>
    props.draft.knowledge_retrieval_status === "UNAVAILABLE" ||
    props.draft.knowledge_retrieval_status === "EMPTY" ||
    props.draft.prescription_validation?.status === "PARTIAL_UNSTRUCTURED" ||
    Boolean(props.draft.risk_notes?.length),
);
const hasTechnicalDetails = computed(
  () =>
    Boolean(props.draft.plan_context) ||
    Boolean(props.draft.prescription_validation) ||
    Boolean(props.draft.knowledge_references?.length),
);

const detailsCache = computed(() => {
  const map = new Map<string, StructuredWorkoutDetails>();
  for (const w of props.draft.workouts || []) {
    const k = `${w.workout_date}:${w.sort_order}:${w.planned_content}`;
    map.set(k, extractStructuredWorkoutDetails(w));
  }
  return map;
});

function workoutDetails(w: AIPlanDraftWorkout): StructuredWorkoutDetails {
  const k = `${w.workout_date}:${w.sort_order}:${w.planned_content}`;
  return detailsCache.value.get(k) || extractStructuredWorkoutDetails(w);
}

function getNonRestWorkouts(slot: NaturalWeekDaySlot<AIPlanDraftWorkout>): AIPlanDraftWorkout[] {
  return slot.workouts.filter((w) => !isRestWorkout(w));
}

function sessionKey(dateIso: string, workout: AIPlanDraftWorkout, idx: number): string {
  return `${dateIso}:${workout.sort_order ?? idx}:${idx}`;
}

function toggleWeek(weekNumber: number) {
  const next = new Set(expandedWeeks.value);
  if (next.has(weekNumber)) next.delete(weekNumber);
  else next.add(weekNumber);
  expandedWeeks.value = next;
}

function expandAllWeeks() {
  expandedWeeks.value = new Set(schedule.value.weeks.map((w) => w.weekNumber));
}

function collapseAllWeeks() {
  expandedWeeks.value = new Set();
}

function jumpToWeek(weekNumber: number) {
  if (!expandedWeeks.value.has(weekNumber)) {
    const next = new Set(expandedWeeks.value);
    next.add(weekNumber);
    expandedWeeks.value = next;
  }
  window.setTimeout(() => {
    const el = document.getElementById(`plan-week-${weekNumber}`);
    el?.scrollIntoView({ behavior: "smooth", block: "start" });
  }, 60);
}

function toggleSession(key: string) {
  const next = new Set(expandedSessions.value);
  if (next.has(key)) next.delete(key);
  else next.add(key);
  expandedSessions.value = next;
}

function partialWeekLabel(reason: "start" | "end" | "both" | null): string {
  if (reason === "start") return "非完整首周";
  if (reason === "end") return "非完整尾周";
  if (reason === "both") return "非完整周";
  return "";
}

function typeMeta(workout: AIPlanDraftWorkout) {
  const raw = (workout.main_type_raw || "").trim().toUpperCase();
  if (raw === "T1") return { label: "阈值 T1", hex: "#f59e0b" };
  if (raw === "T2") return { label: "阈值 T2", hex: "#f97316" };
  if (raw === "M") return { label: "马配 M", hex: "#3b82db" };
  if (raw === "I") return { label: "间歇 I", hex: "#e11d48" };
  if (raw === "R") return { label: "重复 R", hex: "#8b5cf6" };
  if (raw === "LSD") return { label: "长距离", hex: "#2563eb" };
  if (raw === "REC") return { label: "恢复跑", hex: "#0284c7" };
  if (raw === "E") return { label: "轻松跑", hex: "#059669" };
  if (raw === "MIXED") return { label: "混合课", hex: "#0d9488" };
  const meta = getTrainingTypeMeta(workout.main_type_normalized || workout.main_type_raw);
  return { label: meta.label, hex: TRAINING_TYPE_HEX[workout.main_type_normalized] || "#64748b" };
}

function typePillStyle(workout: AIPlanDraftWorkout) {
  const { hex } = typeMeta(workout);
  return {
    color: hex,
    backgroundColor: `color-mix(in srgb, ${hex} 12%, transparent)`,
    borderColor: `color-mix(in srgb, ${hex} 28%, transparent)`,
  };
}

function formatDailyAvailableMinutes(map?: Record<string, number> | null): string {
  if (!map) return "未限制";
  const entries = Object.entries(map).filter(([, v]) => typeof v === "number");
  if (!entries.length) return "未限制";
  return entries.map(([day, val]) => `${day} ${val} 分钟`).join("、");
}

function onMoreCommand(command: string) {
  if (command === "save_only") emit("apply", props.draft.id, false);
  else if (command === "regenerate") emit("regenerate");
  else if (command === "reject") emit("reject", props.draft.id);
  else if (command.startsWith("export:")) emit("export", command.slice("export:".length));
}
</script>

<style scoped>
.plan-preview-workspace {
  display: flex;
  flex-direction: column;
  gap: 16px;
  width: 100%;
  min-width: 0;
}

.preview-hero {
  padding: 22px 24px;
  border-radius: var(--radius-md);
}

.preview-hero__top {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 20px;
  flex-wrap: wrap;
}

.preview-hero__title-group {
  flex: 1 1 360px;
  min-width: 0;
}

.preview-hero__badges {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  margin-bottom: 10px;
}

.preview-status-badge,
.preview-meta-pill,
.preview-phase-pill {
  display: inline-flex;
  align-items: center;
  padding: 2px 10px;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 600;
}

.preview-status-badge.is-draft {
  background: var(--soft);
  color: var(--a);
  border: 1px solid color-mix(in srgb, var(--vivid) 28%, transparent);
}
.preview-status-badge.is-accepted {
  background: var(--ok-bg);
  color: var(--ok);
}
.preview-status-badge.is-rejected {
  background: var(--wash);
  color: var(--mut);
}
.preview-meta-pill {
  background: var(--wash);
  color: var(--mut);
}
.preview-phase-pill {
  background: var(--info-bg);
  color: var(--info);
}

.preview-hero__title {
  margin: 0;
  font-size: 22px;
  font-weight: 720;
  color: var(--ink);
  line-height: 1.3;
  letter-spacing: -0.02em;
}

.preview-hero__summary {
  margin: 8px 0 0;
  color: var(--mut);
  font-size: 13.5px;
  line-height: 1.6;
}

.preview-hero__actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
  flex-shrink: 0;
}
.preview-hero__actions .el-button {
  margin-left: 0;
}

.preview-kpi-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
  margin-top: 18px;
}

.preview-kpi-item {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 12px 14px;
  border-radius: var(--radius-sm);
  border: 1px solid var(--edge);
  background: var(--subtle);
  min-width: 0;
}

.preview-kpi-label {
  font-size: 12px;
  color: var(--mut);
}

.preview-kpi-value {
  font-size: 16px;
  font-weight: 700;
  color: var(--ink);
  font-variant-numeric: tabular-nums;
  line-height: 1.35;
}
.preview-kpi-value.is-accent {
  color: var(--a);
  font-size: 19px;
}
.preview-kpi-sub {
  font-style: normal;
  font-weight: 600;
  color: var(--a);
  margin-left: 6px;
}
.preview-kpi-meta {
  font-size: 12px;
  color: var(--mut);
  font-variant-numeric: tabular-nums;
}

.preview-export-note {
  margin: 12px 0 0;
  font-size: 12px;
  color: var(--mut);
  text-align: right;
}

.preview-notices {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.preview-collapsible-meta {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.meta-details {
  padding: 12px 16px;
  border-radius: var(--radius-sm);
}

.meta-details__summary {
  display: flex;
  align-items: center;
  gap: 8px;
  cursor: pointer;
  font-size: 13.5px;
  font-weight: 620;
  color: var(--ink);
  user-select: none;
  list-style: none;
}
.meta-details__summary::before {
  content: "▸";
  font-size: 12px;
  color: var(--mut);
  transition: transform var(--dur-fast) var(--curve);
}
.meta-details[open] .meta-details__summary::before {
  transform: rotate(90deg);
}

.meta-details__chip {
  font-size: 11px;
  font-weight: 600;
  padding: 1px 8px;
  border-radius: 999px;
}
.meta-details__chip.is-ok {
  background: var(--ok-bg);
  color: var(--ok);
}
.meta-details__chip.is-warn {
  background: var(--warn-bg);
  color: var(--warn);
}

.meta-details__body {
  margin-top: 10px;
  padding-top: 10px;
  border-top: 1px solid var(--rule);
  font-size: 13px;
  line-height: 1.65;
  color: var(--mut);
}
.meta-details__body p {
  margin: 4px 0;
}
.meta-details__issue {
  color: var(--warn);
}
.knowledge-ref-item {
  padding: 4px 0;
  color: var(--ink);
}

/* Week Toolbar */
.week-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 14px;
  border-radius: var(--radius-sm);
}

.week-toolbar__nav {
  display: flex;
  align-items: center;
  gap: 6px;
  overflow-x: auto;
  padding-bottom: 2px;
  flex: 1;
  min-width: 0;
}

.week-jump-pill {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 6px 11px;
  border-radius: 999px;
  border: 1px solid var(--edge);
  background: var(--paper);
  color: var(--ink);
  font-size: 12.5px;
  font-weight: 600;
  white-space: nowrap;
  cursor: pointer;
  transition: background-color var(--dur-fast) ease, border-color var(--dur-fast) ease, color var(--dur-fast) ease;
}
.week-jump-pill:hover {
  border-color: color-mix(in srgb, var(--vivid) 42%, var(--edge));
}
.week-jump-pill.is-open {
  background: var(--soft);
  border-color: color-mix(in srgb, var(--vivid) 45%, var(--edge));
  color: var(--a);
}
.week-jump-pill em {
  font-style: normal;
  font-size: 10.5px;
  padding: 0 5px;
  border-radius: 999px;
  background: var(--warn-bg);
  color: var(--warn);
}
.week-jump-pill small {
  font-size: 11px;
  color: var(--mut);
  font-variant-numeric: tabular-nums;
}

.week-toolbar__actions {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
}
.week-toolbar__actions .el-button {
  margin-left: 0;
}

/* Unified Natural-Week Cards */
.natural-weeks-list {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.week-card {
  padding: 0;
  overflow: hidden;
  border-radius: var(--radius-md);
  scroll-margin-top: 84px;
}

.week-card__header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  width: 100%;
  padding: 16px 20px;
  border: 0;
  background: transparent;
  text-align: left;
  cursor: pointer;
  transition: background-color var(--dur-fast) ease;
}
.week-card__header:hover {
  background: var(--subtle);
}

.week-card__headline {
  display: flex;
  flex-direction: column;
  gap: 5px;
  min-width: 0;
}

.week-card__title-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}

.week-card__num {
  font-size: 16.5px;
  font-weight: 720;
  color: var(--ink);
}

.week-phase-chip,
.week-partial-chip,
.week-tag-chip {
  font-size: 11.5px;
  font-weight: 600;
  padding: 2px 8px;
  border-radius: 999px;
}
.week-phase-chip {
  background: var(--info-bg);
  color: var(--info);
}
.week-partial-chip {
  background: var(--warn-bg);
  color: var(--warn);
}
.week-tag-chip {
  background: var(--wash);
  color: var(--mut);
}

.week-card__dates {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  font-size: 12.5px;
  color: var(--mut);
  font-variant-numeric: tabular-nums;
}
.week-card__sep {
  opacity: 0.5;
}

.week-card__stats {
  display: flex;
  align-items: center;
  gap: 18px;
  flex-shrink: 0;
}

.week-stat-main {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  font-variant-numeric: tabular-nums;
}
.week-stat-main strong {
  font-size: 16px;
  font-weight: 720;
  color: var(--a);
}
.week-stat-main span {
  font-size: 11.5px;
  color: var(--mut);
}

.week-stat-sub {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 2px;
  font-size: 12px;
  color: var(--mut);
  font-variant-numeric: tabular-nums;
}
.week-stat-sub b {
  color: var(--ink);
}
.week-double-note {
  color: var(--info);
  font-weight: 600;
}

.week-card__caret {
  font-size: 18px;
  color: var(--mut);
  transition: transform var(--dur-base) var(--curve);
  line-height: 1;
}
.week-card__caret.is-open {
  transform: rotate(180deg);
}

/* 7-Day Mon-Sun Grid */
.week-days-grid {
  border-top: 1px solid var(--rule);
  display: flex;
  flex-direction: column;
}

.day-slot {
  border-bottom: 1px solid var(--rule);
}
.day-slot:last-child {
  border-bottom: 0;
}

.day-session-wrap.is-double-item + .day-session-wrap.is-double-item {
  border-top: 1px dashed var(--rule);
}

.day-row {
  display: grid;
  grid-template-columns: 116px minmax(0, 1fr) 150px;
  gap: 14px;
  align-items: start;
  padding: 13px 20px;
  transition: background-color var(--dur-fast) ease;
}
.day-row.is-training:hover {
  background: var(--subtle);
}
.day-row.is-expanded {
  background: var(--subtle);
}
.day-row.is-out-of-range {
  background: repeating-linear-gradient(
    -45deg,
    var(--subtle),
    var(--subtle) 8px,
    transparent 8px,
    transparent 16px
  );
  opacity: 0.72;
}
.day-row.is-rest {
  background: color-mix(in srgb, var(--wash) 45%, transparent);
}

.day-row__date {
  display: flex;
  flex-direction: column;
  gap: 2px;
  font-variant-numeric: tabular-nums;
}
.day-row__weekday {
  font-size: 13.5px;
  font-weight: 680;
  color: var(--ink);
}
.day-row__weekday.is-cont {
  color: var(--mut);
  font-weight: 500;
}
.day-row__iso {
  font-size: 12px;
  color: var(--mut);
}
.day-row__iso.is-cont {
  color: var(--info);
}

.day-row__body {
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-width: 0;
}

.day-row__summary-head {
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: 8px;
  min-width: 0;
}

.type-pill,
.session-index-pill,
.out-of-range-pill {
  display: inline-flex;
  align-items: center;
  padding: 1px 8px;
  border-radius: 999px;
  font-size: 11.5px;
  font-weight: 650;
  border: 1px solid transparent;
  flex-shrink: 0;
}
.type-pill.is-rest {
  background: var(--wash);
  color: var(--mut);
  border-color: var(--edge);
}
.session-index-pill {
  background: var(--info-bg);
  color: var(--info);
}
.out-of-range-pill {
  background: var(--wash);
  color: var(--mut);
  border: 1px dashed var(--field-line);
}

.day-row__content {
  font-size: 13.5px;
  font-weight: 560;
  color: var(--ink);
  line-height: 1.5;
  overflow-wrap: anywhere;
  white-space: pre-line;
}

.day-row__meta-line {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  font-size: 12.5px;
  color: var(--mut);
  line-height: 1.5;
}
.pace-chip {
  padding: 1px 8px;
  border-radius: 6px;
  background: var(--wash);
  color: var(--ink);
  font-size: 12px;
  font-variant-numeric: tabular-nums;
}
.day-row__tip,
.day-row__tip-inline {
  margin: 0;
  font-size: 12.5px;
  color: var(--mut);
  line-height: 1.5;
  overflow-wrap: anywhere;
}

.day-row__side {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 6px;
}

.day-row__distance {
  font-size: 14.5px;
  font-weight: 700;
  color: var(--ink);
  text-align: right;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}

.day-expand-btn {
  padding: 3px 10px;
  border-radius: 999px;
  border: 1px solid var(--edge);
  background: var(--paper);
  color: var(--a);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  transition: background-color var(--dur-fast) ease, border-color var(--dur-fast) ease;
}
.day-expand-btn:hover {
  background: var(--soft);
  border-color: color-mix(in srgb, var(--vivid) 36%, var(--edge));
}

/* Expanded Single-Day Detail Panel */
.session-detail-panel {
  margin: 0 20px 14px 150px;
  padding: 14px 16px;
  border-radius: var(--radius-sm);
  border: 1px solid var(--edge);
  background: var(--paper);
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.detail-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px 14px;
}

.detail-block {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 9px 11px;
  border-radius: var(--radius-xs);
  background: var(--subtle);
  min-width: 0;
}
.detail-block.is-highlight {
  background: var(--soft);
  border: 1px solid color-mix(in srgb, var(--vivid) 22%, var(--edge));
  grid-column: span 2;
}
.detail-full-row {
  background: var(--subtle);
}

.detail-block__label {
  font-size: 11.5px;
  font-weight: 650;
  color: var(--mut);
}
.detail-block__val {
  margin: 0;
  font-size: 13px;
  color: var(--ink);
  line-height: 1.55;
  overflow-wrap: anywhere;
}
.detail-preserve-lines {
  white-space: pre-line;
}
.detail-block__empty {
  margin: 0;
  font-size: 12.5px;
  color: var(--dim);
}
.detail-list {
  margin: 0;
  padding-left: 16px;
  font-size: 13px;
  color: var(--ink);
  line-height: 1.55;
}

.muted {
  color: var(--mut);
  font-size: 12.5px;
}

@media (max-width: 1024px) {
  .preview-kpi-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .detail-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .session-detail-panel {
    margin-left: 20px;
  }
}

@media (max-width: 767px) {
  .preview-hero {
    padding: 16px;
  }
  .preview-hero__title {
    font-size: 18px;
  }
  .preview-hero__actions {
    width: 100%;
    display: grid;
    grid-template-columns: 1fr 1fr auto;
    gap: 8px;
  }
  .preview-kpi-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 8px;
  }
  .preview-kpi-value {
    font-size: 14px;
  }
  .preview-export-note {
    text-align: left;
  }
  .week-toolbar {
    flex-direction: column;
    align-items: stretch;
    gap: 8px;
  }
  .week-toolbar__actions {
    justify-content: flex-end;
  }
  .week-card__header {
    flex-direction: column;
    align-items: stretch;
    gap: 10px;
    padding: 14px 16px;
  }
  .week-card__stats {
    justify-content: space-between;
    width: 100%;
    padding-top: 8px;
    border-top: 1px dashed var(--rule);
  }
  .week-stat-main {
    align-items: flex-start;
  }
  .week-stat-sub {
    align-items: flex-start;
    flex-direction: row;
    flex-wrap: wrap;
    gap: 8px;
  }
  .day-row {
    grid-template-columns: 1fr;
    gap: 8px;
    padding: 12px 14px;
  }
  .day-row__date {
    flex-direction: row;
    align-items: center;
    gap: 8px;
  }
  .day-row__side {
    flex-direction: row;
    align-items: center;
    justify-content: space-between;
    width: 100%;
    padding-top: 4px;
  }
  .session-detail-panel {
    margin: 0 12px 12px;
    padding: 12px;
  }
  .detail-grid {
    grid-template-columns: 1fr;
  }
  .detail-block.is-highlight {
    grid-column: span 1;
  }
}
</style>
