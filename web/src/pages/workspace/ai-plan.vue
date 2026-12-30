<template>
  <!-- #ifdef H5 -->
  <DesktopNav active="/pages/workspace/ai-plan" />
  <!-- #endif -->
  <scroll-view :class="themeClass" scroll-y class="screen" :scroll-into-view="keyboard.state.scrollTarget">
    <view class="page">
      <view class="page-heading"><view class="heading-mark" /><text class="title">AI 制定计划</text></view>
      <text class="subtitle">生成与应用分开。只有你主动确认，草稿才会成为正式训练计划。</text>

      <StatePanel :loading="loading" :error="loadError" @retry="load" />
      <view v-if="notice" class="inline-success-box"><text class="inline-success-text">{{ notice }}</text></view>
      <view v-if="activeJob != null" class="card job-status-card">
        <text class="item-title">{{ jobStatusTitle }}</text>
        <view v-if="activeJob.status === 'pending' || activeJob.status === 'running'" class="job-progress-wrap">
          <view class="job-progress-track">
            <view class="job-progress-fill" :style="{ width: jobProgressPercent + '%' }" />
          </view>
          <text class="job-progress-pct">{{ jobProgressPercent }}%</text>
        </view>
        <text class="body">{{ jobStatusMessage }}</text>
        <text v-if="(activeJob.status === 'pending' || activeJob.status === 'running') && !pollPaused" class="muted spaced">任务在服务端异步执行，可安全离开本页稍后回来查看结果。</text>
        <view v-if="pollPaused && (activeJob.status === 'pending' || activeJob.status === 'running')" class="cta-row">
          <button class="primary cta-half" :disabled="busy" @click="manualRefreshJob">刷新任务状态</button>
          <button class="secondary cta-half-last" :disabled="busy" @click="dismissJob">暂时收起</button>
        </view>
        <view v-if="activeJob.status === 'failed'" class="cta-row">
          <button v-if="lastSubmittedPayload" class="primary cta-half" :disabled="busy" @click="retryFailed">安全重试</button>
          <text v-else class="muted">可返回 Gilo 重试原请求。</text>
          <button class="secondary cta-half-last" :disabled="busy" @click="dismissJob">返回编辑</button>
        </view>
        <button v-if="activeJob.status === 'success' && activeJob.draft_id != null" class="primary" @click="selectDraft(activeJob.draft_id)">查看生成的草稿</button>
        <button v-if="activeJob.status === 'pending' || activeJob.status === 'running'" class="secondary" :disabled="cancellingJob" @click="cancelGeneration">取消生成</button>
      </view>

      <view v-if="activatedNotice" class="inline-success-box">
        <text class="inline-success-text">{{ activatedNotice }}</text>
        <view class="cta-row">
          <button class="primary cta-half" @click="platform.tab('/pages/today/index')">去查看今日训练</button>
          <button class="secondary cta-half-last" @click="platform.tab('/pages/training/index')">查看训练日历</button>
        </view>
      </view>

      <view v-if="quota != null" class="notice">
        <text class="notice-text">今日剩余额度 {{ quota.remaining_count }}；{{ quota.can_generate ? '当前可生成' : '当前不可生成，请留意额度或冷却时间' }}。</text>
      </view>

      <!-- 3-step Wizard -->
      <view class="step-row">
        <view :class="step === 1 ? 'step-pill step-pill-active' : step > 1 ? 'step-pill step-pill-done' : 'step-pill'" @click="step = 1">
          <text :class="step === 1 ? 'step-pill-text step-pill-text-active' : step > 1 ? 'step-pill-text step-pill-text-done' : 'step-pill-text'">1. 训练目标</text>
        </view>
        <view :class="step === 2 ? 'step-pill step-pill-active' : step > 2 ? 'step-pill step-pill-done' : 'step-pill'" @click="step = 2">
          <text :class="step === 2 ? 'step-pill-text step-pill-text-active' : step > 2 ? 'step-pill-text step-pill-text-done' : 'step-pill-text'">2. 训练基础</text>
        </view>
        <view :class="step === 3 ? 'step-pill step-pill-last step-pill-active' : 'step-pill step-pill-last'" @click="step = 3">
          <text :class="step === 3 ? 'step-pill-text step-pill-text-active' : 'step-pill-text'">3. 每周安排</text>
        </view>
      </view>

      <!-- Step 1: Training Goal -->
      <view v-if="step === 1" class="card">
        <text class="item-title">第 1 步 · 训练目标</text>
        <text class="field-label">你想怎么训练？</text>
        <view class="chip-row">
          <button :class="values.training_goal_type === 'race' ? 'choice-chip choice-chip-active' : 'choice-chip'" :disabled="busy" @click="updateValue('training_goal_type', 'race')">备赛目标</button>
          <button :class="values.training_goal_type === 'regular_training' ? 'choice-chip choice-chip-active' : 'choice-chip'" :disabled="busy" @click="updateValue('training_goal_type', 'regular_training')">规律训练（无比赛）</button>
        </view>

        <view v-if="values.training_goal_type === 'race'">
          <text class="field-label">目标距离 *</text>
          <view class="chip-row">
            <button v-for="(opt, idx) in RACE_DISTANCES" :key="opt" :class="values.target_distance === opt ? 'choice-chip choice-chip-active' : 'choice-chip'" :disabled="busy" @click="updateValue('target_distance', opt)">{{ RACE_DISTANCE_LABELS[idx] }}</button>
          </view>
        </view>
        <view v-else id="field-wrap-goal_description" class="field-wrap">
          <text class="field-label">目标说明（选填）</text>
          <input id="field-goal_description" class="input" :value="values.goal_description || ''" :disabled="busy" placeholder="例如：每周健康跑 3–4 次，逐步提升耐力" :adjust-position="false" :always-embed="true" :cursor-spacing="28" @input="updateGoal($event)" @focus="keyboard.onFocus('field-wrap-goal_description', $event)" @blur="keyboard.onBlur" @keyboardheightchange="keyboard.onKeyboardHeightChange" />
        </view>

        <RunnerForm class="runner-form-host" :fields="goalStepFields" :values="values" :disabled="busy" @update="updateValue" @fieldFocus="keyboard.onFocus" @fieldBlur="keyboard.onBlur" @keyboardChange="keyboard.onKeyboardHeightChange" />
        <view class="chip-row">
          <button v-for="w in QUICK_WEEK_OPTIONS" :key="w" :class="values.plan_weeks === w ? 'choice-chip choice-chip-active' : 'choice-chip'" :disabled="busy" @click="updateValue('plan_weeks', w)">{{ w }} 周</button>
        </view>
        <text class="body spaced">{{ endDate ? '预计结束日期：' + endDate : '选择开始日期与周数后显示结束日' }}</text>
        <button class="primary" :disabled="busy" @click="step = 2">下一步：确认训练基础</button>
      </view>

      <!-- Step 2: Training Basis -->
      <view v-if="step === 2" class="card">
        <text class="item-title">第 2 步 · 个人训练基础</text>
        <view v-if="context != null" class="basis-box">
          <text class="body">近四周记录平均周跑量：{{ context.suggestions.recent_4w_avg_mileage_km != null ? metric(context.suggestions.recent_4w_avg_mileage_km, ' km') : '暂无完整统计' }}</text>
          <text class="muted">统计截至 {{ context.as_of_date }}；未知周不按 0 处理。</text>
          <text v-for="item in context.runner_facts.training?.limitations || []" :key="item" class="muted">{{ item }}</text>
          <button v-if="hasSuggestions" class="secondary" :disabled="busy" @click="acceptSuggestions">采用自动建议跑量（替换表单对应值）</button>
        </view>
        <RunnerForm class="runner-form-host" :fields="basisStepFields" :values="values" :disabled="busy" @update="updateValue" @fieldFocus="keyboard.onFocus" @fieldBlur="keyboard.onBlur" @keyboardChange="keyboard.onKeyboardHeightChange" />
        <button class="quiet-action" :disabled="busy" @click="copyCurrentToAvg">将当前周跑量同步至近 4 周平均</button>
        <view class="cta-row">
          <button class="secondary cta-half" :disabled="busy" @click="step = 1">上一步</button>
          <button class="primary cta-half-last" :disabled="busy" @click="step = 3">下一步：每周安排</button>
        </view>
      </view>

      <!-- Step 3: Weekly Schedule + Collapsed Advanced -->
      <view v-if="step === 3" class="card">
        <text class="item-title">第 3 步 · 每周训练安排</text>
        <text class="field-label">每周可训练天数</text>
        <view class="chip-row">
          <button v-for="d in dayCounts" :key="d" :class="values.available_training_days_per_week === d ? 'choice-chip choice-chip-active' : 'choice-chip'" :disabled="busy" @click="updateValue('available_training_days_per_week', d)">{{ d }} 天</button>
        </view>
        <text class="field-label">强度风格</text>
        <view class="chip-row">
          <button v-for="styleOpt in styleOptions" :key="styleOpt.value" :class="values.intensity_style === styleOpt.value ? 'choice-chip choice-chip-active' : 'choice-chip'" :disabled="busy" @click="updateValue('intensity_style', styleOpt.value)">{{ styleOpt.label }}</button>
        </view>

        <view class="collapse-toggle" role="button" @click="advancedOpen = !advancedOpen">
          <text class="collapse-toggle-text">高级设置（选填：PB、休息日、每日时间）</text>
          <text class="collapse-toggle-caret">{{ advancedOpen ? '⌃' : '⌄' }}</text>
        </view>
        <view v-if="advancedOpen" class="advanced-section">
          <text class="field-label">快速选择固定休息日</text>
          <view class="chip-row">
            <button v-for="day in WEEKDAYS" :key="day" :class="selectedRestDays.includes(day) ? 'choice-chip choice-chip-teal' : 'choice-chip'" :disabled="busy" @click="toggleRestDay(day)">{{ day }}</button>
          </view>
          <RunnerForm class="runner-form-host" :fields="values.training_goal_type === 'race' ? [...racePlanFields, ...advancedPlanFields] : advancedPlanFields" :values="values" :disabled="busy" @update="updateValue" @fieldFocus="keyboard.onFocus" @fieldBlur="keyboard.onBlur" @keyboardChange="keyboard.onKeyboardHeightChange" />
          <text class="field-label">每日可用时间（分钟，选填）</text>
          <RunnerForm class="runner-form-host" :fields="dailyFields" :values="daily" :disabled="busy" @update="updateDaily" @fieldFocus="keyboard.onFocus" @fieldBlur="keyboard.onBlur" @keyboardChange="keyboard.onKeyboardHeightChange" />
        </view>

        <text class="body spaced">{{ endDate ? '计划范围：' + values.plan_start_date + ' 至 ' + endDate + '（' + values.plan_weeks + ' 周）' : '请在第 1 步确认开始日期与周数' }}</text>
        <text v-if="values.training_goal_type === 'race' && values.target_race_date && endDate && endDate > values.target_race_date" class="notice-text">结束日晚于赛事日期，请核对开始日与周数；最终可行性由服务器校验。</text>

        <view v-if="error" class="inline-error-box"><text class="error-text">{{ error }}</text></view>
        <view class="cta-row">
          <button class="secondary cta-half" :disabled="busy" @click="step = 2">上一步</button>
          <button class="primary cta-half-last" :disabled="busy || loading || !quota?.can_generate || isJobRunning" @click="assess">检查并预览生成请求</button>
        </view>
      </view>

      <view v-if="error && step !== 3" class="inline-error-box"><text class="error-text">{{ error }}</text></view>

      <view v-if="assessment != null" class="notice">
        <text class="item-title">生成前确认</text>
        <text class="body">{{ values.training_goal_type === 'regular_training' ? '规律训练' : '备赛目标' }} · 开始 {{ values.plan_start_date }} · {{ values.plan_weeks }} 周 · 每周 {{ values.available_training_days_per_week }} 天</text>
        <text v-for="issue in assessment.feasibility" :key="issue.code" class="notice-text">{{ issue.message }}</text>
        <text class="notice-text">将消耗模型调用，仍受额度与规则校验；不会自动应用正式计划。</text>
        <button class="primary" :disabled="busy || !quota?.can_generate || isJobRunning" @click="generate">{{ isJobRunning ? '正在生成草稿…' : busy ? '正在提交…' : '确认生成草稿' }}</button>
      </view>

      <text class="section-title">我的草稿</text>
      <view v-for="item in drafts" :key="item.id" class="card" @click="selectDraft(item.id)">
        <text class="item-title">{{ item.title }} →</text>
        <text class="muted">{{ item.start_date }} — {{ item.end_date }} · {{ item.status === 'draft' ? '待确认' : item.status === 'accepted' ? '已应用' : '已拒绝' }}</text>
      </view>
      <text v-if="!loading && drafts.length === 0" class="muted">暂无草稿。</text>

      <view v-if="draft != null" class="card">
        <text class="item-title">{{ draft.title }}</text>
        <view v-if="draft.versions?.length" class="spaced">
          <text class="item-title">草稿版本 · 草稿 #{{ draft.id }}</text>
          <text v-if="draft.is_current_version === false" class="muted">当前查看历史版本，请选择最新版本继续确认。</text>
          <button v-for="version in draft.versions" :key="version.draft_id" class="secondary"
            :disabled="version.draft_id === draft.id || busy" @click="selectDraft(version.draft_id)">
            第 {{ version.number }} 版<text v-if="version.start_date"> · {{ version.start_date }} 至 {{ version.end_date }} · {{ version.changed_workout_count }} 课次变动</text>
          </button>
        </view>
        <text class="body">{{ draft.summary }}</text>
        <text v-if="draft.target_race_name" class="body">目标赛事：{{ draft.target_race_name }}</text>
        <text v-if="knowledgeNotice" class="notice-text spaced">{{ knowledgeNotice }}</text>
        <view v-if="draft.prescription_validation != null" class="spaced">
          <text class="item-title">训练处方校验</text>
          <text class="muted">{{ draft.prescription_validation!.status === 'STRUCTURED_CHECKED' ? '已校验结构化分段和数值' : '部分文字课表的分段尚待核对' }}</text>
          <text v-for="(week,index) in draft.prescription_validation!.weeks" :key="index" class="body">{{ week.block_name || ('第 '+(index+1)+' 周') }} · {{ week.planned_distance_km == null ? '距离未估算' : week.planned_distance_km + ' km' }} {{ week.distance_kind === 'ESTIMATED' ? '（估算）' : week.distance_kind === 'UNKNOWN' && week.planned_distance_km != null ? '（分段待核对）' : '' }} · {{ week.training_days }} 天 / {{ week.training_sessions }} 次</text>
        </view>
        <text v-for="risk in draft.risk_notes || []" :key="risk" class="error-text spaced">{{ risk }}</text>
        <view v-for="workout in draft.workouts" :key="workout.workout_date + ':' + workout.sort_order" class="spaced">
          <text class="body">{{ workout.workout_date }} · {{ metric(workout.planned_distance_km, ' km') }}{{ workout.prescription_totals?.distance_m.kind === 'ESTIMATED' ? '（估算）' : '' }}</text>
          <text class="muted">{{ workout.planned_content }}</text>
        </view>
        <button class="secondary" :disabled="busy" @click="platform.navigate('/pages/workspace/exports?draft_id=' + draft.id)">导出这份草稿</button>
        <view v-if="draft.status === 'draft' && draft.is_current_version !== false">
          <button class="secondary" :disabled="busy" @click="prepareApply(false)">保存为正式周期，暂不启用</button>
          <button class="primary" :disabled="busy" @click="prepareApply(true)">应用并启用（需再次确认）</button>
        </view>
        <button v-if="draft.status === 'draft' && draft.is_current_version !== false" class="quiet-action" :disabled="busy" @click="rejectConfirm = true">拒绝这份草稿</button>
      </view>

      <view v-if="applyConfirm" class="notice">
        <text class="item-title">确认应用 {{ draft?.title }}</text>
        <text v-if="applicationPreview" class="body">第 {{ applicationPreview.version }} 版 · {{ applicationPreview.start_date }} 至 {{ applicationPreview.end_date }} · {{ applicationPreview.workout_count }} 堂训练</text>
        <text v-if="applicationPreview?.requires_risk_confirmation" class="body">{{ applicationPreview.risk_message }}</text>
        <text class="body">{{ activate ? '启用新周期可能结束当前活跃周期；服务器将检查日期冲突和训练规则。' : '将创建未启用的正式周期，当前周期不切换。' }}</text>
        <text class="error-text">请先阅读上方全部课表及风险提示。</text>
        <button class="secondary" :disabled="busy" @click="highConfirmed = !highConfirmed">{{ highConfirmed ? '已确认阅读风险提示 ✓' : '点击确认已阅读全部风险提示' }}</button>
        <button class="primary" :disabled="busy || !highConfirmed" @click="applyDraft">确认应用</button>
        <button class="secondary" :disabled="busy" @click="applyConfirm = false; applicationPreview = null">取消</button>
      </view>

      <view v-if="rejectConfirm" class="notice">
        <text class="item-title">确认拒绝草稿</text>
        <text class="body">拒绝后不会将这份草稿应用到正式课表。此操作不会删除训练日志。</text>
        <button class="primary" :disabled="busy" @click="rejectDraft">确认拒绝</button>
        <button class="secondary" :disabled="busy" @click="rejectConfirm = false">取消</button>
      </view>

      <view :style="{ height: keyboard.state.spacerHeight + 'px' }" />
    </view>
  </scroll-view>
