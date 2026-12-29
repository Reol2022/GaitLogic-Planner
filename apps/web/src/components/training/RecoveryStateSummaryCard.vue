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
      <button
        v-else-if="isToday"
        type="button"
        class="gl-link-btn gl-accent"
        @click="router.push('/training-readiness')"
      >
        去记录 <AppIcon name="right" :size="12" />
      </button>
      <span v-else class="gl-badge">历史日期</span>
    </div>

    <!-- Recovery Readiness Block -->
    <template v-if="readinessAvailable && todayReadiness">
      <div class="gl-rs-grid-3">
        <div>
          <small>数据质量</small>
          <strong :class="{ 'is-warn': isLowQuality }">{{ qualityText }}</strong>
        </div>
        <div>
          <small>7日负荷变化</small>
          <strong class="gl-num">{{ loadChangeText }}</strong>
        </div>
        <div>
          <small>恢复打卡</small>
          <strong>{{ todayReadiness.recovery_checkin_completed ? '已完成' : '未完成' }}</strong>
        </div>
      </div>

      <p v-if="isLowQuality" class="gl-rs-note is-caution">
        当前恢复或历史负荷数据质量偏低，以下提示仅供参考，不足以形成确定的恢复结论。
      </p>
      <p v-else class="gl-rs-note">{{ readinessReasonText }}</p>
    </template>

    <template v-else-if="isToday">
      <p class="gl-rs-note is-caution">
        {{ readinessMessage || '今日暂未记录睡眠、静息心率或主观疲劳状态。系统不会根据缺失数据推测恢复结论。' }}
      </p>
      <div class="gl-rs-cta-row">
        <button type="button" class="gl-btn-secondary gl-btn-sm" @click="router.push('/training-readiness')">
          填写恢复打卡
        </button>
      </div>
    </template>

    <template v-else>
      <p class="gl-rs-note">恢复准备度仅针对今日计算，下方展示当前最新训练状态摘要。</p>
    </template>

    <!-- Runner State Summary (reused from RunnerState) -->
    <div v-if="snapshot" class="gl-rs-state-box">
      <div class="gl-rs-state-head">
        <strong>{{ runnerSummary?.title }}</strong>
        <span class="gl-rs-state-tag" :class="`tone-${runnerSummary?.tone || 'neutral'}`">
          {{ stateFatigueLabel }}
        </span>
      </div>
      <div class="gl-rs-state-metrics">
        <div>
          <small>跑量趋势</small>
          <span>{{ volumeTrendLabel }}</span>
        </div>
        <div>
          <small>执行稳定性</small>
          <span>{{ consistencyLabel }}</span>
        </div>
        <div>
          <small>7日均 RPE</small>
          <span class="gl-num">{{ avgRpe7dText }}</span>
        </div>
      </div>
    </div>

    <!-- Collapsible Scientific Rule Evaluation -->
    <div v-if="todayRuleEvaluation && !showOnboarding" class="gl-rule-accordion">
      <button
        type="button"
        class="gl-acc-trigger"
        :aria-expanded="rulesExpanded"
        @click="rulesExpanded = !rulesExpanded"
      >
        <span>科学规则评估 · {{ ruleActionLabelZh(todayRuleEvaluation.evaluation.final_action) }}</span>
        <AppIcon name="down" :size="14" class="gl-chev" :class="{ 'is-open': rulesExpanded }" />
      </button>
      <div class="gl-accordion-body" :class="{ 'is-open': rulesExpanded }">
        <div class="gl-accordion-inner">
          <p class="gl-rs-note gl-mt-1">{{ ruleEvaluationCopy }}</p>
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
              class="gl-btn-ghost gl-btn-sm"
              :disabled="ruleEvaluationLoading"
              @click="$emit('recalculateRule')"
            >
              重新评估
            </button>
          </div>
        </div>
      </div>
    </div>

    <div class="gl-rs-foot">
      <button type="button" class="gl-link-btn" @click="router.push('/training-readiness')">
        负荷与恢复 <AppIcon name="right" :size="12" />
      </button>
      <button type="button" class="gl-link-btn" @click="router.push('/runner-state')">
        训练状态 <AppIcon name="right" :size="12" />
      </button>
    </div>
  </TrainingCard>
</template>

<script setup lang="ts">
import { computed, ref } from "vue";
import { useRouter } from "vue-router";
import { AppIcon, TrainingCard } from "@/design-system";
import type { RuleLoopEvaluation, TrainingReadinessToday } from "@/types/models";
import type { RunnerStateSnapshot } from "@/types/runnerState";
import { consistencyDisplay, volumeTrendDisplay } from "@/utils/runnerStateDisplay";
import { buildRunnerStateSummary } from "@/utils/runnerStateSummary";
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
const rulesExpanded = ref(false);

const readinessAvailable = computed(
  () => props.isToday && !!props.todayReadiness && !props.readinessMessage,
);

const isLowQuality = computed(() => {
  const a = props.todayReadiness?.assessment;
  return !a || a.data_quality === "low" || a.status === "insufficient_data";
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

const readinessReasonText = computed(
  () =>
    props.todayReadiness?.assessment.reasons_json?.[0] ||
    "请结合今日身体感受与睡眠状况安排训练强度。",
);

const runnerSummary = computed(() =>
  props.snapshot ? buildRunnerStateSummary(props.snapshot) : null,
);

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
  gap: 10px;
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
  font-size: 16px;
  font-weight: 760;
  color: var(--ink);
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

.gl-rs-state-box {
  padding: 10px 12px;
  border-radius: 12px;
  background: var(--wash);
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.gl-rs-state-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.gl-rs-state-head strong {
  font-size: 12.5px;
  font-weight: 680;
  color: var(--ink);
}

.gl-rs-state-tag {
  font-size: 11px;
  font-weight: 650;
  color: var(--mut);
  white-space: nowrap;
}

.gl-rs-state-tag.tone-positive { color: var(--ok); }
.gl-rs-state-tag.tone-notice,
.gl-rs-state-tag.tone-attention { color: var(--warn); }

.gl-rs-state-metrics {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 8px;
}

.gl-rs-state-metrics small {
  display: block;
  font-size: 10.5px;
  color: var(--dim);
}

.gl-rs-state-metrics span {
  display: block;
  margin-top: 1px;
  font-size: 12.5px;
  font-weight: 660;
  color: var(--ink);
}

.gl-rs-cta-row {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 4px;
}

.gl-rule-accordion {
  border-top: 1px solid var(--rule);
  padding-top: 2px;
}

.gl-acc-trigger {
  width: 100%;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 8px 0 4px;
  border: 0;
  background: transparent;
  color: var(--ink);
  font-size: 12.5px;
  font-weight: 650;
  cursor: pointer;
}

.gl-chev {
  color: var(--mut);
  transition: transform var(--dur-base) var(--curve);
}

.gl-chev.is-open {
  transform: rotate(180deg);
}

.gl-rs-meta {
  display: block;
  margin-top: 6px;
  font-size: 11px;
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

.gl-rs-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding-top: 10px;
  border-top: 1px solid var(--rule);
}

.gl-link-btn {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  border: 0;
  background: transparent;
  padding: 2px 4px;
  font-size: 12.5px;
  font-weight: 600;
  color: var(--mut);
  cursor: pointer;
  white-space: nowrap;
}

.gl-link-btn:hover {
  color: var(--a);
}

.gl-accent {
  color: var(--a);
}

.gl-btn-sm {
  min-height: 30px;
  padding: 0 12px;
  font-size: 12px;
  border-radius: 9px;
}

.gl-mt-1 {
  margin-top: 4px;
}
</style>
