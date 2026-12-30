<template>
  <div class="page-stack ai-plan-page">
    <Transition name="generation-mask">
      <div v-if="generating" class="generation-overlay" role="status" aria-live="polite">
        <div class="generation-panel">
          <div class="generation-header">
            <div class="generation-copy">
              <h3>正在生成课表草稿</h3>
              <p class="generation-elapsed">已用时 {{ elapsedSeconds }} 秒</p>
            </div>
            <span class="generation-badge">{{ currentStageLabel }}</span>
          </div>
          <div
            v-if="serverProgressPercent !== null"
            class="generation-progress-track"
            role="progressbar"
            :aria-valuenow="serverProgressPercent"
            aria-valuemin="0"
            aria-valuemax="100"
            :aria-label="generationStatusText"
          >
            <div class="generation-progress-fill" :style="{ width: `${serverProgressPercent}%` }" />
          </div>
          <div v-else class="gl-refresh-bar" role="status" :aria-label="generationStatusText" />
          <p class="generation-stage-text">{{ generationStatusText }}</p>
          <div class="generation-steps" aria-label="生成阶段">
            <div
              v-for="stage in generationStages"
              :key="stage.key"
              class="generation-step"
              :class="{ 'is-done': isStageDone(stage.key), 'is-active': isStageActive(stage.key) }"
            >
              <span class="generation-step-dot" />
              <span>{{ stage.label }}</span>
            </div>
          </div>
          <div class="generation-meta">
            <span>任务在服务端异步执行，完成后自动打开完整课表预览</span>
            <el-button size="small" :disabled="!activeJobId || cancellingJob" @click="cancelGeneration">取消生成</el-button>
          </div>
        </div>
      </div>
    </Transition>

    <PageHeader title="AI 课表草稿生成器" subtitle="AI 生成内容仅作为训练计划草稿，请结合自身恢复、伤病和实际训练反馈调整。">
      <template #actions>
        <div class="quota-box">
          <span>{{ quota?.model_name || "deepseek-v4-flash" }}</span>
          <strong>今日剩余 {{ quota?.remaining_count ?? "-" }} 次</strong>
          <em>冷却 {{ quota?.cooldown_seconds ?? 60 }} 秒</em>
        </div>
      </template>
    </PageHeader>

    <section class="panel plan-context-panel" aria-label="训练基础">
      <div class="context-bar">
        <div class="context-title-group">
          <h3>训练基础</h3>
          <span v-if="planContext" class="context-meta-inline">
            统计截至 {{ planContext.as_of_date }} · 同步：{{ formatSyncStatus(planContext.runner_facts.last_sync_status) }}
          </span>
        </div>
        <div class="context-bar-actions">
          <el-button
            v-if="planContext"
            size="small"
            :disabled="!Object.keys(acceptedMileage(planContext)).length || generating"
            @click="acceptContextMileage"
          >
            采用统计跑量到表单
          </el-button>
          <el-button
            v-if="previousMileageSnapshot"
            size="small"
            link
            type="primary"
            :disabled="generating"
            @click="restorePreviousMileage"
          >
            恢复填前数值
          </el-button>
          <el-button size="small" :loading="contextLoading" :disabled="generating" @click="loadRunnerContext">
            {{ planContext ? "重新获取" : "获取训练基础" }}
          </el-button>
        </div>
      </div>
      <template v-if="planContext">
        <div class="context-metrics">
          <div><span>近4周均跑量</span><strong>{{ trainingBasis?.recent_4w_avg_recorded_km ?? "未知" }} km/周</strong></div>
          <div><span>训练频率</span><strong>{{ trainingBasis?.training_days_per_week_28d ?? "未知" }} 天/周</strong></div>
          <div><span>最长单次</span><strong>{{ trainingBasis?.longest_recorded_activity?.distance_km ?? "未知" }} km</strong></div>
          <div><span>近28天记录</span><strong>{{ trainingBasis?.recent_28d_record_count ?? "未知" }} 条</strong></div>
        </div>
        <p v-if="!trainingBasis?.complete_for_recorded_data || trainingBasis?.recent_4w_avg_recorded_km === null" class="context-warning context-warning-compact">
          训练基础部分缺失：未记录周不按零处理，待关联或缺失距离不用于完整跑量推断。
        </p>
        <div class="context-footer">
          <el-checkbox v-model="form.use_training_context" :disabled="generating">
            生成时结合已有训练数据
          </el-checkbox>
          <details class="context-details">
            <summary>查看数据详情与统计限制</summary>
            <div class="context-details-body">
              <p class="form-help">
                日志更新：{{ formatContextTimestamp(trainingBasis?.last_record_updated_at) }} ·
                最近成功同步：{{ formatContextTimestamp(planContext.runner_facts.last_sync_at) }} ·
                同步状态：{{ formatSyncStatus(planContext.runner_facts.last_sync_status) }}
              </p>
              <p v-for="item in planContext.runner_facts.performances || []" :key="item.distance + item.updated_at" class="form-help">
                已保存自述成绩：{{ formatDistanceLabel(item.distance) }} · {{ formatResult(item.result_seconds) }}（非设备验证比赛成绩）
              </p>
              <p v-if="!planContext.runner_facts.performances?.length" class="form-help">暂无已保存成绩，可在表单中补充自述成绩。</p>
              <p v-if="planContext.runner_facts.recovery?.missing_fields?.length" class="form-help">
                恢复缺口：{{ planContext.runner_facts.recovery.missing_fields.map(formatRecoveryField).join("、") }}。缺少单项指标不影响制定计划。
              </p>
              <p v-for="text in trainingBasis?.limitations || []" :key="text" class="form-help">{{ text }}</p>
            </div>
          </details>
        </div>
      </template>
      <template v-else>
        <p v-if="contextError" class="context-warning context-warning-compact">{{ contextError }}。仍可手动填写；关闭“生成时结合已有训练数据”后可使用纯表单生成。</p>
        <div class="context-footer">
          <el-checkbox v-model="form.use_training_context" :disabled="generating">
            生成时结合已有训练数据
          </el-checkbox>
        </div>
      </template>
      <div v-if="assessment" class="context-assessment"><h4>生成前检查</h4><p v-for="issue in assessment.feasibility" :key="issue.code" :class="{'context-warning':issue.severity==='error'}">{{ issue.message }}</p></div>
    </section>

    <section v-if="currentDraft?.versions?.length" class="panel">
      <h3>草稿版本 · 草稿 #{{ currentDraft.id }}</h3>
      <p v-if="currentDraft.is_current_version === false">当前查看的是历史版本。请选择最新版本继续确认。</p>
      <el-button v-for="version in currentDraft.versions" :key="version.draft_id"
        :disabled="version.draft_id === currentDraft.id || loadingDraftDetail" @click="viewDraft(version.draft_id)">
        第 {{ version.number }} 版<span v-if="version.start_date"> · {{ version.start_date }} 至 {{ version.end_date }} · {{ version.changed_workout_count }} 课次变动</span>
      </el-button>
    </section>
    <!-- Draft Detail Loading Skeleton -->
    <section v-if="loadingDraftDetail" class="panel preview-skeleton-card" aria-label="正在加载课表">
      <div class="gl-skeleton preview-skel-title" />
      <div class="gl-skeleton preview-skel-line" />
      <div class="preview-skel-kpis">
        <div v-for="n in 4" :key="n" class="gl-skeleton preview-skel-kpi" />
      </div>
      <div class="gl-skeleton preview-skel-week" />
      <div class="gl-skeleton preview-skel-week" />
    </section>

    <!-- Full-Width Draft Schedule Preview Workspace -->
    <AIPlanSchedulePreview
      v-else-if="currentDraft"
      :draft="currentDraft"
      :intensity-style-label="intensityStyleLabel"
      :applying="applying"
      :generating="generating"
      :export-options="exportOptions"
      @apply="apply"
      @back-to-edit="currentDraft = null"
      @regenerate="generate"
      @reject="reject"
      @export="downloadCurrentDraft"
    />

    <!-- Wizard Form (shown cleanly when not previewing a draft) -->
    <section v-else class="ai-wizard-section">
      <article class="panel ai-form-card">
        <div class="panel-head">
          <div>
            <h3>跑者与目标信息</h3>
            <p>硬约束优先；偏好只在约束允许时采用。输入和训练事实快照随本次任务保存。</p>
          </div>
        </div>

        <el-form label-position="top" class="ai-form">
          <nav class="wizard-steps" aria-label="生成计划步骤">
            <button
              type="button"
              class="wizard-step"
              :class="{ 'is-active': wizardStep === 1, 'is-done': wizardStep > 1 }"
              @click="wizardStep = 1"
            >
              <span class="wizard-step__num">1</span>
              <span>目标与周期</span>
            </button>
            <button
              type="button"
              class="wizard-step"
              :class="{ 'is-active': wizardStep === 2, 'is-done': wizardStep > 2 }"
              @click="wizardStep = 2"
            >
              <span class="wizard-step__num">2</span>
              <span>跑量与基础</span>
            </button>
            <button
              type="button"
              class="wizard-step"
              :class="{ 'is-active': wizardStep === 3 }"
              @click="wizardStep = 3"
            >
              <span class="wizard-step__num">3</span>
              <span>伤病与偏好</span>
            </button>
          </nav>

          <!-- Step 1: Goal & Cycle -->
          <div v-show="wizardStep === 1" class="wizard-pane">
            <div class="form-row">
              <el-form-item label="目标距离">
                <el-select v-model="form.target_distance" style="width: 100%">
                  <el-option v-for="item in distanceOptions" :key="item.value" :label="item.label" :value="item.value" />
                </el-select>
              </el-form-item>
              <el-form-item label="目标成绩">
                <el-input
                  v-model="targetResultInput"
                  clearable
                  placeholder="例如 1:55:00 或 50:00"
                  @blur="normalizeTargetResult"
                />
                <div v-if="targetResultParsed.error" class="form-help form-help--err">{{ targetResultParsed.error }}</div>
                <div v-else-if="targetResultParsed.label" class="form-help form-help--accent">已识别为 {{ targetResultParsed.label }}</div>
                <div v-else class="form-help">目标过于激进时，系统会保留目标，但会在计划中提示风险。</div>
              </el-form-item>
            </div>

            <div class="form-row">
              <el-form-item label="目标赛事日期">
                <el-date-picker
                  v-model="form.target_race_date"
                  value-format="YYYY-MM-DD"
                  :disabled-date="disableTargetRaceDate"
                  style="width: 100%"
                  @change="syncWeeksFromRace"
                />
              </el-form-item>
              <el-form-item label="计划开始日期">
                <el-date-picker
                  v-model="form.plan_start_date"
                  value-format="YYYY-MM-DD"
                  :disabled-date="disablePlanStartDate"
                  style="width: 100%"
                  @change="syncWeeksFromRace"
                />
              </el-form-item>
            </div>

            <el-form-item label="计划周数">
              <el-input-number v-model="form.plan_weeks" :min="1" :max="16" style="width: 100%" />
              <div class="form-help">每周从计划开始日起连续计算7天；最后一周可提前截止到比赛日。</div>
              <el-button v-if="form.target_race_date" link type="primary" :disabled="generating" @click="syncWeeksFromRace">按赛事匹配周数</el-button>
            </el-form-item>

            <div class="date-summary" :class="{ invalid: Boolean(dateConstraintError) }">
              <div class="date-summary-main">
                <span class="label">计划结束日</span>
                <strong>{{ planEndDate || "未计算" }}</strong>
              </div>
              <div class="date-summary-meta">
                <span v-if="raceGapText">{{ raceGapText }}</span>
                <span v-if="dateConstraintError">{{ dateConstraintError }}</span>
              </div>
            </div>
          </div>

          <!-- Step 2: Mileage & Fitness Basis -->
          <div v-show="wizardStep === 2" class="wizard-pane">
            <div v-if="autoPrefilled" class="prefill-banner">
              <span>已按近 4 周记录自动预填跑量，可直接修改。</span>
              <el-button link type="primary" :disabled="generating" @click="restorePreviousMileage">恢复默认</el-button>
            </div>

            <div class="form-row">
              <el-form-item label="当前周跑量 km">
                <el-input-number
                  v-model="form.current_weekly_mileage_km"
                  :min="0"
                  :max="300"
                  style="width: 100%"
                  @change="mileageTouched = true; autoPrefilled = false"
                />
                <div class="form-help">请填写你最近能够稳定完成的周跑量，而不是历史最高周跑量。</div>
                <div class="form-help">{{ mileageSource(form.current_weekly_mileage_km,acceptedValues.current_weekly_mileage_km) }}</div>
              </el-form-item>
              <el-form-item label="最近 4 周平均跑量 km">
                <el-input-number
                  v-model="form.recent_4w_avg_mileage_km"
                  :min="0"
                  :max="300"
                  style="width: 100%"
                  @change="mileageTouched = true; autoPrefilled = false"
                />
                <div class="form-help">{{ mileageSource(form.recent_4w_avg_mileage_km,acceptedValues.recent_4w_avg_mileage_km) }}</div>
              </el-form-item>
            </div>

            <div class="form-row">
              <el-form-item label="每周可训练天数">
                <el-input-number v-model="form.available_training_days_per_week" :min="1" :max="7" style="width: 100%" />
              </el-form-item>
              <el-form-item label="近期参考距离">
                <el-select v-model="form.recent_pb_distance" clearable style="width: 100%">
                  <el-option
                    v-for="item in distanceOptions"
                    :key="item.value"
                    :label="item.label"
                    :value="item.value"
                  />
                </el-select>
              </el-form-item>
            </div>

            <el-form-item label="近期参考成绩">
              <el-input
                v-model="recentPbInput"
                clearable
                placeholder="例如 25:00 或 1:52:30"
                @blur="normalizeRecentPb"
              />
              <div v-if="recentPbParsed.error" class="form-help form-help--err">{{ recentPbParsed.error }}</div>
              <div v-else-if="recentPbParsed.label" class="form-help form-help--accent">已识别为 {{ recentPbParsed.label }}</div>
            </el-form-item>
          </div>

          <!-- Step 3: Injury & Advanced Preferences -->
          <div v-show="wizardStep === 3" class="wizard-pane">
            <el-form-item label="伤病说明">
              <el-input
                v-model="form.injury_notes"
                type="textarea"
                :rows="2"
                placeholder="例如：左小腿偶有紧张，无明显疼痛"
              />
              <div class="form-help">如有持续疼痛或明确伤病，请优先接受专业评估，AI 计划不替代医疗建议。</div>
            </el-form-item>

            <el-collapse class="advanced-collapse">
              <el-collapse-item title="高级设置" name="advanced">
                <div class="form-row">
                  <el-form-item label="跑者水平">
                    <el-select v-model="form.runner_level" style="width: 100%">
                      <el-option label="初级" value="beginner" />
                      <el-option label="进阶" value="intermediate" />
                      <el-option label="严肃跑者" value="advanced" />
                    </el-select>
                  </el-form-item>
                  <el-form-item label="强度风格">
                    <el-select v-model="form.intensity_style" style="width: 100%">
                      <el-option label="保守" value="conservative" />
                      <el-option label="标准" value="standard" />
                      <el-option label="积极" value="aggressive" />
                    </el-select>
                  </el-form-item>
                </div>
                <div class="form-row">
                  <el-form-item label="目标赛事名称">
                    <el-input v-model="form.target_race_name" placeholder="目标赛事名称" />
                  </el-form-item>
                  <el-form-item label="是否可以双跑">
                    <el-switch v-model="form.can_double_run" active-text="可以" inactive-text="不可以" />
                  </el-form-item>
                </div>
                <el-form-item label="固定休息日">
                  <el-select v-model="form.fixed_rest_days" multiple clearable style="width: 100%">
                    <el-option v-for="day in weekDays" :key="day" :label="day" :value="day" />
                  </el-select>
                </el-form-item>
                <el-form-item label="每日可用时间（分钟，留空表示未限制；0表示不训练）"><div class="daily-time-grid"><label v-for="day in weekDays" :key="day">{{ day }}<el-input-number v-model="dailyMinutes[day]" :aria-label="`${day}可用分钟`" :min="0" :max="600" :controls="false" placeholder="不限" /></label></div></el-form-item>
                <el-form-item label="长距离偏好日（软偏好）"><el-select v-model="form.long_run_preferred_day" clearable><el-option v-for="day in weekDays" :key="day" :value="day" :label="day" /></el-select></el-form-item>
                <el-form-item label="不希望出现的课型（硬约束）"><el-select v-model="form.excluded_workout_types" multiple clearable><el-option v-for="type in ['REC','E','LSD','M','T1','T2','I','R','Mixed']" :key="type" :value="type" :label="type" /></el-select></el-form-item>
                <el-form-item label="训练偏好 / 训练哲学">
                  <el-input
                    v-model="form.training_preferences"
                    type="textarea"
                    :rows="3"
                    placeholder="例如：偏丹尼尔斯体系；二四日关键课；不做激进双阈值；长距离希望保守推进"
                  />
                </el-form-item>
                <el-form-item label="包含配速建议">
                  <el-switch v-model="form.include_pace_guidance" />
                </el-form-item>
                <router-link class="preference-link" to="/ai-coach-preference">打开 AI 教练偏好配置</router-link>
              </el-collapse-item>
            </el-collapse>
          </div>

          <el-alert v-if="generationError" class="generation-error" :title="generationError" type="error" :closable="false" show-icon role="alert" />
          <div class="form-actions">
            <template v-if="wizardStep === 1">
              <el-button :disabled="generating" @click="generate">直接生成草稿</el-button>
              <el-button type="primary" @click="wizardStep = 2">下一步：跑量与基础</el-button>
            </template>
            <template v-else-if="wizardStep === 2">
              <el-button @click="wizardStep = 1">上一步</el-button>
              <el-button type="primary" @click="wizardStep = 3">下一步：伤病与偏好</el-button>
            </template>
            <template v-else>
              <el-button :disabled="generating" @click="wizardStep = 2">上一步</el-button>
              <el-button :disabled="generating" @click="loadAll">刷新额度/草稿</el-button>
              <el-button
                type="primary"
                :loading="generating"
                :disabled="generating || assessing || !quota?.can_generate || Boolean(dateConstraintError)"
                @click="generate"
              >
                生成草稿
              </el-button>
            </template>
          </div>
        </el-form>
      </article>
    </section>

    <section class="panel">
      <div class="panel-head">
        <div>
          <h3>历史草稿</h3>
          <p>只显示当前账号生成的 AI 课表草稿。</p>
        </div>
      </div>
      <div v-if="drafts.length" class="history-mobile-list">
        <article v-for="row in drafts" :key="row.id" class="history-mobile-card">
          <div class="history-mobile-head">
            <strong class="history-mobile-title">{{ row.title }}</strong>
            <span class="history-mobile-status">{{ statusLabel(row.status) }}</span>
          </div>
          <p class="history-mobile-time">{{ formatDateTime(row.created_at) }}</p>
          <div class="history-mobile-actions">
            <el-button size="small" @click="viewDraft(row.id)">查看草稿</el-button>
            <el-button size="small" type="primary" :disabled="row.status !== 'draft' || applying" @click="viewDraft(row.id)">预览与应用</el-button>
            <el-button size="small" :disabled="row.status !== 'draft'" @click="reject(row.id)">拒绝</el-button>
            <el-dropdown trigger="click" @command="(format) => downloadDraft(row, String(format))">
              <el-button size="small" :icon="Download">导出</el-button>
              <template #dropdown>
                <el-dropdown-menu>
                  <el-dropdown-item v-for="item in exportOptions" :key="item.value" :command="item.value">
                    {{ item.label }}
                  </el-dropdown-item>
                </el-dropdown-menu>
              </template>
            </el-dropdown>
          </div>
        </article>
      </div>
      <el-table :data="drafts" v-loading="loadingDrafts" class="history-table history-desktop-table">
        <el-table-column prop="title" label="标题" min-width="220" />
        <el-table-column label="状态" width="100">
          <template #default="{ row }">{{ statusLabel(row.status) }}</template>
        </el-table-column>
        <el-table-column label="创建时间" width="170">
          <template #default="{ row }">{{ formatDateTime(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" min-width="360" class-name="action-column history-action-column">
          <template #default="{ row }">
            <div class="table-actions history-actions">
              <el-button size="small" @click="viewDraft(row.id)">查看草稿</el-button>
              <el-button size="small" type="primary" :disabled="row.status !== 'draft' || applying" @click="viewDraft(row.id)">预览与应用</el-button>
              <el-button size="small" :disabled="row.status !== 'draft'" @click="reject(row.id)">拒绝</el-button>
              <el-dropdown trigger="click" @command="(format) => downloadDraft(row, String(format))">
                <el-button size="small" :icon="Download">导出</el-button>
                <template #dropdown>
                  <el-dropdown-menu>
                    <el-dropdown-item v-for="item in exportOptions" :key="item.value" :command="item.value">
                      {{ item.label }}
                    </el-dropdown-item>
                  </el-dropdown-menu>
                </template>
              </el-dropdown>
            </div>
          </template>
        </el-table-column>
      </el-table>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { ElMessage, ElMessageBox } from "element-plus";
