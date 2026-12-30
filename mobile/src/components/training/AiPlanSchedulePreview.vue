<template>
  <view class="mp-preview">
    <!-- Overview Card -->
    <view class="card mp-hero">
      <view class="mp-badge-row">
        <text class="mp-pill mp-pill-status">{{ statusLabel }}</text>
        <text v-if="intensityLabel" class="mp-pill mp-pill-muted">{{ intensityLabel }}风格</text>
        <text v-for="phase in schedule.summary.phases" :key="phase" class="mp-pill mp-pill-phase">{{ phase }}</text>
      </view>
      <text class="mp-hero-title">{{ draft.title }}</text>
      <text v-if="draft.summary" class="body mp-hero-summary">{{ draft.summary }}</text>
      <text v-if="draft.target_race_name" class="mp-target-line">目标赛事：{{ draft.target_race_name }}</text>

      <view class="mp-kpi-grid">
        <view class="mp-kpi">
          <text class="mp-kpi-label">计划周期</text>
          <text class="mp-kpi-value">{{ schedule.summary.startDate }} 至 {{ schedule.summary.endDate }}</text>
          <text class="mp-kpi-sub">{{ schedule.summary.totalDays }} 天 · {{ schedule.summary.totalNaturalWeeks }} 个自然周</text>
        </view>
        <view class="mp-kpi">
          <text class="mp-kpi-label">总计划跑量</text>
          <text class="mp-kpi-value mp-kpi-accent">{{ formatPlanKm(schedule.summary.totalDistanceKm, { estimated: schedule.summary.hasEstimatedDistance, digits: 1 }) }}</text>
          <text v-if="schedule.summary.avgWeeklyDistanceKm != null" class="mp-kpi-sub">完整周均约 {{ formatPlanKm(schedule.summary.avgWeeklyDistanceKm, { digits: 1 }) }}</text>
        </view>
        <view class="mp-kpi">
          <text class="mp-kpi-label">训练结构</text>
          <text class="mp-kpi-value">{{ schedule.summary.totalTrainingDays }} 天 / {{ schedule.summary.totalTrainingSessions }} 练</text>
          <text class="mp-kpi-sub">关键课 {{ schedule.summary.totalKeyWorkouts }} 次 · 休息 {{ schedule.summary.totalRestDays }} 天</text>
        </view>
        <view class="mp-kpi">
          <text class="mp-kpi-label">目标成绩</text>
          <text class="mp-kpi-value">{{ draft.target_result || draft.goal || '规律训练' }}</text>
          <text class="mp-kpi-sub">草稿需人工确认后应用</text>
        </view>
      </view>

      <!-- Primary Actions + Collapsible More Menu -->
      <view class="mp-action-row">
        <button
          v-if="draft.status === 'draft' && draft.is_current_version !== false"
          class="primary mp-btn-main"
          :disabled="busy"
          @click="$emit('apply', true)"
        >
          应用并启用
        </button>
        <button class="secondary mp-btn-back" :disabled="busy" @click="$emit('back')">
          返回修改
        </button>
        <button class="secondary mp-btn-more" :disabled="busy" @click="moreOpen = !moreOpen">
          {{ moreOpen ? '收起' : '更多' }}
        </button>
      </view>
      <view v-if="moreOpen" class="mp-more-menu">
        <button
          v-if="draft.status === 'draft' && draft.is_current_version !== false"
          class="secondary mp-menu-btn"
          :disabled="busy"
          @click="moreOpen = false; $emit('apply', false)"
        >
          保存暂不启用
        </button>
        <button class="secondary mp-menu-btn" :disabled="busy" @click="moreOpen = false; $emit('export')">
          导出这份草稿
        </button>
        <button
          v-if="draft.status === 'draft' && draft.is_current_version !== false"
          class="quiet-action mp-menu-danger"
          :disabled="busy"
          @click="moreOpen = false; $emit('reject')"
        >
          拒绝这份草稿
        </button>
      </view>
    </view>

    <!-- Prominent Risks & Knowledge Notices -->
    <view v-if="knowledgeNotice" class="mp-notice mp-notice-info">
      <text class="mp-notice-text">{{ knowledgeNotice }}</text>
    </view>
    <view v-if="draft.prescription_validation?.status === 'PARTIAL_UNSTRUCTURED'" class="mp-notice mp-notice-info">
      <text class="mp-notice-text">部分文字课表的分段和距离尚待核对，请留意明细。</text>
    </view>
    <view v-if="draft.risk_notes?.length" class="mp-notice mp-notice-warn">
      <text v-for="risk in draft.risk_notes" :key="risk" class="mp-warn-line">• {{ risk }}</text>
    </view>

    <!-- Collapsible Validation & Technical Basis -->
    <view v-if="draft.prescription_validation != null" class="card mp-meta-card">
      <view class="mp-meta-head" role="button" @click="validationOpen = !validationOpen">
        <text class="item-title">训练处方校验</text>
        <text class="mp-caret">{{ validationOpen ? '⌃' : '⌄' }}</text>
      </view>
      <view v-if="validationOpen" class="mp-meta-body">
        <text class="muted">
          {{ draft.prescription_validation.status === 'STRUCTURED_CHECKED' ? '已校验结构化分段和数值' : '部分文字课表的分段尚待核对' }}
        </text>
        <text v-for="(week, idx) in draft.prescription_validation.weeks" :key="idx" class="mp-meta-line">
          {{ week.block_name || ('第 ' + (idx + 1) + ' 周') }} ·
          {{ formatPlanKm(week.planned_distance_km, { estimated: week.distance_kind === 'ESTIMATED' }) }}
          · {{ week.training_days }} 天 / {{ week.training_sessions }} 次
        </text>
      </view>
    </view>

    <view v-if="draft.knowledge_references?.length" class="card mp-meta-card">
      <view class="mp-meta-head" role="button" @click="refsOpen = !refsOpen">
        <text class="item-title">训练知识参考（{{ draft.knowledge_references.length }} 条）</text>
        <text class="mp-caret">{{ refsOpen ? '⌃' : '⌄' }}</text>
      </view>
      <view v-if="refsOpen" class="mp-meta-body">
        <text v-for="(refItem, rIdx) in draft.knowledge_references" :key="rIdx" class="mp-meta-line">
          {{ refItem.title || refItem.source_title || ('参考 ' + (rIdx + 1)) }}
          {{ refItem.knowledge_version ? ' · v' + refItem.knowledge_version : '' }}
        </text>
      </view>
    </view>

    <!-- Week Toolbar & Quick Jump -->
    <view v-if="schedule.weeks.length" class="card mp-toolbar">
      <scroll-view scroll-x class="mp-jump-scroll">
        <view class="mp-jump-row">
          <view
            v-for="week in schedule.weeks"
            :key="week.weekNumber"
            :class="['mp-jump-pill', expandedWeeks.includes(week.weekNumber) ? 'is-open' : '']"
            @click="jumpToWeek(week.weekNumber)"
          >
            <text class="mp-jump-text">{{ week.weekLabel }}</text>
            <text v-if="week.isPartialWeek" class="mp-jump-short">短周</text>
          </view>
        </view>
      </scroll-view>
      <view class="mp-toolbar-btns">
        <button class="secondary mp-tool-btn" @click="expandAll">展开全部</button>
        <button class="secondary mp-tool-btn" @click="collapseAll">折叠全部</button>
      </view>
    </view>

    <!-- Unified Natural-Week Cards -->
    <view v-if="schedule.weeks.length" class="mp-weeks">
      <view
        v-for="week in schedule.weeks"
        :id="'mp-week-' + week.weekNumber"
        :key="week.weekNumber"
        class="card mp-week-card"
      >
        <view class="mp-week-head" role="button" @click="toggleWeek(week.weekNumber)">
          <view class="mp-week-title-wrap">
            <view class="mp-badge-row">
              <text class="mp-week-title">{{ week.weekLabel }}</text>
              <text v-for="phase in week.phaseNames" :key="phase" class="mp-pill mp-pill-phase">{{ phase }}</text>
              <text v-if="week.isPartialWeek" class="mp-pill mp-pill-warn">{{ partialLabel(week.partialReason) }}（{{ week.coveredDaysCount }}天）</text>
              <text v-if="week.isCrossYear" class="mp-pill mp-pill-muted">跨年</text>
              <text v-else-if="week.isCrossMonth" class="mp-pill mp-pill-muted">跨月</text>
            </view>
            <text class="mp-week-dates">自然周 {{ week.calendarRangeLabel }}</text>
            <text class="mp-week-dates">覆盖 {{ week.coverageRangeLabel }}（{{ week.coveredDaysCount }} 天）</text>
          </view>
          <view class="mp-week-stats">
            <text class="mp-week-km">{{ formatPlanKm(week.plannedDistanceKm, { estimated: week.hasEstimatedDistance }) }}</text>
            <text class="mp-week-sub">关键 {{ week.keyWorkoutCount }} 次 · 休 {{ week.restDayCount }} 天</text>
            <text v-if="week.trainingSessionCount > week.trainingDayCount" class="mp-week-double">{{ week.trainingDayCount }} 天 / {{ week.trainingSessionCount }} 练</text>
            <text class="mp-caret">{{ isWeekOpen(week.weekNumber) ? '⌃' : '⌄' }}</text>
          </view>
        </view>

        <view v-if="isWeekOpen(week.weekNumber)" class="mp-days-list">
          <view v-for="slot in week.days" :key="slot.date" class="mp-day-slot">
            <!-- Out of plan range -->
            <view v-if="slot.dayKind === 'out_of_range'" class="mp-day-row mp-day-oor">
              <view class="mp-day-date-row">
                <text class="mp-day-wd">{{ slot.weekday }}</text>
                <text class="mp-day-iso">{{ slot.date }}</text>
                <text class="mp-oor-pill">不在计划范围内</text>
              </view>
              <text class="muted">计划起止范围外，不补充训练或休息日。</text>
            </view>

            <!-- Rest day in plan range -->
            <view v-else-if="slot.dayKind === 'rest'" class="mp-day-row mp-day-rest">
              <view class="mp-day-date-row">
                <text class="mp-day-wd">{{ slot.weekday }}</text>
                <text class="mp-day-iso">{{ slot.date }}</text>
                <text class="mp-rest-pill">休息日</text>
                <text class="mp-day-km">0 km</text>
              </view>
              <text class="muted">{{ slot.workouts[0]?.focus_note || slot.workouts[0]?.planned_content || '安排休息与恢复' }}</text>
            </view>

            <!-- Training day (separate cards for double-run sessions) -->
            <template v-else>
              <view
                v-for="(workout, sIdx) in nonRestWorkouts(slot)"
                :key="sessionKey(slot.date, workout, sIdx)"
                :class="['mp-day-row', 'mp-day-run', slot.nonRestCount >= 2 ? 'mp-day-double' : '']"
              >
                <view class="mp-day-date-row">
                  <text class="mp-day-wd">{{ sIdx === 0 ? slot.weekday : '同日续练' }}</text>
                  <text v-if="sIdx === 0" class="mp-day-iso">{{ slot.date }}</text>
                  <text v-if="slot.nonRestCount >= 2" class="mp-session-pill">第 {{ sIdx + 1 }} 练</text>
                  <text class="mp-type-pill" :style="{ color: typeMeta(workout).color, borderColor: typeMeta(workout).color }">
                    {{ typeMeta(workout).label }}
                  </text>
                  <text class="mp-day-km">
                    {{ formatPlanKm(workout.planned_distance_km, { estimated: workout.prescription_totals?.distance_m?.kind === 'ESTIMATED' }) }}
                  </text>
                </view>
                <text class="mp-day-content">{{ detailsOf(workout).summaryLine }}</text>
                <text v-if="detailsOf(workout).paceAndIntensity.length" class="mp-pace-text">
                  {{ detailsOf(workout).paceAndIntensity.join(' · ') }}
                </text>
                <view class="mp-day-foot">
                  <text v-if="detailsOf(workout).purposeAndTips" class="mp-tip-preview">{{ detailsOf(workout).purposeAndTips }}</text>
                  <button
                    class="mp-detail-toggle"
                    @click="toggleSession(sessionKey(slot.date, workout, sIdx))"
                  >
                    {{ isSessionOpen(sessionKey(slot.date, workout, sIdx)) ? '收起详情' : '展开详情' }}
                  </button>
                </view>

                <view v-if="isSessionOpen(sessionKey(slot.date, workout, sIdx))" class="mp-detail-box">
                  <template v-if="detailsOf(workout).hasStructured">
                    <view class="mp-detail-item">
                      <text class="mp-detail-label">热身</text>
                      <text class="mp-detail-val">{{ detailsOf(workout).warmup.length ? detailsOf(workout).warmup.join('；') : '未单独拆分' }}</text>
                    </view>
                    <view class="mp-detail-item">
                      <text class="mp-detail-label">主课</text>
                      <text class="mp-detail-val">{{ detailsOf(workout).main.length ? detailsOf(workout).main.join('；') : '—' }}</text>
                    </view>
                    <view v-if="detailsOf(workout).intervals.length" class="mp-detail-item mp-detail-hl">
                      <text class="mp-detail-label">间歇组数与距离</text>
                      <text v-for="(itv, iIdx) in detailsOf(workout).intervals" :key="iIdx" class="mp-detail-val">{{ itv.label }}</text>
                    </view>
                    <view class="mp-detail-item">
                      <text class="mp-detail-label">组间恢复</text>
                      <text class="mp-detail-val">{{ detailsOf(workout).recovery.length ? detailsOf(workout).recovery.join('；') : '无组间恢复段' }}</text>
                    </view>
                    <view class="mp-detail-item">
                      <text class="mp-detail-label">冷身</text>
                      <text class="mp-detail-val">{{ detailsOf(workout).cooldown.length ? detailsOf(workout).cooldown.join('；') : '未单独拆分' }}</text>
                    </view>
                    <view class="mp-detail-item">
                      <text class="mp-detail-label">配速 / 强度</text>
                      <text class="mp-detail-val">{{ detailsOf(workout).paceAndIntensity.length ? detailsOf(workout).paceAndIntensity.join(' · ') : '按体感控制（无数值配速）' }}</text>
                    </view>
                  </template>
                  <template v-else>
                    <view class="mp-detail-item">
                      <text class="mp-detail-label">完整训练内容</text>
                      <text class="mp-detail-val">{{ workout.planned_content }}</text>
                    </view>
                    <view v-if="detailsOf(workout).paceAndIntensity.length" class="mp-detail-item">
                      <text class="mp-detail-label">配速 / 强度</text>
                      <text class="mp-detail-val">{{ detailsOf(workout).paceAndIntensity.join(' · ') }}</text>
                    </view>
                  </template>
                  <view v-if="detailsOf(workout).description" class="mp-detail-item">
                    <text class="mp-detail-label">课表说明</text>
                    <text class="mp-detail-val">{{ detailsOf(workout).description }}</text>
                  </view>
                  <view class="mp-detail-item">
                    <text class="mp-detail-label">训练目的及执行提示</text>
                    <text class="mp-detail-val">{{ detailsOf(workout).purposeAndTips || '暂无补充说明。' }}</text>
                  </view>
                </view>
              </view>
            </template>
          </view>
        </view>
      </view>
    </view>
  </view>