</template>
<script setup lang="ts">
// #ifdef H5
import DesktopNav from '../../components/common/DesktopNav.vue'
// #endif
import { useTheme } from '../../services/theme'
import { useKeyboardAvoidance } from '../../services/keyboard'
import { ref, computed } from 'vue'
import { onLoad, onShow, onHide, onUnload } from '@dcloudio/uni-app'
import { api, auth, requireAuth, platform } from '../../services/runtime'
import { PageScope } from '../../services/page-scope'
import {
  WEEKDAYS, RACE_DISTANCES, RACE_DISTANCE_LABELS, QUICK_WEEK_OPTIONS,
  goalStepFields, basisStepFields, racePlanFields, advancedPlanFields, planPayload, planEnd, planKnowledgeNotice, type PlanKnowledgeStatus,
} from '../../domain/plan-form'
import { positiveId } from '../../domain/runner-workspace'
import type { FormField } from '../../domain/runner-workspace'
import { metric } from '../../utils/display'
import RunnerForm from '../../components/common/RunnerForm.vue'
import StatePanel from '../../components/common/StatePanel.vue'

interface Context { as_of_date: string; timezone: string; suggestions: Record<string, number>; runner_facts: { training?: { limitations: string[] } }; feasibility: Array<{ code: string; message: string }> }
interface Draft {
  id: number
  is_current_version?: boolean
  versions?: Array<{ draft_id: number; number: number; start_date?: string | null; end_date?: string | null; changed_workout_count: number }>
  title: string
  start_date: string
  end_date: string
  status: string
  summary?: string
  target_race_name?: string | null
  knowledge_retrieval_status?: PlanKnowledgeStatus | null
  risk_notes?: string[]
  prescription_validation?: { status: string; weeks: Array<{ block_name: string | null; planned_distance_km: number | null; training_days: number; training_sessions: number; distance_kind?: string }> }
  workouts?: Array<{ workout_date: string; planned_content: string; planned_distance_km: number | null; sort_order: number; prescription_totals?: { distance_m: { kind: string } } }>
}
interface JobRead { job_id: number; status: 'pending' | 'running' | 'success' | 'failed' | 'cancelled'; draft_id: number | null; error_code: string | null; error_message: string | null; cached?: boolean; progress_percent?: number | null; progress_stage?: string | null; progress_message?: string | null }

