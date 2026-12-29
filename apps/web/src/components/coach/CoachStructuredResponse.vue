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
} from "@gaitlogic/shared";

const props = defineProps<{ presentation?: CoachPresentation | null; disabled?: boolean; hideKnowledgeBlocks?: boolean }>();
const emit = defineEmits<{ (e: "question", question: SuggestedQuestion): void; (e: "proposal", id: number): void }>();

const blocks = computed(() =>
  visibleBlocks(props.presentation).filter(
    (block) => block.type !== "warning_card" && !(props.hideKnowledgeBlocks && block.type === "knowledge_citation"),
  ),
);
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
  border: 1px solid var(--edge);
  border-radius: var(--radius-md);
  background: var(--paper);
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
  border-radius: var(--radius-pill);
  background: var(--soft);
  color: var(--a);
  font-size: 11px;
  font-weight: 680;
}

.card-title-row strong {
  color: var(--ink);
  font-size: 14px;
  font-weight: 680;
}

.card-source {
  color: var(--dim);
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
  border-top: 1px solid var(--rule);
  font-size: 13px;
}

.row-label {
  color: var(--mut);
  font-weight: 560;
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
  padding: 3px 9px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-xs);
  background: var(--wash);
}

.metric-chip small {
  color: var(--mut);
  font-size: 11px;
}

.metric-chip b {
  color: var(--ink);
  font-weight: 700;
}

.bar-track {
  height: 7px;
  border-radius: var(--radius-pill);
  background: var(--wash);
  flex-basis: 100%;
  overflow: hidden;
}

.bar {
  height: 100%;
  border-radius: var(--radius-pill);
  background: linear-gradient(90deg, var(--vivid), var(--a));
}

.card-detail {
  margin: 8px 0 0;
  padding-top: 8px;
  border-top: 1px solid var(--rule);
  color: var(--mut);
  font-size: 12.5px;
  line-height: 1.6;
}

.proposal-action-card {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 12px;
  padding: 13px 16px;
  border: 1px solid color-mix(in srgb, var(--vivid) 32%, var(--edge));
  border-radius: var(--radius-md);
  background: var(--soft);
}

.proposal-action-copy {
  flex: 1 1 220px;
  min-width: 0;
}

.proposal-badge {
  display: inline-block;
  margin-bottom: 4px;
  padding: 2px 9px;
  border-radius: var(--radius-pill);
  background: var(--paper);
  color: var(--a);
  font-size: 11px;
  font-weight: 700;
}

.proposal-action-copy p {
  margin: 0;
  color: var(--mut);
  font-size: 12.5px;
  line-height: 1.5;
}

.proposal-link {
  padding: 8px 16px;
  border: 0;
  border-radius: var(--radius-sm);
  background: var(--vivid);
  color: var(--on);
  font: inherit;
  font-size: 13px;
  font-weight: 660;
  cursor: pointer;
  white-space: nowrap;
  box-shadow: 0 3px 10px var(--vivid-glow);
  transition: transform var(--dur-instant) var(--curve), filter var(--dur-fast) ease;
}

.proposal-link:hover {
  filter: brightness(1.05);
}

.proposal-link:active {
  transform: scale(0.96);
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
  background: var(--paper);
  border: 1px solid var(--edge);
  border-radius: var(--radius-pill);
  padding: 7px 13px;
  text-align: left;
  color: var(--ink);
  cursor: pointer;
  font: inherit;
  font-size: 12.5px;
  font-weight: 520;
  transition:
    border-color var(--dur-fast) ease,
    background-color var(--dur-fast) ease,
    color var(--dur-fast) ease,
    transform var(--dur-instant) var(--curve);
}

.suggested button:hover:not(:disabled) {
  border-color: color-mix(in srgb, var(--vivid) 40%, var(--edge));
  background: var(--soft);
  color: var(--a);
}

.suggested button:active:not(:disabled) {
  transform: scale(0.97);
}

.suggested button:disabled {
  opacity: 0.5;
  cursor: default;
}

.suggest-arrow {
  color: var(--icon-accent);
  font-size: 12px;
}
</style>