</template>

<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import {
  extractStructuredWorkoutDetails,
  formatPlanKm,
  groupPlanByNaturalWeeks,
  isRestWorkout,
  workoutTypeBadgeMeta,
  type NaturalWeekDaySlot,
  type PlanScheduleWorkoutInput,
  type StructuredWorkoutDetails,
} from '../../domain/plan-schedule'

export interface PreviewDraft {
  id: number
  is_current_version?: boolean
  title: string
  goal?: string | null
  start_date: string
  end_date: string
  status: string
  summary?: string
  target_race_name?: string | null
  target_result?: string | null
  risk_notes?: string[]
  prescription_validation?: {
    status: string
    weeks: Array<{
      block_name: string | null
      planned_distance_km: number | null
      training_days: number
      training_sessions: number
      distance_kind?: string
    }>
  }
  knowledge_references?: Array<{ title?: string; source_title?: string; knowledge_version?: string }>
  workouts?: PlanScheduleWorkoutInput[]
}

const props = defineProps<{
  draft: PreviewDraft
  busy?: boolean
  knowledgeNotice?: string | null
  intensityLabel?: string
}>()

defineEmits<{
  (e: 'apply', activate: boolean): void
  (e: 'back'): void
  (e: 'export'): void
  (e: 'reject'): void
  (e: 'scrollTo', id: string): void
}>()