const POLL_INTERVAL_MS = 2500
const dayCounts = ['1', '2', '3', '4', '5', '6', '7']
const styleOptions = [{ value: 'conservative', label: '保守' }, { value: 'standard', label: '标准' }, { value: 'aggressive', label: '积极' }]

function defaultValues(): Record<string, string> {
  return {
    training_goal_type: 'race',
    goal_description: '',
    runner_level: 'intermediate',
    available_training_days_per_week: '4',
    target_distance: 'half_marathon',
    plan_weeks: '8',
    intensity_style: 'standard',
    include_pace_guidance: 'true',
    can_double_run: 'false',
    fixed_rest_days: '',
  }
}

const step = ref(1)
const advancedOpen = ref(false)
const context = ref<Context | null>(null)
const assessment = ref<Context | null>(null)
const quota = ref<{ remaining_count: number; can_generate: boolean } | null>(null)
const drafts = ref<Draft[]>([])
const draft = ref<Draft | null>(null)
const knowledgeNotice = computed(() => planKnowledgeNotice(draft.value?.knowledge_retrieval_status))
const activeJob = ref<JobRead | null>(null)
const values = ref<Record<string, string>>(defaultValues())
const daily = ref<Record<string, string>>({})
const dailyFields: FormField[] = WEEKDAYS.map(day => ({ key: day, label: day, kind: 'number', integer: true, min: 0, max: 600 }))
const endDate = computed(() => planEnd(values.value))
const hasSuggestions = computed(() => Boolean(context.value && (context.value.suggestions.current_weekly_mileage_km != null || context.value.suggestions.recent_4w_avg_mileage_km != null)))
const selectedRestDays = computed(() => (values.value.fixed_rest_days || '').split(/[,，]/).map(item => item.trim()).filter(Boolean))
const isJobRunning = computed(() => activeJob.value?.status === 'pending' || activeJob.value?.status === 'running')
const jobStatusTitle = computed(() => {
  const s = activeJob.value?.status
  if (s === 'pending') return '任务已提交 · 排队中'
  if (s === 'running') return '正在生成并校验课表'
  if (s === 'success') return activeJob.value?.cached ? '已复用近期相同草稿' : '草稿已生成'
  if (s === 'failed') return '本次生成未完成'
  if (s === 'cancelled') return '生成已取消'
  return ''
})
const jobProgressPercent = computed(() => {
  const p = activeJob.value?.progress_percent
  return typeof p === 'number' ? Math.max(0, Math.min(100, Math.round(p))) : activeJob.value?.status === 'pending' ? 5 : 15
})
const jobStatusMessage = computed(() => {
  const job = activeJob.value
  if (!job) return ''
  if (job.status === 'pending' || job.status === 'running') {
    return job.progress_message || (job.status === 'pending' ? '等待服务端开始处理。' : '正在生成并校验课表。')
  }
  if (job.status === 'success') return '草稿已就绪，请预览并确认后应用。'
  if (job.status === 'cancelled') return '已取消，未保存新草稿。'
  return job.error_message || '生成失败或超时，未扣除成功生成额度。'
})

