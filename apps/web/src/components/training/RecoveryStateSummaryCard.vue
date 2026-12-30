<template>
  <TrainingCard class="gl-recovery-state">
    <div class="gl-rs-head">
      <span class="gl-rs-title">
        <AppIcon name="pulse" :size="16" color="var(--icon-accent)" />
        <strong>恢复与训练状态</strong>
      </span>
      <span v-if="readinessAvailable" class="gl-badge" :class="readinessBadgeClass">
        {{ readinessBadgeLabel }}
      </span>
      <span v-else-if="!isToday" class="gl-badge">历史日期</span>
      <span v-else class="gl-badge gl-badge--warn">数据不足</span>
    </div>

    <!-- Core Metrics Row (concise, zero duplication with KPI #4 load change) -->
    <div class="gl-rs-grid-3">
      <div>
        <small>疲劳信号</small>
        <strong :class="fatigueToneClass">{{ stateFatigueLabel }}</strong>
      </div>
      <div>
        <small>跑量趋势</small>
        <strong>{{ volumeTrendLabel }}</strong>
      </div>
      <div v-if="readinessAvailable && todayReadiness">
        <small>恢复打卡</small>
        <strong>{{ todayReadiness.recovery_checkin_completed ? '已完成' : '未完成' }}</strong>
      </div>
      <div v-else>
        <small>7日均 RPE</small>
        <strong class="gl-num">{{ avgRpe7dText }}</strong>
      </div>
    </div>

    <!-- Uncertainty notice preserved whenever data is missing or low quality -->
    <p v-if="showUncertaintyCaution" class="gl-rs-note is-caution">
      {{ uncertaintyText }}
    </p>
    <p v-else class="gl-rs-note">{{ conciseStatusText }}</p>

    <div v-if="isToday && !checkinCompleted" class="gl-rs-cta-row">
      <button type="button" class="gl-btn-secondary gl-btn-sm" @click="router.push('/training-readiness')">
        填写恢复打卡
      </button>
    </div>

    <div class="gl-rs-foot">
      <button
        type="button"
        class="gl-link-btn gl-rs-detail-btn"
        @click="detailOpen = true"
      >
        评估与规则详情 <AppIcon name="right" :size="12" />
      </button>
      <div class="gl-rs-foot-links">
        <button type="button" class="gl-link-btn" @click="router.push('/training-readiness')">
          负荷与恢复 <AppIcon name="right" :size="12" />
        </button>
        <button type="button" class="gl-link-btn" @click="router.push('/runner-state')">
          训练状态 <AppIcon name="right" :size="12" />
        </button>
      </div>
    </div>

    <!-- Detailed Assessment, Data Quality & Scientific Rules Entry -->
    <component
      :is="isDesktop ? Dialog : BottomSheet"
      v-model="detailOpen"
      title="评估依据与科学规则详情"
    >
      <div class="gl-rs-detail">
        <section class="gl-rs-detail-sec">
          <h4>恢复准备度与数据质量</h4>
          <dl class="gl-rs-detail-grid">
            <div>
              <dt>当前状态</dt>
              <dd>{{ readinessAvailable ? readinessBadgeLabel : (isToday ? '数据不足' : '仅今日计算') }}</dd>
            </div>
            <div>
              <dt>数据质量</dt>
              <dd :class="{ 'is-warn': isLowQuality }">{{ readinessAvailable ? qualityText : '待补充' }}</dd>
            </div>
            <div>
              <dt>7日负荷变化</dt>
              <dd class="gl-num">{{ loadChangeText }}</dd>
            </div>
            <div>
              <dt>执行稳定性</dt>
              <dd>{{ consistencyLabel }}</dd>
            </div>
            <div>
              <dt>7日均 RPE</dt>
              <dd class="gl-num">{{ avgRpe7dText }}</dd>
            </div>
            <div>
              <dt>恢复打卡</dt>
              <dd>{{ checkinCompleted ? '已完成' : '未完成' }}</dd>
            </div>
          </dl>
          <p class="gl-rs-note gl-mt-2">{{ readinessDetailNote }}</p>
        </section>

        <section v-if="todayRuleEvaluation && !showOnboarding" class="gl-rs-detail-sec">
          <div class="gl-rs-detail-head">
            <h4>科学规则评估</h4>
            <span class="gl-badge">{{ ruleActionLabelZh(todayRuleEvaluation.evaluation.final_action) }}</span>
          </div>
          <p class="gl-rs-note">{{ ruleEvaluationCopy }}</p>
          <small class="gl-rs-meta">
            {{ ruleDataLimitedText }} · 命中规则 {{ todayRuleEvaluation.evaluation.matched_rules.length }} 条
          </small>
          <div
            v-for="rule in todayRuleEvaluation.evaluation.matched_rules"
            :key="rule.rule_code"
            class="gl-rule-row"
          >
            <strong>{{ ruleCodeLabel(rule.rule_code) }} · {{ severityLabel(rule.severity) }}</strong>
            <p>{{ rule.explanation }}</p>
          </div>
          <div class="gl-rs-cta-row">
            <button
              type="button"
              class="gl-btn-secondary gl-btn-sm"
              :disabled="ruleEvaluationLoading"
              @click="$emit('recalculateRule')"
            >
              重新评估规则
            </button>
          </div>
        </section>
      </div>
    </component>
  </TrainingCard>
</template>

<script setup lang="ts">
import { computed, ref } from "vue";
import { useRouter } from "vue-router";
import { AppIcon, BottomSheet, Dialog, TrainingCard, useBreakpoints } from "@/design-system";
import type { RuleLoopEvaluation, TrainingReadinessToday } from "@/types/models";
import type { RunnerStateSnapshot } from "@/types/runnerState";
import { consistencyDisplay, volumeTrendDisplay } from "@/utils/runnerStateDisplay";
import { localizeCoachEvaluationSummary, ruleActionLabelZh, ruleCodeLabel } from "@/utils/todayWorkbench";

const props = defineProps<{
  todayReadiness: TrainingReadinessToday | null;
  readinessMessage: string;
  isToday: boolean;
  snapshot: RunnerStateSnapshot | null;
  todayRuleEvaluation: RuleLoopEvaluation | null;
  ruleEvaluationLoading: boolean;
  showOnboarding: boolean;
}>();

defineEmits<{
  recalculateRule: [];
}>();

const router = useRouter();
const { isDesktop } = useBreakpoints();
const detailOpen = ref(false);

const readinessAvailable = computed(
  () => props.isToday && !!props.todayReadiness && !props.readinessMessage,
);

const checkinCompleted = computed(
  () => Boolean(props.todayReadiness?.recovery_checkin_completed),
);

const isLowQuality = computed(() => {
  const a = props.todayReadiness?.assessment;
  return !a || a.data_quality === "low" || a.status === "insufficient_data";
});

const showUncertaintyCaution = computed(
  () => props.isToday && (!readinessAvailable.value || isLowQuality.value),
);

const uncertaintyText = computed(() => {
  if (!readinessAvailable.value) {
    return props.readinessMessage || "数据不足，暂无法确认恢复充分或训练安全；请补充睡眠、静息心率或主观感受。";
  }
  return "当前恢复或负荷数据质量偏低，暂无法确认恢复充分或训练安全，以下指标仅供参考。";
});

const conciseStatusText = computed(() => {
  if (!props.isToday) return "恢复准备度仅针对今日计算，当前展示最新训练状态核心指标。";
  return (
    props.todayReadiness?.assessment.reasons_json?.[0] ||
    "请结合今日身体感受与睡眠状况合理安排训练强度。"
  );
});

const readinessDetailNote = computed(() => {
  if (showUncertaintyCaution.value) return uncertaintyText.value;
  return (
    props.todayReadiness?.assessment.reasons_json?.[0] ||
    "规则风险低不等于恢复充分，仍需结合个人主观体感与伤病信号决策。"
  );
});

const readinessBadgeLabel = computed(() => {
  const a = props.todayReadiness?.assessment;
  if (!a || isLowQuality.value) return "数据不足";
  return {
    insufficient_data: "数据不足",
    normal: "状态稳定",
    watch: "关注恢复",
    reduce_load: "建议降负荷",
  }[a.status];
});

const readinessBadgeClass = computed(() => {
  if (isLowQuality.value) return "gl-badge--warn";
  const st = props.todayReadiness?.assessment.status;
  if (st === "watch") return "gl-badge--warn";
  if (st === "reduce_load") return "gl-badge--err";
  return "";
});

const qualityText = computed(() => {
  const q = props.todayReadiness?.assessment.data_quality;
  return q === "high" ? "高" : q === "medium" ? "中" : "低";
});

const loadChangeText = computed(() => {
  const raw = props.todayReadiness?.assessment.metrics_json?.load_change_percentage;
  if (raw == null) return "—";
  const val = Number(raw);
  return Number.isFinite(val) ? `${val > 0 ? "+" : ""}${val.toFixed(1)}%` : "—";
});

const volumeTrendLabel = computed(() => {
  const st = props.snapshot?.volume_trend?.state ?? "UNKNOWN";
  return volumeTrendDisplay[st].label;
});

const consistencyLabel = computed(() => {
  const st =
    props.snapshot?.training_consistency?.state ??
    props.snapshot?.inferred_state.training_consistency ??
    "UNKNOWN";
  if (st === "HIGH") return "稳定";
  if (st === "MODERATE") return "较稳定";
  if (st === "LOW") return "波动较大";
  return consistencyDisplay.UNKNOWN.label;
});

const stateFatigueLabel = computed(() => {
  const st =
    props.snapshot?.fatigue?.state ??
    props.snapshot?.inferred_state.fatigue_state ??
    "UNKNOWN";
  if (st === "NORMAL") return "压力正常";
  if (st === "ELEVATED") return "留意恢复";
  if (st === "HIGH") return "压力偏高";
  return "待评估";
});

const fatigueToneClass = computed(() => {
  const st =
    props.snapshot?.fatigue?.state ??
    props.snapshot?.inferred_state.fatigue_state ??
    "UNKNOWN";
  if (st === "ELEVATED" || st === "HIGH") return "is-warn";
  return "";
});

const avgRpe7dText = computed(() => {
  const val = props.snapshot?.recent_training?.average_rpe_7d;
  return typeof val === "number" && Number.isFinite(val) ? val.toFixed(1) : "—";
});

const ruleDataLimitedText = computed(() => {
  const r = props.todayRuleEvaluation?.decision_readiness;
  if (r === "BLOCKED" || props.todayRuleEvaluation?.data_limited) return "核心数据不足";
  if (r === "PARTIAL") return "部分指标受限";
  return "数据完整度：可评估";
});

const ruleEvaluationCopy = computed(() =>
  localizeCoachEvaluationSummary({
    ruleEvaluation: props.todayRuleEvaluation,
    workouts: [],
    hasActualWorkout: false,
    todayActivities: [],
  }),
);

function severityLabel(severity: string) {
  return (
    {
      info: "信息",
      notice: "关注",
      caution: "建议调整",
      high: "必须确认",
      blocking: "阻止自动应用",
    }[severity] || "提示"
  );
}
</script>

<style scoped>
.gl-recovery-state {
  display: flex;
  flex-direction: column;
  gap: 11px;
}

.gl-rs-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.gl-rs-title {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  font-size: 14.5px;
  color: var(--ink);
}

.gl-rs-grid-3 {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 0;
}

.gl-rs-grid-3 > div {
  min-width: 0;
  padding-right: 8px;
}

.gl-rs-grid-3 > div + div {
  padding-left: 10px;
  border-left: 1px solid var(--rule);
}

.gl-rs-grid-3 small {
  display: block;
  font-size: 11px;
  color: var(--dim);
}

.gl-rs-grid-3 strong {
  display: block;
  margin-top: 2px;
  font-size: 15px;
  font-weight: 760;
  color: var(--ink);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.gl-rs-grid-3 strong.is-warn {
  color: var(--warn);
}

.gl-rs-note {
  margin: 0;
  font-size: 12.5px;
  line-height: 1.55;
  color: var(--mut);
}

.gl-rs-note.is-caution {
  padding: 8px 10px;
  border-radius: 10px;
  background: var(--wash);
  border-left: 2px solid var(--warn);
  color: var(--ink);
}

.gl-rs-cta-row {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 2px;
}

.gl-rs-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 8px;
  padding-top: 10px;
  border-top: 1px solid var(--rule);
}

.gl-rs-foot-links {
  display: inline-flex;
  align-items: center;
  gap: 10px;
}

.gl-rs-detail-btn {
  color: var(--a);
}

.gl-rs-detail {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.gl-rs-detail-sec h4 {
  margin: 0 0 8px;
  font-size: 14px;
  font-weight: 720;
  color: var(--ink);
}

.gl-rs-detail-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 6px;
}

.gl-rs-detail-head h4 {
  margin: 0;
}

.gl-rs-detail-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
  margin: 0;
}