const moreOpen = ref(false)
const validationOpen = ref(false)
const refsOpen = ref(false)
const expandedWeeks = ref<number[]>([1])
const expandedSessions = ref<string[]>([])

const schedule = computed(() =>
  groupPlanByNaturalWeeks<PlanScheduleWorkoutInput>(
    props.draft.workouts || [],
    props.draft.start_date,
    props.draft.end_date,
  ),
)

watch(
  () => props.draft.id,
  () => {
    expandedWeeks.value = schedule.value.weeks.length ? [schedule.value.weeks[0].weekNumber] : []
    expandedSessions.value = []
    moreOpen.value = false
  },
  { immediate: true },
)

const statusLabel = computed(() =>
  props.draft.status === 'draft' ? '待确认' : props.draft.status === 'accepted' ? '已应用' : '已拒绝',
)

function isWeekOpen(num: number): boolean {
  return expandedWeeks.value.includes(num)
}

function toggleWeek(num: number): void {
  expandedWeeks.value = isWeekOpen(num)
    ? expandedWeeks.value.filter((i) => i !== num)
    : [...expandedWeeks.value, num]
}

function expandAll(): void {
  expandedWeeks.value = schedule.value.weeks.map((w) => w.weekNumber)
}

function collapseAll(): void {
  expandedWeeks.value = []
}