const loading = ref(false), busy = ref(false), error = ref(''), loadError = ref(''), notice = ref(''), activatedNotice = ref('')
const applyConfirm = ref(false), activate = ref(false), highConfirmed = ref(false), rejectConfirm = ref(false), pollPaused = ref(false)
const scope = new PageScope(() => auth.epoch())
const keyboard = useKeyboardAvoidance()
let frozen: Record<string, unknown> | null = null
let lastSubmittedPayload: Record<string, unknown> | null = null
let pollTimer: ReturnType<typeof setTimeout> | null = null
let pendingOpenDraftId: number | null = null
let pollFailures = 0
let pollVersion = 0
let openJobId: number | null = null
const cancellingJob = ref(false)

function clearPollTimer(): void {
  if (pollTimer !== null) { clearTimeout(pollTimer); pollTimer = null }
}
function invalidate(): void {
  assessment.value = null; frozen = null; applyConfirm.value = false; rejectConfirm.value = false; activatedNotice.value = ''
}
function updateGoal(event: Event) {
  updateValue('goal_description', (event as CustomEvent<{value:string}>).detail?.value ?? (event.target as HTMLInputElement).value)
}
function updateValue(key: string, value: string): void {
  const next: Record<string, string> = { ...values.value, [key]: value }
  if (key === 'training_goal_type') {
    if (value === 'regular_training') next.target_distance = ''
    else if (!next.target_distance) next.target_distance = 'half_marathon'
  }
  values.value = next; invalidate()
}
function updateDaily(key: string, value: string): void {
  daily.value = { ...daily.value, [key]: value }; invalidate()
}
function toggleRestDay(day: string): void {
  const current = selectedRestDays.value
  const next = current.includes(day) ? current.filter(item => item !== day) : [...current, day]
  updateValue('fixed_rest_days', next.join(','))
}
function copyCurrentToAvg(): void {
  if (!values.value.current_weekly_mileage_km?.trim()) return
  updateValue('recent_4w_avg_mileage_km', values.value.current_weekly_mileage_km.trim())
}
function acceptSuggestions(): void {
  if (!context.value) return
  for (const key of ['current_weekly_mileage_km', 'recent_4w_avg_mileage_km']) {
    const value = context.value.suggestions[key]
    if (value != null) values.value = { ...values.value, [key]: String(value) }
  }
  invalidate()
  notice.value = '表单跑量已替换为记录推导值，可继续手动修改；不将其视作完整同步证明。'
}
function dismissJob(): void {
  clearPollTimer()
  pollPaused.value = false
  pollFailures = 0
  activeJob.value = null
}