import { Download } from "@element-plus/icons-vue";
import AIPlanSchedulePreview from "@/components/AIPlanSchedulePreview.vue";
import { formatSecondsToInput, parseFlexibleDuration } from "@/utils/durationFormat";

import {
  applyAIPlanDraft,
  previewAIPlanApplication,
  getAIPlanApplicationReceipt,
  cancelAIPlanJob,
  exportAIPlanDraft,
  getAIPlanDraftDetail,
  getAIPlanDrafts,
  getAIPlanJob,
  getAIPlanQuota,
  getLatestAIPlanJob,
  rejectAIPlanDraft,
  getAIPlanContext,
  assessAIPlanContext,
  submitAIPlanJob,
} from "@/api/aiPlan";
import { trackUsageEvent } from "@/api/usageEvents";
import type {
  AIPlanDraft,
  AIPlanExportFormat,
  AIPlanGeneratePayload,
  AIPlanJobRead,
  AIPlanQuota,
  RaceDistance,
} from "@/types/models";
import { statusLabel } from "@/utils/statusLabels";
import {
  acceptedMileage,
  formatContextTimestamp,
  formatDistanceLabel,
  formatRecoveryField,
  formatSyncStatus,
  mileageSource,
} from "@/utils/planContext";
import {aiPlanCalendar} from '@/utils/aiPlanCalendar';
import type {PlanContext} from '@/types/planContext';