function jumpToWeek(num: number): void {
  if (!isWeekOpen(num)) {
    expandedWeeks.value = [...expandedWeeks.value, num]
  }
}

function isSessionOpen(key: string): boolean {
  return expandedSessions.value.includes(key)
}

function toggleSession(key: string): void {
  expandedSessions.value = isSessionOpen(key)
    ? expandedSessions.value.filter((k) => k !== key)
    : [...expandedSessions.value, key]
}

function sessionKey(dateIso: string, w: PlanScheduleWorkoutInput, idx: number): string {
  return `${dateIso}:${w.sort_order ?? idx}:${idx}`
}

function nonRestWorkouts(slot: NaturalWeekDaySlot<PlanScheduleWorkoutInput>): PlanScheduleWorkoutInput[] {
  return slot.workouts.filter((w) => !isRestWorkout(w))
}

function detailsOf(w: PlanScheduleWorkoutInput): StructuredWorkoutDetails {
  return extractStructuredWorkoutDetails(w)
}

function typeMeta(w: PlanScheduleWorkoutInput) {
  return workoutTypeBadgeMeta(w.main_type_raw, w.main_type_normalized)
}

function partialLabel(reason: 'start' | 'end' | 'both' | null): string {
  if (reason === 'start') return '非完整首周'
  if (reason === 'end') return '非完整尾周'
  if (reason === 'both') return '非完整周'
  return ''
}
</script>

