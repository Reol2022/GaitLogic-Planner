<template>
  <view v-if="primaryBlocks.length || knowledgeItems.length || questions.length || actions.length" class="structure">
    <!-- Structured data / metric blocks (always compact & clear) -->
    <view v-for="block in primaryBlocks" :key="block.id" class="response-card">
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

    <!-- Collapsible On-Demand Knowledge References (V7.1 Accordion, collapsed by default) -->
    <view v-if="knowledgeItems.length" class="evidence-chain">
      <button
        class="ev-trigger"
        :aria-expanded="evOpen"
        @click="evOpen = !evOpen"
      >
        <view class="ev-left">
          <AppIcon name="shield" :size="14" :color="accentInk" />
          <text class="ev-title">训练知识依据</text>
          <text class="ev-count">{{ knowledgeItems.length }}</text>
        </view>
        <text :class="['ev-caret', { open: evOpen }]">{{ evOpen ? '收起' : '展开' }}</text>
      </button>
      <view :class="['ev-body', { open: evOpen }]">
        <view class="ev-body-inner">
          <view class="ev-list">
            <view v-for="(item, idx) in knowledgeItems" :key="item.key || idx" class="ev-item">
              <view class="card-head">
                <text class="ev-item-title">{{ item.title }}</text>
                <text v-if="item.level" class="kind-pill ev-pill">{{ item.level }}</text>
              </view>
              <text v-if="item.source" class="source">{{ item.source }}</text>
              <text v-if="item.detail" class="detail-copy">{{ item.detail }}</text>
            </view>
          </view>
        </view>
      </view>
    </view>

    <!-- Proposal Card (Always prominent, requires explicit confirmation) -->
    <view v-for="action in actions" :key="action.proposal_id" class="proposal-card">
      <view class="proposal-head">
        <AppIcon name="flag" :size="14" :color="warnInk" />
        <text class="proposal-pill">训练计划草案 · 需确认</text>
      </view>
      <text class="proposal-hint">不会自动改动正式课表，请在复盘页核对前后差异后确认应用。</text>
      <button class="proposal-button" @click="emit('proposal', action.proposal_id)">打开方案并核对 ↗</button>
    </view>

    <!-- Suggested Follow-up Questions -->
    <view v-if="questions.length" class="suggestions">
      <button
        v-for="question in questions"
        :key="question.id"
        class="suggestion"
        :disabled="disabled"
        @click="emit('question', question)"
      >{{ question.question }} ↗</button>
    </view>
  </view>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { themeTokens } from '../../services/theme'
import AppIcon from '../common/AppIcon.vue'
import {
  visibleBlocks,
  visibleQuestions,
  visibleActions,
  displayMetric,
  type CoachPresentation,
  type SuggestedQuestion,
} from '../../utils/coachPresentation'

import type { EvidenceRef } from '../../types/contracts'

const props = defineProps<{ presentation?: CoachPresentation | null; evidenceRefs?: EvidenceRef[]; disabled?: boolean }>()
const emit = defineEmits<{ (e: 'question', question: SuggestedQuestion): void; (e: 'proposal', id: number): void }>()

const evOpen = ref(false)
const accentInk = computed(() => themeTokens.value['--a'])
const warnInk = computed(() => themeTokens.value['--warn'])

const allBlocks = computed(() => visibleBlocks(props.presentation).filter((b) => b.type !== 'warning_card'))
const primaryBlocks = computed(() =>
  allBlocks.value.filter((b) => b.type !== 'evidence_card' && b.type !== 'knowledge_citation'),
)

function evidenceLevelLabel(level?: string): string {
  const map: Record<string, string> = {
    META_ANALYSIS: '荟萃分析',
    SYSTEMATIC_REVIEW: '系统综述',
    RCT: '随机对照',
    COHORT: '队列研究',
    CONSENSUS: '专家共识',
    TEXTBOOK: '教材文献',
    SECONDARY_REFERENCE: '二级参考',
    EXPERT_OPINION: '专家观点',
    GUIDELINE: '指南参考',
  }
  return level ? map[level.toUpperCase()] || '' : ''
}