function manualRefreshJob(): void {
  if (!activeJob.value) return
  pollPaused.value = false
  pollFailures = 0
  error.value = ''
  void pollJob(activeJob.value.job_id, pollVersion || scope.begin())
}

function schedulePoll(jobId: number, version: number, delayMs = POLL_INTERVAL_MS): void {
  clearPollTimer()
  pollVersion = version
  pollTimer = setTimeout(() => { void pollJob(jobId, version) }, delayMs)
}

async function pollJob(jobId: number, version: number): Promise<void> {
  if (!scope.current(version)) return
  try {
    const job = await scope.wait(api.get<JobRead>('/ai-plan/jobs/' + positiveId(jobId)))
    if (!scope.current(version)) return
    pollFailures = 0
    pollPaused.value = false
    activeJob.value = job
    if (job.status === 'pending' || job.status === 'running') {
      schedulePoll(jobId, version)
      return
    }
    clearPollTimer()
    if (job.status === 'success' && job.draft_id != null) {
      notice.value = '草稿已生成。'
      await refreshDraftsAndQuota(version)
      if (scope.current(version)) await selectDraft(job.draft_id)
    } else if (job.status === 'failed') {
      error.value = job.error_message || '生成未完成，请核对提示后重试。'
      await refreshDraftsAndQuota(version)
    }
  } catch {
    if (!scope.current(version)) return
    if (openJobId === jobId && activeJob.value == null) {
      loadError.value = '无法读取这项训练草稿任务，可重试。'
      return
    }
    pollFailures += 1
    if (pollFailures <= 5) {
      const backoff = pollFailures === 1 ? 2500 : pollFailures <= 3 ? 4000 : 6000
      schedulePoll(jobId, version, backoff)
      return
    }
    pollPaused.value = true
    error.value = '网络波动导致进度查询暂停，可点击“刷新任务状态”继续查看。'
    clearPollTimer()
  }
}