<style scoped>
.mp-preview { display: flex; flex-direction: column; gap: 12px; width: 100%; }
.mp-hero { padding: 16px; }
.mp-badge-row { display: flex; flex-direction: row; flex-wrap: wrap; align-items: center; gap: 6px; margin-bottom: 6px; }
.mp-pill { font-size: 11px; font-weight: 600; padding: 2px 8px; border-radius: 999px; line-height: 18px; }
.mp-pill-status { background-color: var(--soft); color: var(--a); }
.mp-pill-muted { background-color: var(--wash); color: var(--mut); }
.mp-pill-phase { background-color: var(--tint); color: var(--a); }
.mp-pill-warn { background-color: var(--tone-warning-bg); color: var(--warn); }
.mp-hero-title { display: block; font-size: 19px; font-weight: 760; color: var(--ink); line-height: 26px; margin-top: 2px; }
.mp-hero-summary { margin-top: 6px; color: var(--mut); font-size: 13px; line-height: 20px; }
.mp-target-line { display: block; margin-top: 4px; font-size: 13px; font-weight: 600; color: var(--ink); }

.mp-kpi-grid { display: flex; flex-direction: row; flex-wrap: wrap; gap: 8px; margin-top: 12px; }
.mp-kpi { flex: 1 1 44%; min-width: 140px; padding: 10px 12px; border-radius: 12px; background-color: var(--wash); border: 1px solid var(--rule); }
.mp-kpi-label { display: block; font-size: 11px; color: var(--dim); }
.mp-kpi-value { display: block; font-size: 14px; font-weight: 720; color: var(--ink); margin-top: 3px; line-height: 20px; }
.mp-kpi-accent { color: var(--a); font-size: 16px; }
.mp-kpi-sub { display: block; font-size: 11px; color: var(--mut); margin-top: 2px; }