const knowledgeItems = computed(() => {
  const seen = new Set<string>()
  const out: Array<{ key: string; title: string; source: string; detail: string; level: string }> = []
  for (const ref of props.evidenceRefs || []) {
    const title = (ref.title || ref.source_title || '').trim()
    if (!title) continue
    const key = title.toLowerCase() + '|' + (ref.section || '')
    if (seen.has(key)) continue
    seen.add(key)
    out.push({
      key,
      title,
      source: [ref.source_title && ref.source_title !== ref.title ? ref.source_title : '', ref.section || ''].filter(Boolean).join(' · '),
      detail: ref.excerpt || '',
      level: evidenceLevelLabel(ref.evidence_level),
    })
  }
  for (const block of allBlocks.value.filter((b) => b.type === 'knowledge_citation')) {
    const title = (block.title || '').trim()
    if (!title) continue
    const key = title.toLowerCase() + '|' + (block.source_label || '')
    if (seen.has(key) || out.some((item) => item.title.toLowerCase() === title.toLowerCase())) continue
    seen.add(key)
    out.push({
      key: block.id || key,
      title,
      source: block.source_label || '',
      detail: block.detail || '',
      level: '',
    })
  }
  return out
})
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
.structure { margin-top: 10px; display: flex; flex-direction: column; gap: 8px; }
.response-card {
  padding: 12px 14px;
  border: 1px solid var(--rule);
  border-radius: 13px;
  background-color: var(--wash);
  display: flex;
  flex-direction: column;
}
.card-head { display: flex; flex-direction: row; align-items: center; flex-wrap: wrap; gap: 6px; margin-bottom: 3px; }
.kind-pill { padding: 2px 8px; border-radius: 999px; background-color: var(--soft); color: var(--a); font-size: 11px; font-weight: 650; }
.ev-pill { background-color: var(--paper); border: 1px solid var(--rule); }
.heading { font-size: 13.5px; font-weight: 700; color: var(--ink); }
.source { font-size: 11px; color: var(--dim); margin-bottom: 5px; font-variant-numeric: tabular-nums; }
.metric-row { padding-top: 7px; padding-bottom: 7px; border-top: 1px solid var(--rule); display: flex; flex-direction: column; }
.metric-line { display: flex; flex-direction: row; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 6px; }
.row-label { font-size: 12.5px; color: var(--mut); font-weight: 600; }
.metric-chips { display: flex; flex-direction: row; flex-wrap: wrap; gap: 5px; }
.metric-chip { font-size: 12px; font-weight: 680; color: var(--ink); background-color: var(--paper); padding: 2px 8px; border-radius: 7px; border: 1px solid var(--rule); font-variant-numeric: tabular-nums; }
.track { height: 7px; background-color: var(--paper); border-radius: 4px; margin-top: 6px; overflow: hidden; }
.bar { height: 7px; background-color: var(--vivid); border-radius: 4px; }
.detail-copy { font-size: 12px; color: var(--mut); line-height: 19px; margin-top: 4px; }

/* Collapsible evidence accordion */
.evidence-chain {
  border-top: 1px solid var(--rule);
  border-bottom: 1px solid var(--rule);
}
.ev-trigger {
  width: 100%;
  display: flex;
  flex-direction: row;
  align-items: center;
  justify-content: space-between;
  padding: 9px 2px;
  margin: 0;
  border: 0;
  background: transparent;
  text-align: left;
}
.ev-left {
  display: flex;
  flex-direction: row;
  align-items: center;
  gap: 6px;
}
.ev-title {
  font-size: 12.5px;
  font-weight: 650;
  color: var(--ink);
}
.ev-count {
  font-size: 11px;
  font-weight: 600;
  color: var(--dim);
  background-color: var(--wash);
  padding: 1px 7px;
  border-radius: 999px;
}
.ev-caret {
  font-size: 12px;
  color: var(--dim);
  transition: color 0.18s ease;
}
.ev-caret.open {
  color: var(--a);
  font-weight: 600;
}
.ev-body {
  display: grid;
  grid-template-rows: 0fr;
  opacity: 0;
  transition: grid-template-rows 0.28s var(--gl-curve), opacity 0.22s ease;
}
.ev-body.open {
  grid-template-rows: 1fr;
  opacity: 1;
}
.ev-body-inner {
  min-height: 0;
  overflow: hidden;
}
.ev-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 4px 0 12px;
}
.ev-item {
  padding: 10px 12px;
  border-radius: 11px;
  background-color: var(--wash);
  border: 1px solid var(--rule);
}
.ev-item-title {
  font-size: 12.5px;
  font-weight: 650;
  color: var(--ink);
}
.ev-metric-line {
  display: flex;
  flex-direction: row;
  justify-content: space-between;
  gap: 8px;
  padding: 4px 0;
  font-size: 12px;
  border-top: 1px solid var(--rule);
}
.ev-row-label { color: var(--mut); }
.ev-row-val { color: var(--ink); font-weight: 600; text-align: right; font-variant-numeric: tabular-nums; }

/* Proposal card */
.proposal-card {
  padding: 13px 14px;
  border: 1px solid var(--tone-warning-line);
  border-left: 3.5px solid var(--tone-warning-line);
  border-radius: 13px;
  background-color: var(--tone-warning-bg);
  display: flex;
  flex-direction: column;
}
.proposal-head {
  display: flex;
  flex-direction: row;
  align-items: center;
  gap: 6px;
  margin-bottom: 5px;
}
.proposal-pill {
  font-size: 11.5px;
  font-weight: 700;
  color: var(--warn);
}
.proposal-hint {
  font-size: 12.5px;
  color: var(--mut);
  line-height: 19px;
  margin-bottom: 10px;
}
.proposal-button {
  margin: 0;
  padding: 0 14px;
  height: 38px;
  line-height: 38px;
  border-radius: 11px;
  border: 0;
  background-color: var(--vivid);
  color: var(--on);
  font-size: 13px;
  font-weight: 650;
}

.suggestions {
  display: flex;
  flex-direction: row;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 2px;
}
.suggestion {
  padding: 7px 12px;
  margin: 0;
  border-radius: 999px;
  border: 1px solid var(--rule);
  background-color: var(--wash);
  font-size: 12.5px;
  font-weight: 550;
  color: var(--ink);
  text-align: left;
  line-height: 18px;
}
/* #ifdef H5 */
.suggestion:hover:not([disabled]) {
  background-color: var(--soft);
  border-color: var(--mid);
  color: var(--a);
}
/* #endif */
</style>