async function refreshDraftsAndQuota(version: number): Promise<void> {
  const results = await Promise.allSettled([
    scope.wait(api.get<typeof quota.value>('/ai-plan/quota')),
    scope.wait(api.get<Draft[]>('/ai-plan/drafts')),
  ])
  if (!scope.current(version)) return
  if (results[0].status === 'fulfilled') quota.value = results[0].value
  if (results[1].status === 'fulfilled') drafts.value = results[1].value
}

async function cancelGeneration(): Promise<void> {
  const job = activeJob.value
  if (!job || cancellingJob.value) return
  cancellingJob.value = true
  clearPollTimer()
  const version = scope.begin()
  try {
    const result = await scope.wait(api.post<JobRead>('/ai-plan/jobs/' + positiveId(job.job_id) + '/cancel', {}))
    if (!scope.current(version)) return
    activeJob.value = result
    if (result.status === 'success' && result.draft_id != null) await selectDraft(result.draft_id)
  } catch (cause) {
    if (!scope.current(version)) return
    error.value = cause instanceof Error ? cause.message : '取消失败，请重试。'
    schedulePoll(job.job_id, version)
  } finally {
    cancellingJob.value = false
  }
}

async function checkLatestJob(version: number): Promise<void> {
  try {
    const latest = await scope.wait(api.get<JobRead | null>('/ai-plan/jobs/latest'))
    if (!scope.current(version) || latest == null) return
    if (latest.status === 'pending' || latest.status === 'running') {
      activeJob.value = latest
      schedulePoll(latest.job_id, version)
    }
  } catch { /* Optional recovery check for older backends. */ }
}