.mp-action-row { display: flex; flex-direction: row; align-items: center; gap: 8px; margin-top: 14px; }
.mp-btn-main { flex: 1.4; margin: 0; font-size: 13.5px; }
.mp-btn-back { flex: 1; margin: 0; font-size: 13.5px; }
.mp-btn-more { flex: 0.7; margin: 0; font-size: 13px; padding: 0 10px; }
.mp-more-menu { display: flex; flex-direction: column; gap: 8px; margin-top: 10px; padding-top: 10px; border-top: 1px solid var(--rule); }
.mp-menu-btn { margin: 0; width: 100%; font-size: 13px; }
.mp-menu-danger { color: var(--err); margin: 0; }

.mp-notice { padding: 11px 14px; border-radius: 12px; border-left: 3px solid var(--info); background-color: var(--tint); }
.mp-notice-warn { border-left-color: var(--tone-warning-line); background-color: var(--tone-warning-bg); }
.mp-notice-text { display: block; font-size: 12.5px; color: var(--ink); line-height: 19px; }
.mp-warn-line { display: block; font-size: 12.5px; color: var(--warn); line-height: 19px; margin-top: 2px; }

.mp-meta-card { padding: 12px 14px; }
.mp-meta-head { display: flex; flex-direction: row; justify-content: space-between; align-items: center; }
.mp-meta-body { margin-top: 8px; padding-top: 8px; border-top: 1px solid var(--rule); }
.mp-meta-line { display: block; font-size: 12.5px; color: var(--ink); line-height: 20px; margin-top: 3px; }
.mp-caret { font-size: 15px; color: var(--mut); }

.mp-toolbar { padding: 10px 12px; }
.mp-jump-scroll { width: 100%; white-space: nowrap; }
.mp-jump-row { display: inline-flex; flex-direction: row; gap: 6px; padding-bottom: 6px; }
.mp-jump-pill { display: inline-flex; flex-direction: row; align-items: center; gap: 4px; padding: 5px 11px; border-radius: 999px; border: 1px solid var(--rule); background-color: var(--paper); }
.mp-jump-pill.is-open { background-color: var(--soft); border-color: var(--vivid); }
.mp-jump-text { font-size: 12px; font-weight: 620; color: var(--ink); }
.mp-jump-short { font-size: 10px; color: var(--warn); background-color: var(--tone-warning-bg); padding: 0 4px; border-radius: 999px; }
.mp-toolbar-btns { display: flex; flex-direction: row; justify-content: flex-end; gap: 8px; margin-top: 6px; }
.mp-tool-btn { margin: 0; font-size: 12px; padding: 0 12px; height: 30px; line-height: 30px; }