const router = useRouter();
const route = useRoute();
const today = formatLocalDate(new Date());
const distanceOptions: Array<{ label: string; value: RaceDistance }> = [
  { label: "1500m", value: "1500m" },
  { label: "3000m", value: "3000m" },
  { label: "5000m", value: "5000m" },
  { label: "10000m", value: "10000m" },
  { label: "半马", value: "half_marathon" },
  { label: "全马", value: "marathon" },
];
const weekDays = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"];
const exportOptions: Array<{ label: string; value: AIPlanExportFormat; extension: string }> = [
  { label: "Excel 工作簿", value: "xlsx", extension: "xlsx" },
  { label: "CSV 表格", value: "csv", extension: "csv" },
  { label: "Markdown 文档", value: "markdown", extension: "md" },
  { label: "JSON 数据", value: "json", extension: "json" },
  { label: "日历 ICS", value: "ics", extension: "ics" },
  { label: "Garmin 参考 CSV", value: "garmin_csv", extension: "csv" },
  { label: "高驰参考 CSV", value: "coros_csv", extension: "csv" },
];

const form = reactive<AIPlanGeneratePayload>({
  runner_level: "intermediate",
  recent_pb_distance: null,
  recent_pb_result: null,
  current_weekly_mileage_km: 40,
  recent_4w_avg_mileage_km: 35,
  available_training_days_per_week: 5,
  can_double_run: false,
  fixed_rest_days: [],
  injury_notes: "",
  training_preferences: "",
  target_race_name: "",
  target_race_date: "",
  target_distance: "half_marathon",
  target_result: null,
  plan_start_date: today,
  plan_weeks: 8,
  intensity_style: "standard",
  include_pace_guidance: true,
  use_training_context:true,
  excluded_workout_types:[],
  long_run_preferred_day:null,
});
const dailyMinutes=reactive<Record<string,number|undefined>>({});
const planContext=ref<PlanContext|null>(null),assessment=ref<PlanContext|null>(null);
const contextLoading=ref(false),contextError=ref('');
const acceptedValues=ref<Record<string,number>>({});
const previousMileageSnapshot=ref<{current_weekly_mileage_km:number;recent_4w_avg_mileage_km:number;acceptedValues:Record<string,number>}|null>(null);
const wizardStep=ref<1|2|3>(1);
const mileageTouched=ref(false);
const autoPrefilled=ref(false);
const targetResultInput=ref('');
const recentPbInput=ref('');
const targetResultParsed=computed(()=>parseFlexibleDuration(targetResultInput.value));
const recentPbParsed=computed(()=>parseFlexibleDuration(recentPbInput.value));
watch(targetResultInput,(val)=>{
  const parsed=parseFlexibleDuration(val);
  form.target_result=!val.trim()?null:(parsed.error?form.target_result:parsed.normalized);
});
watch(recentPbInput,(val)=>{
  const parsed=parseFlexibleDuration(val);
  form.recent_pb_result=!val.trim()?null:(parsed.error?form.recent_pb_result:parsed.normalized);
});
function normalizeTargetResult(){
  if(targetResultParsed.value.seconds&&!targetResultParsed.value.error){
    targetResultInput.value=formatSecondsToInput(targetResultParsed.value.seconds);
  }
}
function normalizeRecentPb(){
  if(recentPbParsed.value.seconds&&!recentPbParsed.value.error){
    recentPbInput.value=formatSecondsToInput(recentPbParsed.value.seconds);
  }
}
const trainingBasis=computed(()=>planContext.value?.runner_facts.training);
function formatResult(seconds:number){return `${Math.floor(seconds/3600)}:${String(Math.floor(seconds/60)%60).padStart(2,'0')}:${String(seconds%60).padStart(2,'0')}`;}
function formatDailyAvailableMinutes(map?:Record<string,number>|null){
  if(!map)return '未限制';
  const entries=Object.entries(map).filter(([,v])=>typeof v==='number');
  if(!entries.length)return '未限制';
  return entries.map(([day,val])=>`${day} ${val} 分钟`).join('、');
}
async function loadRunnerContext(){
  contextLoading.value=true;contextError.value='';
  try{
    planContext.value=await getAIPlanContext();
    if(planContext.value && !mileageTouched.value && !autoPrefilled.value){
      const values=acceptedMileage(planContext.value);
      if(Object.keys(values).length){
        previousMileageSnapshot.value={
          current_weekly_mileage_km:form.current_weekly_mileage_km,
          recent_4w_avg_mileage_km:form.recent_4w_avg_mileage_km,
          acceptedValues:{...acceptedValues.value},
        };
        Object.assign(form,values);
        acceptedValues.value=values;
        autoPrefilled.value=true;
      }
    }
  }catch{contextError.value='暂未获取训练基础，可重试';}finally{contextLoading.value=false;}
}
function acceptContextMileage(){
  if(!planContext.value)return;
  const values=acceptedMileage(planContext.value);
  if(!Object.keys(values).length)return;
  previousMileageSnapshot.value={
    current_weekly_mileage_km:form.current_weekly_mileage_km,
    recent_4w_avg_mileage_km:form.recent_4w_avg_mileage_km,
    acceptedValues:{...acceptedValues.value},
  };
  Object.assign(form,values);acceptedValues.value=values;autoPrefilled.value=false;
  ElMessage.success('已填入近 4 周统计跑量，可随时恢复填前数值');
}
function restorePreviousMileage(){
  if(!previousMileageSnapshot.value)return;
  form.current_weekly_mileage_km=previousMileageSnapshot.value.current_weekly_mileage_km;
  form.recent_4w_avg_mileage_km=previousMileageSnapshot.value.recent_4w_avg_mileage_km;
  acceptedValues.value=previousMileageSnapshot.value.acceptedValues;
  previousMileageSnapshot.value=null;
  autoPrefilled.value=false;
}
function generationPayload():AIPlanGeneratePayload{const minutes:Record<string,number>={};for(const [day,value] of Object.entries(dailyMinutes))if(typeof value==='number')minutes[day]=value;return {...form,require_structured_prescription:true,daily_available_minutes:minutes,recent_pb_distance:form.recent_pb_distance || null,recent_pb_result:form.recent_pb_result || null,injury_notes:form.injury_notes || null,training_preferences:form.training_preferences || null,target_race_name:form.target_race_name || null,target_race_date:form.target_race_date || null,target_result:form.target_result || null,long_run_preferred_day:form.long_run_preferred_day || null};}

