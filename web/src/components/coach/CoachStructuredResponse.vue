<template>
  <div v-if="blocks.length || questions.length || actions.length" class="structured">
    <section
      v-for="block in blocks"
      :key="block.id"
      class="response-card"
      :class="`card-${block.type}`"
    >
      <header class="card-header">
        <div class="card-title-row">
          <span class="card-kind-pill">{{ blockTypeLabel(block.type) }}</span>
          <strong>{{ block.title }}</strong>
        </div>
        <small class="card-source gl-num">
          {{ block.source_label }}
          <template v-if="block.range_start">
            · {{ block.range_start }}
            <template v-if="block.range_end && block.range_end !== block.range_start">
              至 {{ block.range_end }}
            </template>
          </template>
        </small>
      </header>

      <div class="card-rows">
        <div v-for="row in block.rows" :key="row.label" class="metric-row">
          <span class="row-label">{{ row.label }}</span>
          <div class="row-metrics gl-num">
            <span v-for="item in row.metrics" :key="item.label" class="metric-chip">
              <small>{{ item.label }}</small>
              <b>{{ displayMetric(item) }}</b>
            </span>
          </div>
          <div v-if="block.type === 'training_volume_chart' && row.metrics.length" class="bar-track">
            <div
              class="bar"
              :style="{ width: barWidth(block.rows.map((r) => r.metrics[0]?.value || 0), row.metrics[0].value) }"
            />
          </div>
        </div>
      </div>

      <p v-if="block.detail" class="card-detail">{{ block.detail }}</p>
    </section>

    <div v-for="action in actions" :key="action.proposal_id" class="proposal-action-card">
      <div class="proposal-action-copy">
        <span class="proposal-badge">训练计划草案 · 需确认</span>
        <p>该建议不会自动修改你的正式训练计划，请在复盘页核对差异后决定是否应用。</p>
      </div>
      <button
        class="proposal-link"
        type="button"
        @click="emit('proposal', action.proposal_id)"
      >
        打开方案并核对 ↗
      </button>
    </div>

    <div v-if="questions.length" class="suggested">
      <button
        v-for="question in questions"
        :key="question.id"
        type="button"
        :disabled="disabled"
        @click="emit('question', question)"
      >
        <span>{{ question.question }}</span>
        <span class="suggest-arrow" aria-hidden="true">↗</span>
      </button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from "vue";
import {
  visibleBlocks,
  visibleQuestions,
  visibleActions,
  displayMetric,
  type CoachPresentation,
  type SuggestedQuestion,
} from "../../../../mobile/utils/coachPresentation";

const props = defineProps<{ presentation?: CoachPresentation | null; disabled?: boolean }>();
const emit = defineEmits<{ (e: "question", question: SuggestedQuestion): void; (e: "proposal", id: number): void }>();

const blocks = computed(() => visibleBlocks(props.presentation).filter((block) => block.type !== "warning_card"));
const actions = computed(() => visibleActions(props.presentation));
const questions = computed(() => visibleQuestions(props.presentation));

function blockTypeLabel(type: string): string {
  const labels: Record<string, string> = {
    metric_card: "训练指标",
    metric_comparison: "指标对比",
    training_volume_chart: "跑量分布",
    training_splits: "分段明细",
    evidence_card: "训练事实",
    knowledge_citation: "知识依据",
    training_proposal: "计划草案",
  };
  return labels[type] || "结构化数据";
}

function barWidth(values: number[], value: number) {
  const max = Math.max(...values, 1);
  return `${Math.max(4, (value / max) * 100)}%`;
}
</script>

<style scoped>
.structured {
  display: grid;
  gap: 10px;
  margin-top: 14px;
}

.response-card {
  padding: 14px 16px;
  border: 1px solid var(--gl-border);
  border-radius: var(--gl-radius-md);
  background: var(--gl-bg-subtle);
  overflow-wrap: anywhere;
}

.card-header {
  display: flex;
  flex-direction: column;
  gap: 4px;
  margin-bottom: 10px;
}

.card-title-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}