.mp-weeks { display: flex; flex-direction: column; gap: 12px; }
.mp-week-card { padding: 0; overflow: hidden; }
.mp-week-head { display: flex; flex-direction: column; gap: 8px; padding: 14px; }
.mp-week-title { font-size: 16px; font-weight: 740; color: var(--ink); }
.mp-week-dates { display: block; font-size: 12px; color: var(--mut); line-height: 18px; }
.mp-week-stats { display: flex; flex-direction: row; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px; padding-top: 8px; border-top: 1px dashed var(--rule); }
.mp-week-km { font-size: 15px; font-weight: 740; color: var(--a); }
.mp-week-sub { font-size: 12px; color: var(--mut); }
.mp-week-double { font-size: 11.5px; color: var(--info); font-weight: 600; }

.mp-days-list { border-top: 1px solid var(--rule); }
.mp-day-slot { border-bottom: 1px solid var(--rule); }
.mp-day-slot:last-child { border-bottom: 0; }
.mp-day-row { padding: 12px 14px; }
.mp-day-oor { background-color: var(--wash); opacity: 0.72; }
.mp-day-rest { background-color: var(--wash); }
.mp-day-double { border-top: 1px dashed var(--rule); }
.mp-day-double:first-child { border-top: 0; }

.mp-day-date-row { display: flex; flex-direction: row; flex-wrap: wrap; align-items: center; gap: 6px; margin-bottom: 5px; }
.mp-day-wd { font-size: 13px; font-weight: 700; color: var(--ink); }
.mp-day-iso { font-size: 12px; color: var(--mut); }
.mp-day-km { margin-left: auto; font-size: 13.5px; font-weight: 720; color: var(--ink); }
.mp-oor-pill, .mp-rest-pill, .mp-session-pill, .mp-type-pill { font-size: 11px; font-weight: 650; padding: 1px 7px; border-radius: 999px; border: 1px solid var(--rule); }
.mp-oor-pill { background-color: var(--paper); color: var(--mut); border-style: dashed; }
.mp-rest-pill { background-color: var(--paper); color: var(--mut); }
.mp-session-pill { background-color: var(--tint); color: var(--info); }
.mp-type-pill { background-color: var(--paper); }

.mp-day-content { display: block; font-size: 13.5px; font-weight: 560; color: var(--ink); line-height: 20px; }
.mp-pace-text { display: inline-block; margin-top: 4px; font-size: 12px; padding: 1px 7px; border-radius: 6px; background-color: var(--wash); color: var(--ink); }
.mp-day-foot { display: flex; flex-direction: column; gap: 6px; margin-top: 6px; }
.mp-tip-preview { display: block; font-size: 12px; color: var(--mut); line-height: 18px; }
.mp-detail-toggle { align-self: flex-start; margin: 0; padding: 0 10px; height: 28px; line-height: 26px; font-size: 12px; border-radius: 999px; background-color: var(--paper); color: var(--a); border: 1px solid var(--rule); }

.mp-detail-box { margin-top: 10px; padding: 10px 12px; border-radius: 10px; background-color: var(--wash); border: 1px solid var(--rule); display: flex; flex-direction: column; gap: 8px; }
.mp-detail-item { display: flex; flex-direction: column; gap: 2px; }
.mp-detail-hl { padding: 7px 9px; border-radius: 8px; background-color: var(--soft); }
.mp-detail-label { font-size: 11px; font-weight: 680; color: var(--dim); }
.mp-detail-val { font-size: 12.5px; color: var(--ink); line-height: 19px; }

/* #ifdef H5 */
@media (min-width: 768px) {
  .mp-kpi { flex: 1 1 22%; }
  .mp-week-head { flex-direction: row; align-items: center; justify-content: space-between; padding: 16px 20px; }
  .mp-week-stats { border-top: 0; padding-top: 0; justify-content: flex-end; gap: 14px; }
  .mp-day-row { padding: 13px 20px; }
  .mp-detail-box { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
}
/* #endif */
</style>