.gl-rs-detail-grid > div {
  padding: 10px 12px;
  border-radius: var(--radius-sm);
  background: var(--wash);
}

.gl-rs-detail-grid dt {
  font-size: 11px;
  color: var(--dim);
}

.gl-rs-detail-grid dd {
  margin: 2px 0 0;
  font-size: 14px;
  font-weight: 700;
  color: var(--ink);
}

.gl-rs-detail-grid dd.is-warn {
  color: var(--warn);
}

.gl-rs-meta {
  display: block;
  margin-top: 6px;
  font-size: 11.5px;
  color: var(--dim);
}

.gl-rule-row {
  margin-top: 8px;
  padding: 8px 10px;
  border-radius: 10px;
  background: var(--wash);
  font-size: 12px;
}

.gl-rule-row p {
  margin: 3px 0 0;
  color: var(--mut);
}

.gl-link-btn {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  border: 0;
  background: transparent;
  padding: 2px 4px;
  font-size: 12px;
  font-weight: 600;
  color: var(--mut);
  cursor: pointer;
  white-space: nowrap;
}

.gl-link-btn:hover {
  color: var(--a);
}

.gl-btn-sm {
  min-height: 30px;
  padding: 0 12px;
  font-size: 12px;
  border-radius: 9px;
}

.gl-mt-2 {
  margin-top: 8px;
}

@media (max-width: 359px) {
  .gl-rs-grid-3 strong {
    font-size: 13.5px;
  }
}
</style>