async function load(): Promise<void> {
  clearPollTimer()
  const version = scope.begin()
  loading.value = true; busy.value = false; error.value = ''; loadError.value = ''
  context.value = null; quota.value = null; drafts.value = []; rejectConfirm.value = false
  try {
    if (!await requireAuth() || !scope.current(version)) return
    const results = await Promise.allSettled([
      scope.wait(api.get<Context>('/ai-plan/context')),
      scope.wait(api.get<typeof quota.value>('/ai-plan/quota')),
      scope.wait(api.get<Draft[]>('/ai-plan/drafts')),
    ])
    if (!scope.current(version)) return
    if (results[0].status === 'fulfilled') {
      context.value = results[0].value
      if (!values.value.plan_start_date && results[0].value.as_of_date) {
        values.value = { ...values.value, plan_start_date: results[0].value.as_of_date }
      }
    }
    if (results[1].status === 'fulfilled') quota.value = results[1].value
    if (results[2].status === 'fulfilled') drafts.value = results[2].value
    if (results.some(result => result.status === 'rejected')) {
      loadError.value = '部分资料读取失败，可重试；未读取到额度时禁止发起生成。'
    }
    if (openJobId != null && pendingOpenDraftId == null) await pollJob(openJobId, version)
    else await checkLatestJob(version)
    if (pendingOpenDraftId != null && scope.current(version)) {
      const target = pendingOpenDraftId
      pendingOpenDraftId = null
      loading.value = false
      await selectDraft(target)
    }
  } catch (e) {
    if (scope.current(version)) loadError.value = e instanceof Error ? e.message : '读取失败'
  } finally {
    if (scope.current(version)) loading.value = false
  }
}

async function assess(): Promise<void> {
  if (busy.value || isJobRunning.value) return
  const version = scope.begin()
  busy.value = true; error.value = ''; invalidate()
  try {
    if (!await requireAuth() || !scope.current(version)) return
    const payload = planPayload(values.value, daily.value)
    const result = await scope.wait(api.post<Context>('/ai-plan/context/assess', payload))
    if (scope.current(version)) { assessment.value = result; frozen = payload }
  } catch (e) {
    if (scope.current(version)) error.value = e instanceof Error ? e.message : '检查失败'
  } finally {
    if (scope.current(version)) busy.value = false
  }
}

async function submitJob(payload: Record<string, unknown>): Promise<void> {
  if (busy.value || isJobRunning.value || !quota.value?.can_generate) return
  const version = scope.begin()
  busy.value = true; error.value = ''; lastSubmittedPayload = payload
  try {
    if (!await requireAuth() || !scope.current(version)) return
    const job = await scope.wait(api.post<JobRead>('/ai-plan/jobs', payload))
    if (!scope.current(version)) return
    invalidate()
    activeJob.value = job
    if (job.status === 'success' && job.draft_id != null) {
      notice.value = job.cached ? '已复用 24 小时内相同条件的草稿。' : '草稿已生成，尚未应用。'
      await refreshDraftsAndQuota(version)
      await selectDraft(job.draft_id)
    } else if (job.status === 'pending' || job.status === 'running') {
      schedulePoll(job.job_id, version)
    } else if (job.status === 'failed') {
      error.value = job.error_message || '生成未完成'
    }
  } catch (e) {
    if (scope.current(version)) {
      error.value = (e instanceof Error ? e.message : '生成请求未完成') + '。请先核对草稿列表，避免重复提交。'
    }
  } finally {
    if (scope.current(version)) busy.value = false
  }
}

async function generate(): Promise<void> {
  if (frozen == null || assessment.value == null) return
  await submitJob(frozen)
}

async function retryFailed(): Promise<void> {
  if (lastSubmittedPayload == null) { activeJob.value = null; return }
  await submitJob(lastSubmittedPayload)
}

async function selectDraft(id: number): Promise<void> {
  if (busy.value) return
  const version = scope.begin()
  loading.value = true; draft.value = null; applyConfirm.value = false; applicationPreview.value = null; rejectConfirm.value = false
  try {
    if (!await requireAuth() || !scope.current(version)) return
    const result = await scope.wait(api.get<Draft>('/ai-plan/drafts/' + positiveId(id)))
    if (scope.current(version)) draft.value = result
  } catch (e) {
    if (scope.current(version)) error.value = e instanceof Error ? e.message : '读取失败'
  } finally {
    if (scope.current(version)) loading.value = false
  }
}

interface ApplicationPreview {
  approval_token: string; version: number; start_date: string; end_date: string
  workout_count: number; requires_risk_confirmation: boolean; risk_message: string
}
interface ApplicationResult { cycle_id: number; activated: boolean; workout_count?: number | null }
const applicationPreview = ref<ApplicationPreview | null>(null)