const quota = ref<AIPlanQuota | null>(null);
const drafts = ref<AIPlanDraft[]>([]);
const currentDraft = ref<AIPlanDraft | null>(null);
const generating = ref(false);
const generationError = ref("");
const assessing = ref(false);
const applying = ref(false);
const loadingDrafts = ref(false);
const loadingDraftDetail = ref(false);
const serverProgressPercent = ref<number | null>(null);
const elapsedSeconds = ref(0);
const currentJobStage = ref("queued");
const currentJobMessage = ref("正在准备训练基础与约束条件");
let generationStartedAt = 0;
let pollTimer: number | null = null;
let elapsedTimer: number | null = null;
const activeJobId = ref<number | null>(null);
const cancellingJob = ref(false);
let consecutivePollErrors = 0;
let disposed = false;

const generationStages = [
  { key: "prepare", label: "准备基础" },
  { key: "outline", label: "规划骨架" },
  { key: "weeks", label: "生成课表" },
  { key: "validate", label: "校验保存" },
] as const;

const currentStageLabel = computed(() => {
  const s = currentJobStage.value;
  if (s === "queued") return "排队中";
  if (s === "preparing") return "准备基础";
  if (s === "retrieving_knowledge") return "检索知识";
  if (s === "designing_outline") return "规划骨架";
  if (s === "generating_weeks") return "生成课表";
  if (s === "validating") return "校验约束";
  if (s === "saving") return "保存草稿";
  if (s === "completed") return "已完成";
  return "处理中";
});