.card-kind-pill {
  padding: 2px 8px;
  border-radius: var(--gl-radius-pill);
  background: var(--gl-primary-soft);
  color: var(--gl-primary-strong);
  font-size: 11px;
  font-weight: 650;
}

.card-title-row strong {
  color: var(--gl-text-primary);
  font-size: 14px;
  font-weight: 650;
}

.card-source {
  color: var(--gl-text-muted);
  font-size: 11.5px;
}

.card-rows {
  display: grid;
  gap: 6px;
}

.metric-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 6px 12px;
  padding: 8px 0;
  border-top: 1px solid var(--gl-border-subtle);
  font-size: 13px;
}

.row-label {
  color: var(--gl-text-secondary);
  font-weight: 550;
}

.row-metrics {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 12px;
}

.metric-chip {
  display: inline-flex;
  align-items: baseline;
  gap: 5px;
  padding: 3px 8px;
  border: 1px solid var(--gl-border-subtle);
  border-radius: var(--gl-radius-xs);
  background: var(--gl-bg-surface);
}

.metric-chip small {
  color: var(--gl-text-muted);
  font-size: 11px;
}

.metric-chip b {
  color: var(--gl-text-primary);
  font-weight: 700;
}

.bar-track {
  height: 7px;
  border-radius: var(--gl-radius-pill);
  background: var(--gl-border-subtle);
  flex-basis: 100%;
  overflow: hidden;
}

.bar {
  height: 100%;
  border-radius: var(--gl-radius-pill);
  background: linear-gradient(90deg, var(--gl-brand), var(--gl-primary));
}

.card-detail {
  margin: 8px 0 0;
  padding-top: 8px;
  border-top: 1px solid var(--gl-border-subtle);
  color: var(--gl-text-secondary);
  font-size: 12.5px;
  line-height: 1.6;
}

.proposal-action-card {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 12px;
  padding: 12px 16px;
  border: 1px solid var(--gl-brand-border);
  border-left: 3px solid var(--gl-brand);
  border-radius: var(--gl-radius-md);
  background: var(--gl-brand-soft);
}

.proposal-action-copy {
  flex: 1 1 220px;
  min-width: 0;
}

.proposal-badge {
  display: inline-block;
  margin-bottom: 4px;
  padding: 2px 8px;
  border-radius: var(--gl-radius-pill);
  background: var(--gl-bg-surface);
  color: var(--gl-brand-strong);
  font-size: 11px;
  font-weight: 700;
}

.proposal-action-copy p {
  margin: 0;
  color: var(--gl-text-secondary);
  font-size: 12px;
  line-height: 1.5;
}

.proposal-link {
  padding: 8px 16px;
  border: 1px solid var(--gl-brand);
  border-radius: var(--gl-radius-sm);
  background: var(--gl-brand);
  color: #ffffff;
  font: inherit;
  font-size: 13px;
  font-weight: 650;
  cursor: pointer;
  white-space: nowrap;
  transition: background var(--gl-duration-fast) var(--gl-ease);
}

.proposal-link:hover {
  background: var(--gl-brand-strong);
}

.suggested {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  padding-top: 2px;
}

.suggested button {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  background: var(--gl-bg-surface);
  border: 1px solid var(--gl-border);
  border-radius: var(--gl-radius-pill);
  padding: 7px 13px;
  text-align: left;
  color: var(--gl-text-secondary);
  cursor: pointer;
  font: inherit;
  font-size: 12.5px;
  font-weight: 500;
  transition:
    border-color var(--gl-duration-fast) var(--gl-ease),
    background var(--gl-duration-fast) var(--gl-ease),
    color var(--gl-duration-fast) var(--gl-ease);
}

.suggested button:hover:not(:disabled) {
  border-color: var(--gl-brand);
  background: var(--gl-brand-soft);
  color: var(--gl-brand-strong);
}

.suggested button:disabled {
  opacity: 0.5;
  cursor: default;
}

.suggest-arrow {
  color: var(--gl-brand);
  font-size: 12px;
}
</style>