async function prepareApply(enabled: boolean): Promise<void> {
  if (busy.value || draft.value?.status !== 'draft' || draft.value.is_current_version === false) return
  const id = draft.value.id, version = scope.begin()
  busy.value = true; error.value = ''; applicationPreview.value = null
  try {
    if (!await requireAuth() || !scope.current(version)) return
    const preview = await scope.wait(api.post<ApplicationPreview>('/ai-plan/drafts/' + positiveId(id) + '/apply-preview', { activate: enabled }))
    if (!scope.current(version)) return
    applicationPreview.value = preview
    activate.value = enabled; highConfirmed.value = false; applyConfirm.value = true
  } catch (e) {
    if (scope.current(version)) error.value = e instanceof Error ? e.message : '读取应用预览失败'
  } finally {
    if (scope.current(version)) busy.value = false
  }
}

async function applyDraft(): Promise<void> {
  if (busy.value || !applyConfirm.value || !highConfirmed.value || !applicationPreview.value || draft.value?.status !== 'draft') return
  const id = draft.value.id
  const token = applicationPreview.value.approval_token
  const version = scope.begin()
  busy.value = true; error.value = ''
  try {
    if (!await requireAuth() || !scope.current(version)) return
    const base = '/ai-plan/drafts/' + positiveId(id)
    let result: ApplicationResult
    try {
      result = await scope.wait(api.post<ApplicationResult>(base + '/apply?confirm_high=true', { activate: activate.value, approval_token: token }))
    } catch (cause) {
      if (!scope.current(version)) return
      const receipt = await scope.wait(api.get<ApplicationResult | null>(base + '/apply-receipt')).catch(() => null)
      if (!receipt || receipt.activated !== activate.value) throw cause
      result = receipt
    }
    if (scope.current(version)) {
      applyConfirm.value = false
      activatedNotice.value = (result.activated ? '计划已启用。' : '正式周期已保存，暂不启用。') + `已核对 ${result.workout_count ?? 0} 堂日历训练。`
      await refreshDraftsAndQuota(version)
      if (scope.current(version)) { busy.value = false; await selectDraft(id) }
    }
  } catch (e) {
    if (scope.current(version)) error.value = (e instanceof Error ? e.message : '应用失败') + '。请重新读取草稿和周期状态。'
  } finally {
    if (scope.current(version)) busy.value = false
  }
}

async function rejectDraft(): Promise<void> {
  if (busy.value || !rejectConfirm.value || draft.value?.status !== 'draft') return
  const id = draft.value.id
  const version = scope.begin()
  busy.value = true; error.value = ''
  try {
    if (!await requireAuth() || !scope.current(version)) return
    await scope.wait(api.post('/ai-plan/drafts/' + positiveId(id) + '/reject', {}))
    if (scope.current(version)) {
      rejectConfirm.value = false; notice.value = '草稿已拒绝，正式计划未修改。'
      await load(); await selectDraft(id)
    }
  } catch (e) {
    if (scope.current(version)) {
      rejectConfirm.value = false
      error.value = (e instanceof Error ? e.message : '拒绝未完成') + '。请先重新读取草稿状态。'
    }
  } finally {
    if (scope.current(version)) busy.value = false
  }
}

function hide(): void {
  clearPollTimer(); pollPaused.value = false; pollFailures = 0; keyboard.reset(); scope.stop()
  rejectConfirm.value = false; context.value = null; assessment.value = null; quota.value = null
  draft.value = null; drafts.value = []; activeJob.value = null; frozen = null
  lastSubmittedPayload = null; applyConfirm.value = false; applicationPreview.value = null; busy.value = false
  values.value = defaultValues(); daily.value = {}
}

onLoad((query = {}) => {
  if (query.job_id) {
    try { openJobId = positiveId(query.job_id) } catch { openJobId = null }
  }
  if (query.draft_id) {
    try { pendingOpenDraftId = positiveId(query.draft_id) } catch { pendingOpenDraftId = null }
  }
})
onShow(() => { void load() })
onHide(hide)
onUnload(hide)
const themeClass = useTheme()
</script>

<style scoped>
.basis-box { padding: 12px; border-radius: 10px; background-color: var(--tone-soft); border: 1px solid; border-color: var(--tone-line); margin-bottom: 10px; }
.advanced-section { padding-top: 8px; }
.job-status-card { border-left-width: 3px; border-left-color: var(--tone-brand); background-color: var(--tone-blue-soft); }
.job-progress-wrap { display: flex; flex-direction: row; align-items: center; gap: 10px; margin: 10px 0 8px; }
.job-progress-track { flex: 1; height: 8px; border-radius: 999px; background-color: var(--tone-soft); overflow: hidden; }
.job-progress-fill { height: 100%; border-radius: 999px; background-color: var(--tone-brand); }
.job-progress-pct { font-size: 13px; font-weight: 700; color: var(--tone-brand); min-width: 36px; text-align: right; }
</style>