function stageOrderForKey(stage: string): number {
  if (stage === "queued" || stage === "preparing" || stage === "retrieving_knowledge") return 0;
  if (stage === "designing_outline") return 1;
  if (stage === "generating_weeks") return 2;
  if (stage === "validating" || stage === "saving" || stage === "completed") return 3;
  return 0;
}

function isStageDone(key: (typeof generationStages)[number]["key"]): boolean {
  if (currentJobStage.value === "completed") return true;
  const idx = generationStages.findIndex((item) => item.key === key);
  return stageOrderForKey(currentJobStage.value) > idx;
}

function isStageActive(key: (typeof generationStages)[number]["key"]): boolean {
  if (currentJobStage.value === "completed") return false;
  const idx = generationStages.findIndex((item) => item.key === key);
  return stageOrderForKey(currentJobStage.value) === idx;
}

const groupedWorkouts = computed(() => {
  const map = new Map<string, NonNullable<AIPlanDraft["workouts"]>>();
  for (const workout of currentDraft.value?.workouts || []) {
    const key = workout.block_name || "训练块";
    const group = map.get(key) || [];
    group.push(workout);
    map.set(key, group);
  }
  return Array.from(map.entries()).map(([name, items]) => ({ name, items }));
});
const firstWeekGroup = computed(() => groupedWorkouts.value[0] || null);
const restWeekGroups = computed(() => groupedWorkouts.value.slice(1));
const firstWeekDistance = computed(() => {
  const items = firstWeekGroup.value?.items || [];
  if (items.some((item) => item.planned_distance_km == null)) return "距离未估算";
  return items.reduce((sum, item) => sum + Number(item.planned_distance_km || 0), 0).toFixed(1) + " km";
});
const firstWeekKeyWorkoutCount = computed(() =>
  (firstWeekGroup.value?.items || []).filter((item) =>
    ["tempo", "interval_speed", "mixed"].includes(item.main_type_normalized),
  ).length,
);
const intensityStyleLabel = computed(() => {
  const labels = { conservative: "保守", standard: "标准", aggressive: "积极" };
  return labels[form.intensity_style] || form.intensity_style;
});

const calendar = computed(() => aiPlanCalendar(form.plan_start_date, form.plan_weeks, form.target_race_date));
const planEndDate = computed(() => calendar.value.endDate);
const raceGapText = computed(() => calendar.value.summary);
const dateConstraintError = computed(() => calendar.value.error);

const generationStatusText = computed(() => {
  return currentJobMessage.value || "正在准备训练基础与约束条件";
});

function parseLocalDate(value: string) {
  const [year, month, day] = value.split("-").map(Number);
  return new Date(year, month - 1, day);
}

