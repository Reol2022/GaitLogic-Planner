<template>
  <view v-if="blocks.length || questions.length || actions.length" class="structure">
    <view v-for="block in blocks" :key="block.id" class="response-card">
      <view class="card-head">
        <text class="kind-pill">{{ blockTypeLabel(block.type) }}</text>
        <text class="heading">{{ block.title }}</text>
      </view>
      <text class="source">{{ block.source_label }} {{ block.range_start ?? '' }} {{ block.range_end && block.range_end !== block.range_start ? '至 ' + block.range_end : '' }}</text>
      <view v-for="row in block.rows" :key="row.label" class="metric-row">
        <view class="metric-line">
          <text class="row-label">{{ row.label }}</text>
          <view class="metric-chips">
            <text v-for="m in row.metrics" :key="m.label" class="metric-chip">{{ m.label }} {{ displayMetric(m) }}</text>
          </view>
        </view>
        <view v-if="block.type === 'training_volume_chart' && row.metrics.length" class="track">
          <view class="bar" :style="{ width: barWidth(block.rows.map(r => r.metrics[0]?.value ?? 0), row.metrics[0].value) }" />
        </view>
      </view>
      <text v-if="block.detail" class="detail-copy">{{ block.detail }}</text>
    </view>

    <view v-for="action in actions" :key="action.proposal_id" class="proposal-card">
      <text class="proposal-pill">训练计划草案 · 需确认</text>
      <text class="proposal-hint">不会自动改动正式课表，请在复盘页核对后确认应用。</text>
      <button class="proposal-button" @click="emit('proposal', action.proposal_id)">打开方案并核对 ↗</button>
    </view>

    <button
      v-for="question in questions"
      :key="question.id"
      class="suggestion"
      :disabled="disabled"
      @click="emit('question', question)"
    >{{ question.question }} ↗</button>
  </view>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import {
  visibleBlocks,
  visibleQuestions,
  visibleActions,
  displayMetric,
  type CoachPresentation,
  type SuggestedQuestion,
} from '../../utils/coachPresentation'

const props = defineProps<{ presentation?: CoachPresentation | null; disabled?: boolean }>()
const emit = defineEmits<{ (e: 'question', question: SuggestedQuestion): void; (e: 'proposal', id: number): void }>()

const blocks = computed(() => visibleBlocks(props.presentation).filter(b => b.type !== 'warning_card'))
const actions = computed(() => visibleActions(props.presentation))
const questions = computed(() => visibleQuestions(props.presentation))

function blockTypeLabel(type: string): string {
  const labels: Record<string, string> = {
    metric_card: '训练指标',
    metric_comparison: '指标对比',
    training_volume_chart: '跑量分布',
    training_splits: '分段明细',
    evidence_card: '训练事实',
    knowledge_citation: '知识依据',
    training_proposal: '计划草案',
  }
  return labels[type] || '结构化数据'
}

function barWidth(values: number[], value: number): string {
  return Math.max(4, (value / Math.max(...values, 1)) * 100) + '%'
}
</script>

<style scoped>
.structure { margin-top: 12px; display: flex; flex-direction: column; }
.response-card { padding: 13px 14px; border: 1px solid; border-color: var(--tone-line); border-radius: 12px; background-color: var(--tone-surface); margin-bottom: 10px; display: flex; flex-direction: column; }
.card-head { display: flex; flex-direction: row; align-items: center; flex-wrap: wrap; margin-bottom: 4px; }
.kind-pill { padding: 2px 8px; border-radius: 999px; background-color: var(--tone-primary-soft); color: var(--tone-primary-ink); font-size: 11px; font-weight: 600; margin-right: 8px; }
.heading { font-size: 14px; font-weight: 700; color: var(--tone-text); }
.source { font-size: 11px; color: var(--tone-muted); margin-bottom: 6px; font-variant-numeric: tabular-nums; }
.metric-row { padding-top: 8px; padding-bottom: 8px; border-top: 1px solid; border-top-color: var(--tone-line); display: flex; flex-direction: column; }
.metric-line { display: flex; flex-direction: row; justify-content: space-between; align-items: center; flex-wrap: wrap; }
.row-label { font-size: 13px; color: var(--tone-text-secondary); font-weight: 600; margin-right: 8px; }
.metric-chips { display: flex; flex-direction: row; flex-wrap: wrap; }
.metric-chip { font-size: 12px; font-weight: 650; color: var(--tone-text); background-color: var(--tone-soft); padding: 3px 8px; border-radius: 6px; margin-left: 6px; margin-top: 2px; font-variant-numeric: tabular-nums; }
.track { height: 7px; background-color: var(--tone-control); border-radius: 4px; margin-top: 7px; overflow: hidden; }
.bar { height: 7px; background-color: var(--tone-primary); border-radius: 4px; }
.detail-copy { font-size: 12px; color: var(--tone-text-secondary); line-height: 19px; margin-top: 6px; }
.proposal-card { padding: 13px 14px; border: 1px solid; border-color: var(--tone-brand); border-left-width: 3px; border-radius: 12px; background-color: var(--tone-blue-soft); margin-bottom: 10px; display: flex; flex-direction: column; }
.proposal-pill { align-self: flex-start; padding: 2px 8px; border-radius: 999px; background-color: var(--tone-surface); color: var(--tone-brand); font-size: 11px; font-weight: 700; margin-bottom: 6px; }
.proposal-hint { font-size: 12px; color: var(--tone-text-secondary); line-height: 19px; margin-bottom: 10px; }
.proposal-button { margin: 0; padding: 0 14px; line-height: 38px; border-radius: 9px; border: 0; background-color: var(--tone-brand); color: #ffffff; font-size: 13px; font-weight: 600; }
.suggestion { padding: 9px 13px; margin: 0 0 7px; border-radius: 999px; border: 1px solid; border-color: var(--tone-line); background-color: var(--tone-surface); font-size: 13px; color: var(--tone-text); text-align: left; line-height: 20px; }
</style>