function formatLocalDate(value: Date) {
  const year = value.getFullYear();
  const month = String(value.getMonth() + 1).padStart(2, "0");
  const day = String(value.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

function disableTargetRaceDate(value: Date) {
  if (!form.plan_start_date) return false;
  return value < parseLocalDate(form.plan_start_date);
}

function disablePlanStartDate(value: Date) {
  if (!form.target_race_date) return false;
  return value > parseLocalDate(form.target_race_date);
}

function syncWeeksFromRace() {
  if (!form.plan_start_date || !form.target_race_date) return;
  const recommended = calendar.value.recommendedWeeks;
  if (recommended) form.plan_weeks = recommended;
}

function formatDateTime(value: string) {
  return value ? value.replace("T", " ").slice(0, 16) : "";
}

async function loadQuota() {
  quota.value = await getAIPlanQuota();
}

async function loadDrafts() {
  loadingDrafts.value = true;
  try {
    drafts.value = await getAIPlanDrafts();
  } finally {
    loadingDrafts.value = false;
  }
}

async function loadAll() {
  await Promise.all([loadQuota(), loadDrafts()]);
}

function clearGenerationTimers() {
  if (pollTimer !== null) {
    window.clearTimeout(pollTimer);
    pollTimer = null;
  }
  if (elapsedTimer !== null) {
    window.clearInterval(elapsedTimer);
    elapsedTimer = null;
  }
}

function startProgressTimers(initialStartedAt: number) {
  clearGenerationTimers();
  generationStartedAt = initialStartedAt;
  elapsedSeconds.value = Math.max(0, Math.floor((Date.now() - initialStartedAt) / 1000));
  elapsedTimer = window.setInterval(() => {
    elapsedSeconds.value = Math.max(0, Math.floor((Date.now() - generationStartedAt) / 1000));
  }, 1000);
}

function applyJobProgress(job: AIPlanJobRead) {
  const stage = job.progress_stage || (job.status === "pending" ? "queued" : job.status === "success" ? "completed" : "preparing");
  currentJobStage.value = stage;
  if (job.progress_message) {
    currentJobMessage.value = job.progress_message;
  }
  if (typeof job.progress_percent === "number" && Number.isFinite(job.progress_percent)) {
    serverProgressPercent.value = Math.max(0, Math.min(100, Math.round(job.progress_percent)));
  } else if (job.status === "success") {
    serverProgressPercent.value = 100;
  } else {
    serverProgressPercent.value = null;
  }
}

function scheduleJobPoll(jobId: number, delayMs = 1000) {
  if (disposed || activeJobId.value !== jobId) return;
  if (pollTimer !== null) {
    window.clearTimeout(pollTimer);
  }
  pollTimer = window.setTimeout(() => {
    void pollJob(jobId);
  }, delayMs);
}

async function finishSucceededJob(job: AIPlanJobRead) {
  activeJobId.value = null;
  applyJobProgress(job);
  if (job.draft_id !== null) {
    loadingDraftDetail.value = true;
    try {
      currentDraft.value = await getAIPlanDraftDetail(job.draft_id);
    } finally {
      loadingDraftDetail.value = false;
    }
  }
  trackUsageEvent("ai_plan_generate_succeeded", { draft_id: job.draft_id, cached: Boolean(job.cached) });
  ElMessage.success(job.cached ? "已复用 24 小时内相同条件的草稿" : "AI 课表草稿已生成");
  await loadAll();
  clearGenerationTimers();
  window.setTimeout(() => {
    if (!disposed) generating.value = false;
  }, 260);
}

async function pollJob(jobId: number) {
  if (disposed || activeJobId.value !== jobId) return;
  try {
    const job = await getAIPlanJob(jobId);
    if (disposed || activeJobId.value !== jobId) return;
    consecutivePollErrors = 0;
    applyJobProgress(job);
    if (job.status === "pending" || job.status === "running") {
      scheduleJobPoll(jobId, 1000);
      return;
    }
    if (job.status === "success") {
      await finishSucceededJob(job);
      return;
    }
    activeJobId.value = null;
    clearGenerationTimers();
    generating.value = false;
    if (job.status === "cancelled") {
      ElMessage.info("已取消训练草稿任务。");
      return;
    }
    trackUsageEvent("ai_plan_generate_failed", { error_type: job.error_code || "job_failed" });
    generationError.value = job.error_message || "AI 课表生成失败，请稍后重试。";
    ElMessage.error(generationError.value);
    await loadAll();
  } catch (error) {
    if (disposed || activeJobId.value !== jobId) return;
    consecutivePollErrors += 1;
    if (consecutivePollErrors <= 5) {
      const backoff = Math.min(5000, 1200 * consecutivePollErrors);
      currentJobMessage.value = "网络短暂波动，正在自动重连查询进度…";
      scheduleJobPoll(jobId, backoff);
      return;
    }
    activeJobId.value = null;
    clearGenerationTimers();
    generating.value = false;
    generationError.value = getGenerateErrorMessage(error);
    ElMessage.error(generationError.value);
  }
}

async function cancelGeneration() {
  const jobId = activeJobId.value;
  if (jobId === null || cancellingJob.value) return;
  cancellingJob.value = true;
  try {
    const result = await cancelAIPlanJob(jobId);
    if (disposed || activeJobId.value !== jobId) return;
    if (result.status === "cancelled") {
      activeJobId.value = null;
      clearGenerationTimers();
      generating.value = false;
      ElMessage.info("已取消训练草稿任务。");
    } else {
      await pollJob(jobId);
    }
  } catch (error) {
    ElMessage.error(getGenerateErrorMessage(error));
  } finally {
    cancellingJob.value = false;
  }
}

async function resumeActiveJobIfAny() {
  const link = route?.query.job_id;
  const jobId = typeof link === "string" && /^[1-9]\d*$/.test(link) ? Number(link) : 0;
  const requested = jobId > 0 && Number.isSafeInteger(jobId);
  try {
    const latest = requested ? await getAIPlanJob(jobId) : await getLatestAIPlanJob();
    if (disposed || !latest || generating.value) return;
    if (requested && latest.status === "success" && latest.draft_id !== null) {
      const draft = await getAIPlanDraftDetail(latest.draft_id);
      if (!disposed) currentDraft.value = draft;
      return;
    }
    if (requested && latest.status === "failed") {
      generationError.value = latest.error_message || "训练计划生成失败，请返回 Gilo 重试原请求。";
      return;
    }
    if (requested && latest.status === "cancelled") {
      ElMessage.info("这项训练草稿任务已取消。");
      return;
    }
    if (latest.status === "pending" || latest.status === "running") {
      activeJobId.value = latest.job_id;
      consecutivePollErrors = 0;
      generating.value = true;
      applyJobProgress(latest);
      const parsedStart = new Date(latest.created_at).getTime();
      startProgressTimers(Number.isFinite(parsedStart) && parsedStart <= Date.now() ? parsedStart : Date.now());
      scheduleJobPoll(latest.job_id, 600);
    }
  } catch (error) {
    if (requested && !disposed) generationError.value = getGenerateErrorMessage(error);
  }
}

async function generate() {
  if (generating.value || assessing.value) return;
  generationError.value = "";
  if (dateConstraintError.value) {
    ElMessage.warning(dateConstraintError.value);
    return;
  }
  const payload = generationPayload();
  assessing.value = true;
  try {
    assessment.value = await assessAIPlanContext(payload);
    if (assessment.value.feasibility.some((issue) => issue.severity === "error")) {
      ElMessage.warning("约束存在冲突，请查看生成前检查。");
      return;
    }
    if (assessment.value.feasibility.length) {
      try {
        await ElMessageBox.confirm(
          assessment.value.feasibility.map((issue) => issue.message).join("\n"),
          "确认训练基础与限制",
          { confirmButtonText: "了解限制，生成草稿", cancelButtonText: "返回修改", type: "warning" },
        );
      } catch {
        return;
      }
    }
  } catch (error) {
    generationError.value = getGenerateErrorMessage(error);
    ElMessage.error(generationError.value);
    return;
  } finally {
    assessing.value = false;
  }

  generating.value = true;
  serverProgressPercent.value = null;
  currentJobStage.value = "queued";
  currentJobMessage.value = "正在提交任务并校验配额";
  consecutivePollErrors = 0;
  startProgressTimers(Date.now());
  trackUsageEvent("ai_plan_generate_started");
  try {
    const job = await submitAIPlanJob(payload);
    applyJobProgress(job);
    if (job.status === "success") {
      await finishSucceededJob(job);
      return;
    }
    if (job.status === "failed") {
      clearGenerationTimers();
      generating.value = false;
      generationError.value = job.error_message || "AI 课表生成失败，请稍后重试。";
      ElMessage.error(generationError.value);
      return;
    }
    activeJobId.value = job.job_id;
    scheduleJobPoll(job.job_id, 900);
  } catch (error) {
    clearGenerationTimers();
    generating.value = false;
    trackUsageEvent("ai_plan_generate_failed", { error_type: "request_failed" });
    generationError.value = getGenerateErrorMessage(error);
    ElMessage.error(generationError.value);
  }
}

function isUncertainGenerationError(error: unknown) {
  const err = error as {
    code?: string;
    message?: string;
    response?: { status?: number };
  };
  const status = err?.response?.status || 0;
  return err?.code === "ECONNABORTED" || status >= 500;
}

function getGenerateErrorMessage(error: unknown) {
  const err = error as {
    code?: string;
    message?: string;
    response?: { status?: number; data?: { message?: string } };
  };
  if (isUncertainGenerationError(error)) {
    return "AI 生成请求耗时较长或模型服务暂时不可用，请稍后刷新草稿列表查看结果或重新生成。";
  }
  return err?.response?.data?.message || err?.message || "AI 课表生成失败，请稍后重试。";
}

async function viewDraft(id: number) {
  loadingDraftDetail.value = true;
  try {
    currentDraft.value = await getAIPlanDraftDetail(id);
    window.scrollTo({ top: 0, behavior: "smooth" });
    document.querySelector(".gl-scroll-stage")?.scrollTo({ top: 0, behavior: "smooth" });
  } finally {
    loadingDraftDetail.value = false;
  }
}

async function apply(id: number,activate=true) {
  if (applying.value || (currentDraft.value?.id === id && currentDraft.value.is_current_version === false)) return;
  applying.value = true;
  try {
    const preview = await previewAIPlanApplication(id, activate);
    const needsConfirm = preview.requires_risk_confirmation;
    const actionSummary = activate
      ? "保存并启用新周期。已有启用周期时不会自动替换，请先结束原周期。"
      : "保存为正式周期草稿，暂不启用。";
    const summary = `第 ${preview.version} 版 · ${preview.start_date} 至 ${preview.end_date} · ${preview.workout_count} 堂训练`;
    const confirmMessage = [summary, needsConfirm ? preview.risk_message : "", actionSummary].filter(Boolean).join("\n\n");
    await ElMessageBox.confirm(confirmMessage, needsConfirm ? "规则校验与计划应用确认" : "确认计划应用", {
      confirmButtonText: activate ? "保存并启用" : "仅保存",
      cancelButtonText: "返回预览",
      type: needsConfirm ? "warning" : "info",
    });
    let result;
    try {
      result = await applyAIPlanDraft(id, needsConfirm, activate, preview.approval_token);
    } catch (error) {
      const receipt = await getAIPlanApplicationReceipt(id).catch(() => null);
      if (!receipt || receipt.activated !== activate) throw error;
      result = receipt;
    }
    if(activate && (!result.activated || result.cycle_status!=='active'))throw new Error('服务端未确认周期已启用，请检查计划状态。');
    trackUsageEvent("ai_plan_applied", { draft_id: id, cycle_id: result.cycle_id });
    ElMessage.success(result.message);
    await router.push({ path: "/training-calendar", query: { tab: "calendar", cycle_id: String(result.cycle_id), month: result.calendar_month ?? undefined } });
  } catch(error) {
    if(error!=='cancel' && error!=='close')ElMessage.error(getGenerateErrorMessage(error));
  } finally {
    applying.value = false;
  }
}

async function reject(id: number) {
  try {
    await ElMessageBox.confirm(
      "拒绝后该草稿将被标记为已拒绝且无法直接应用（已消耗的生成额度不会退回）。确认拒绝吗？",
      "拒绝草稿",
      {
        type: "warning",
        confirmButtonText: "确认拒绝",
        cancelButtonText: "保留草稿",
        confirmButtonClass: "el-button--danger",
      },
    );
  } catch {
    return;
  }
  const result = await rejectAIPlanDraft(id);
  ElMessage.success(result.message);
  await loadAll();
  currentDraft.value = await getAIPlanDraftDetail(id);
}

async function downloadDraft(draft: AIPlanDraft, format: string) {
  const exportFormat = format as AIPlanExportFormat;
  const option = exportOptions.find((item) => item.value === exportFormat);
  const blob = await exportAIPlanDraft(draft.id, exportFormat);
  const url = window.URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `${safeFilename(draft.title || `ai-plan-${draft.id}`)}.${option?.extension || "txt"}`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.URL.revokeObjectURL(url);
}

async function downloadCurrentDraft(format: string) {
  if (!currentDraft.value) return;
  await downloadDraft(currentDraft.value, format);
}

function safeFilename(value: string) {
  return value.replace(/[\\/:*?"<>|]/g, "-").replace(/\s+/g, "-").slice(0, 80) || "ai-plan-draft";
}

onMounted(() => {
  void loadAll();
  void loadRunnerContext();
  void resumeActiveJobIfAny();
});
onBeforeUnmount(() => {
  disposed = true;
  activeJobId.value = null;
  clearGenerationTimers();
});
</script>

<style scoped>
.ai-plan-page .panel {
  padding: 20px;
}

.ai-plan-page .plan-context-panel {
  padding: 14px 18px;
}

.context-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 10px;
}

.context-title-group {
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: 10px;
}

.context-title-group h3 {
  margin: 0;
  color: var(--ink);
  font-size: 16px;
  font-weight: 650;
}

.context-meta-inline {
  color: var(--mut);
  font-size: 12.5px;
}

.context-bar-actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}

.context-bar-actions .el-button {
  margin-left: 0;
}

.context-metrics {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
  margin: 12px 0 8px;
  padding: 10px 12px;
  border-radius: var(--radius-sm);
  background: var(--wash);
}

.context-metrics span,
.context-metrics strong {
  display: block;
}

.context-metrics span {
  font-size: 12px;
  color: var(--mut);
}

.context-metrics strong {
  font-size: 17px;
  margin-top: 3px;
  color: var(--ink);
  font-variant-numeric: tabular-nums;
}

.context-warning {
  font-size: 13px;
  line-height: 1.6;
  color: var(--warn);
}

.context-warning-compact {
  margin: 6px 0;
  font-size: 12.5px;
}

.context-footer {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 8px 16px;
  margin-top: 6px;
}

.context-footer .el-checkbox {
  height: auto;
  min-height: 28px;
}

.context-footer :deep(.el-checkbox__label) {
  white-space: normal;
  line-height: 1.45;
  font-size: 13px;
}

.context-details {
  font-size: 12.5px;
  color: var(--mut);
}

.context-details summary {
  cursor: pointer;
  color: var(--a);
  font-weight: 500;
  user-select: none;
  text-align: right;
}

.context-details-body {
  margin-top: 6px;
  padding: 8px 10px;
  border-radius: var(--radius-xs);
  background: var(--wash);
}

.context-details-body .form-help {
  margin-top: 4px;
}

.context-details-body .form-help:first-child {
  margin-top: 0;
}

.context-assessment {
  padding: 10px 12px;
  background: var(--wash);
  margin-top: 10px;
  border-radius: var(--radius-sm);
  font-size: 13px;
  line-height: 1.6;
}

.context-assessment h4 {
  margin: 0 0 4px;
  font-size: 13px;
  color: var(--ink);
}

.context-assessment p {
  margin: 2px 0 0;
}

.daily-time-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 8px;
  width: 100%;
}

.daily-time-grid label {
  display: grid;
  gap: 4px;
  font-size: 12px;
}

.daily-time-grid :deep(.el-input-number) {
  width: 100%;
}

@media (max-width: 640px) {
  .context-metrics {
    grid-template-columns: 1fr 1fr;
  }

  .daily-time-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .context-details summary {
    text-align: left;
  }
}

.ai-plan-page {
  position: relative;
}

.generation-overlay {
  position: fixed;
  inset: 0;
  z-index: 3000;
  display: grid;
  place-items: center;
  padding: 24px;
  background: rgba(15, 23, 42, 0.42);
  backdrop-filter: blur(3px);
}

.generation-panel {
  display: grid;
  gap: 14px;
  width: min(460px, 100%);
  padding: 24px;
  border: 1px solid color-mix(in srgb, var(--vivid) 24%, var(--edge));
  border-radius: var(--radius-md);
  background: var(--paper);
  box-shadow: var(--sh-pop);
}

.generation-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}

.generation-copy {
  display: grid;
  gap: 4px;
}

.generation-copy h3 {
  margin: 0;
  color: var(--ink);
  font-size: 19px;
}

.generation-elapsed {
  margin: 0;
  color: var(--mut);
  font-size: 12.5px;
  font-variant-numeric: tabular-nums;
}

.generation-progress-track {
  position: relative;
  height: 8px;
  border-radius: 999px;
  background: var(--wash);
  overflow: hidden;
}

.generation-progress-fill {
  height: 100%;
  border-radius: 999px;
  background: linear-gradient(90deg, var(--vivid), color-mix(in srgb, var(--vivid) 72%, var(--a)));
  transition: width 0.35s var(--curve);
}

.generation-badge {
  display: inline-flex;
  align-items: center;
  padding: 4px 12px;
  border-radius: 999px;
  background: var(--soft);
  color: var(--a);
  font-size: 12.5px;
  font-weight: 700;
  white-space: nowrap;
}

.ai-wizard-section {
  width: 100%;
  max-width: 860px;
  margin: 0 auto;
}

.preview-skeleton-card {
  display: flex;
  flex-direction: column;
  gap: 14px;
  padding: 24px;
}
.preview-skel-title {
  width: 48%;
  height: 28px;
}
.preview-skel-line {
  width: 72%;
  height: 16px;
}
.ai-plan-page .preview-skel-kpis {
  grid-template-columns: repeat(4, minmax(0, 1fr));
}
@media (max-width: 720px) {
  .ai-plan-page .preview-skel-kpis {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
.preview-skel-kpi {
  height: 76px;
}
.preview-skel-week {
  height: 68px;
}

.generation-stage-text {
  margin: 0;
  color: var(--ink);
  font-size: 13.5px;
  font-weight: 500;
}

.generation-steps {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 8px;
}

.generation-step {
  display: flex;
  align-items: center;
  gap: 6px;
  color: var(--mut);
  font-size: 12px;
}

.generation-step-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--edge);
  flex-shrink: 0;
  transition: background-color 0.25s ease, transform 0.25s ease;
}

.generation-step.is-done {
  color: var(--ink);
}

.generation-step.is-done .generation-step-dot {
  background: var(--a);
}

.generation-step.is-active {
  color: var(--vivid);
  font-weight: 650;
}

.generation-step.is-active .generation-step-dot {
  background: var(--vivid);
  transform: scale(1.25);
}

.generation-meta {
  display: flex;
  justify-content: flex-start;
  margin: 0;
  color: var(--mut);
  font-size: 12px;
}

.generation-mask-enter-active,
.generation-mask-leave-active {
  transition:
    opacity 0.18s ease,
    transform 0.18s ease;
}

.generation-mask-enter-from,
.generation-mask-leave-to {
  opacity: 0;
  transform: translateY(4px);
}

@keyframes generation-spin {
  to {
    transform: rotate(360deg);
  }
}

.ai-hero {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 18px;
  padding: 22px;
  border: 1px solid var(--edge);
  border-radius: var(--radius-md);
  background: var(--paper);
  box-shadow: var(--sh);
}

.hero-kicker {
  margin-bottom: 8px;
  color: var(--vivid);
  font-size: 13px;
  font-weight: 700;
}

.ai-hero h2 {
  margin: 0;
  color: var(--ink);
  font-size: 26px;
}

.ai-hero p {
  max-width: 880px;
  margin: 8px 0 0;
  color: var(--mut);
  line-height: 1.7;
}

.quota-box {
  display: grid;
  gap: 4px;
  min-width: 190px;
  padding: 12px 14px;
  border: 1px solid color-mix(in srgb, var(--vivid) 24%, var(--edge));
  border-radius: var(--radius-sm);
  background: var(--soft);
}

.quota-box span,
.quota-box em {
  color: var(--mut);
  font-size: 12px;
  font-style: normal;
}

.quota-box strong {
  color: var(--a);
}

.ai-grid {
  display: grid;
  grid-template-columns: minmax(460px, 0.95fr) minmax(420px, 1.05fr);
  gap: 16px;
}
.ai-grid>article{min-width:0}
.draft-actions{flex-wrap:wrap}
.draft-actions>.el-button{margin-left:0}

.wizard-steps {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 8px;
  margin-bottom: 18px;
}

.wizard-step {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 7px;
  padding: 9px 10px;
  border-radius: var(--radius-sm);
  border: 1px solid var(--edge);
  background: var(--wash);
  color: var(--mut);
  font-size: 13px;
  font-weight: 620;
  cursor: pointer;
  transition: background-color var(--dur-fast) ease, border-color var(--dur-fast) ease, color var(--dur-fast) ease;
}

.wizard-step.is-active {
  background: var(--soft);
  border-color: color-mix(in srgb, var(--vivid) 40%, var(--edge));
  color: var(--a);
  font-weight: 700;
}

.wizard-step.is-done {
  background: var(--paper);
  color: var(--ink);
}

.wizard-step__num {
  display: grid;
  width: 20px;
  height: 20px;
  place-items: center;
  border-radius: 50%;
  background: var(--paper);
  font-size: 11px;
  font-weight: 760;
}

.wizard-step.is-active .wizard-step__num {
  background: var(--vivid);
  color: var(--on);
}

.prefill-banner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 14px;
  padding: 9px 12px;
  border-radius: var(--radius-xs);
  border: 1px solid color-mix(in srgb, var(--vivid) 22%, var(--edge));
  background: var(--soft);
  color: var(--a);
  font-size: 12.5px;
}

.panel-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 16px;
}

.panel-head h3 {
  margin: 0;
  color: var(--ink);
  font-size: 17px;
  font-weight: 650;
}

.panel-head p {
  margin: 6px 0 0;
  color: var(--mut);
  font-size: 13px;
}

.form-row {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
}

.form-help {
  margin-top: 6px;
  color: var(--mut);
  font-size: 12px;
  line-height: 1.5;
}

.form-help--accent {
  color: var(--a);
}

.form-help--err {
  color: var(--err);
}

.preference-link {
  display: inline-flex;
  margin-top: 8px;
  color: var(--a);
  font-weight: 700;
  text-decoration: none;
}

.advanced-collapse {
  margin-bottom: 16px;
}

.generation-error {
  margin-bottom: 16px;
}

.date-summary {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  margin: -2px 0 18px;
  padding: 14px 16px;
  border: 1px solid color-mix(in srgb, var(--vivid) 24%, var(--edge));
  border-radius: var(--radius-sm);
  background: linear-gradient(135deg, var(--soft), var(--paper));
}

.date-summary.invalid {
  border-color: color-mix(in srgb, var(--err) 35%, var(--edge));
  background: var(--err-bg);
}

.date-summary-main {
  display: grid;
  gap: 4px;
}

.date-summary-main .label {
  color: var(--mut);
  font-size: 12px;
}

.date-summary-main strong {
  color: var(--ink);
  font-size: 20px;
}

.date-summary-meta {
  display: grid;
  gap: 4px;
  color: var(--mut);
  font-size: 13px;
  text-align: right;
}

.date-summary.invalid .date-summary-meta {
  color: var(--err);
}

.form-actions,
.draft-actions {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
}

.draft-summary-card {
  display: grid;
  gap: 12px;
  margin-bottom: 14px;
  padding: 16px;
  border: 1px solid color-mix(in srgb, var(--vivid) 22%, var(--edge));
  border-radius: var(--radius-sm);
  background: var(--soft);
}

.draft-summary-card h4,
.week-block h4 {
  margin: 0;
  color: var(--ink);
}

.draft-summary-card p {
  margin: 0;
  color: var(--mut);
}

.draft-metrics {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
}

.draft-metrics span {
  display: grid;
  gap: 3px;
  padding: 10px;
  border: 1px solid var(--edge);
  border-radius: var(--radius-xs);
  background: var(--paper);
  color: var(--ink);
  font-size: 13px;
}

.draft-metrics b {
  color: var(--mut);
  font-size: 12px;
}

.export-note {
  margin: 8px 0 0;
  color: var(--mut);
  font-size: 12px;
  line-height: 1.6;
  text-align: right;
}

.week-block {
  margin-top: 18px;
}

.table-actions {
  display: flex;
  gap: 8px;
}

.history-actions {
  align-items: center;
  flex-wrap: wrap;
  min-width: 0;
}

.history-actions .el-button {
  flex: 0 0 auto;
  min-width: 64px;
  margin-left: 0;
}

.history-actions :deep(.el-dropdown) {
  flex: 0 0 auto;
}

.history-actions :deep(.el-dropdown .el-button) {
  width: auto;
}

.history-table :deep(.history-action-column .cell) {
  overflow: visible;
}

.history-table {
  width: 100%;
}

.history-mobile-list {
  display: none;
  flex-direction: column;
  gap: 10px;
}

.history-mobile-card {
  padding: 12px 14px;
  border-radius: var(--radius-sm);
  border: 1px solid var(--edge);
  background: var(--subtle);
}

.history-mobile-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
}

.history-mobile-title {
  font-size: 14px;
  color: var(--ink);
  line-height: 1.4;
}

.history-mobile-status {
  flex-shrink: 0;
  font-size: 11.5px;
  padding: 2px 8px;
  border-radius: 999px;
  background: var(--soft);
  color: var(--a);
  font-weight: 600;
}

.history-mobile-time {
  margin: 4px 0 10px;
  font-size: 12px;
  color: var(--mut);
}

.history-mobile-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.history-mobile-actions .el-button {
  margin-left: 0;
}

@media (max-width: 1180px) {
  .ai-grid,
  .form-row {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 720px) {
  .history-desktop-table {
    display: none;
  }

  .history-mobile-list {
    display: flex;
  }

  .ai-plan-page {
    gap: 12px;
  }

  .ai-plan-page .panel,
  .ai-hero {
    padding: 16px;
  }

  .ai-hero {
    align-items: stretch;
    flex-direction: column;
  }

  .ai-hero h2 {
    font-size: 22px;
  }

  .ai-hero p {
    font-size: 13px;
    line-height: 1.65;
  }

  .quota-box {
    min-width: 0;
  }

  .date-summary {
    align-items: flex-start;
    flex-direction: column;
    padding: 12px;
  }

  .date-summary-meta {
    text-align: left;
  }

  .form-actions,
  .draft-actions {
    align-items: stretch;
    flex-direction: column;
  }

  .form-actions .el-button,
  .draft-actions .el-button {
    width: 100%;
    margin-left: 0;
  }

  .draft-actions :deep(.el-dropdown) {
    width: 100%;
  }

  .export-note {
    text-align: left;
  }

  .week-block {
    overflow-x: auto;
  }

  .generation-panel {
    padding: 20px;
  }

  .generation-meta {
    flex-direction: column;
    gap: 4px;
  }
}
</style>
