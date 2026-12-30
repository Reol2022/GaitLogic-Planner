<template>
  <view>
    <view
      v-for="(block, index) in blocks"
      :key="index"
      :class="blockClass(block.kind)"
    >
      <scroll-view
        v-if="block.kind === 'table'"
        scroll-x
        class="table-wrap"
        @touchstart.stop="ignoreTouch"
      >
        <view v-for="(row, rowIndex) in block.rows" :key="rowIndex" class="message-table-row">
          <text
            v-for="(cell, cellIndex) in row"
            :key="cellIndex"
            :class="rowIndex === 0 ? 'message-table-cell table-heading' : 'message-table-cell'"
            selectable
          >
            <text
              v-for="(part, partIndex) in termParts(cell, annotations ?? [])"
              :key="partIndex"
              :class="part.term ? 'term-link' : ''"
              @click="selectTerm(part.term)"
            >{{ part.text }}</text>
          </text>
        </view>
      </scroll-view>
      <text v-else-if="block.kind === 'code'" class="code-text" selectable>{{ block.text }}</text>
      <text v-else :class="textClass(block.kind)" selectable>
        <text
          v-for="(part, partIndex) in termParts(block.text, annotations ?? [])"
          :key="partIndex"
          :class="part.term ? 'term-link' : ''"
          @click="selectTerm(part.term)"
        >{{ part.text }}</text>
      </text>
    </view>

    <!-- Touch-friendly Bottom Sheet for Term Explanations (Semantic parity with Web CoachTermText) -->
    <view v-if="selected" class="term-backdrop" @click="selected = null">
      <view class="term-sheet" @click.stop="ignoreTouch">
        <view class="term-sheet-handle" />
        <view class="term-sheet-head">
          <view class="term-sheet-titles">
            <text v-if="selected.category" class="term-category">{{ categoryLabel(selected.category) }}</text>
            <text class="term-sheet-title">{{ selected.name_zh }}</text>
            <text v-if="selected.name_en && selected.name_en !== selected.name_zh" class="term-sheet-en">{{ selected.name_en }}</text>
          </view>
          <button class="close-term" @click="selected = null">关闭</button>
        </view>
        <text class="term-definition">{{ selected.definition }}</text>
        <view v-if="selected.applicability" class="term-box">
          <text class="term-box-title">适用条件</text>
          <text class="term-box-copy">{{ selected.applicability }}</text>
        </view>
        <view v-if="selected.common_misconceptions" class="term-box term-box-caution">
          <text class="term-box-title">常见误解</text>
          <text class="term-box-copy">{{ selected.common_misconceptions }}</text>
        </view>
        <text class="source-text">{{ selected.source_ids.join(' · ') }} · v{{ selected.version }} · 通用术语说明</text>
      </view>
    </view>
  </view>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { termParts, type TermAnnotation } from '../../utils/coachPresentation'
import { markdownBlocks } from '../../utils/markdown'

const props = defineProps<{ content: string; annotations?: TermAnnotation[] }>()
const selected = ref<TermAnnotation | null>(null)

function selectTerm(term?: TermAnnotation): void {
  if (term) selected.value = term
}

function blockClass(kind: string): string {
  if (kind === 'code') return 'code-block'
  if (kind === 'quote') return 'quote-block'
  if (kind === 'heading') return 'heading-block'
  if (kind === 'list') return 'list-block'
  if (kind === 'table') return 'table-block'
  return 'message-block'
}

function textClass(kind: string): string {
  if (kind === 'heading') return 'message-heading'
  if (kind === 'quote') return 'quote-text'
  if (kind === 'list') return 'list-text'
  return 'message-text'
}

function categoryLabel(raw: string): string {
  const map: Record<string, string> = {
    physiology: '运动生理',
    recovery: '恢复信号',
    load: '训练负荷',
    pacing: '配速指标',
    training: '训练方法',
  }
  return map[raw.toLowerCase()] || raw
}

const blocks = computed(() => markdownBlocks(props.content))
function ignoreTouch(): void {}
</script>

<style scoped>
.message-block { margin-bottom: 8px; }
.heading-block { margin-top: 12px; margin-bottom: 6px; padding-bottom: 4px; border-bottom: 1px solid; border-bottom-color: var(--tone-line); }
.list-block { margin-bottom: 6px; padding-left: 4px; }
.table-block { margin-top: 8px; margin-bottom: 10px; border: 1px solid; border-color: var(--tone-line); border-radius: 10px; overflow: hidden; }
.table-wrap { width: 100%; }
.code-block { background-color: var(--tone-soft); border: 1px solid; border-color: var(--tone-line); border-radius: 10px; padding: 12px; margin-bottom: 10px; }
.code-text { color: var(--tone-text); font-size: 13px; line-height: 20px; }
.quote-block { background-color: var(--tone-soft); border-left: 3px solid; border-left-color: var(--tone-primary); border-radius: 0 8px 8px 0; padding: 9px 12px; margin-top: 8px; margin-bottom: 10px; }
.quote-text { color: var(--tone-text-secondary); font-size: 14px; line-height: 22px; }
.message-text { color: var(--tone-text); font-size: 15px; line-height: 24px; }
.list-text { color: var(--tone-text); font-size: 14px; line-height: 23px; }
.message-heading { color: var(--tone-text); font-size: 16px; font-weight: 700; line-height: 24px; }
.message-table-row { display: flex; flex-direction: row; }
.message-table-cell { width: 108px; flex-shrink: 0; padding: 7px 9px; border-bottom: 1px solid; border-bottom-color: var(--tone-line); color: var(--tone-text); font-size: 12px; line-height: 18px; font-variant-numeric: tabular-nums; }
.table-heading { background-color: var(--tone-soft); color: var(--tone-text-secondary); font-weight: 700; }
.term-link { color: var(--tone-primary-ink); text-decoration: underline; font-weight: 600; }
.term-backdrop { position: fixed; top: 0; right: 0; bottom: 0; left: 0; z-index: 999; background-color: var(--tone-backdrop); display: flex; flex-direction: column; justify-content: flex-end; }
.term-sheet { background-color: var(--tone-surface); border-top-left-radius: 18px; border-top-right-radius: 18px; padding: 12px 18px 28px; padding-bottom: calc(28px + env(safe-area-inset-bottom)); display: flex; flex-direction: column; }
.term-sheet-handle { width: 38px; height: 4px; border-radius: 2px; background-color: var(--tone-field-line); align-self: center; margin-bottom: 12px; }
.term-sheet-head { display: flex; flex-direction: row; justify-content: space-between; align-items: flex-start; margin-bottom: 10px; }
.term-sheet-titles { flex: 1; display: flex; flex-direction: column; padding-right: 10px; }
.term-category { align-self: flex-start; padding: 2px 8px; border-radius: 999px; background-color: var(--tone-primary-soft); color: var(--tone-primary-ink); font-size: 11px; font-weight: 600; margin-bottom: 6px; }
.term-sheet-title { color: var(--tone-text); font-size: 17px; font-weight: 700; line-height: 24px; }
.term-sheet-en { color: var(--tone-muted); font-size: 12px; line-height: 18px; margin-top: 2px; }
.term-definition { color: var(--tone-text); font-size: 14px; line-height: 22px; margin-bottom: 12px; }
.term-box { padding: 10px 12px; border-radius: 8px; background-color: var(--tone-soft); border-left: 3px solid; border-left-color: var(--tone-brand); margin-bottom: 8px; display: flex; flex-direction: column; }
.term-box-caution { background-color: var(--tone-warning-bg); border-left-color: var(--tone-warning-line); }
.term-box-title { color: var(--tone-text); font-size: 12px; font-weight: 700; margin-bottom: 4px; }
.term-box-copy { color: var(--tone-text-secondary); font-size: 13px; line-height: 20px; }
.source-text { font-size: 11px; color: var(--tone-muted); margin-top: 6px; line-height: 18px; }
.close-term { margin: 0; padding: 0 12px; line-height: 30px; font-size: 12px; font-weight: 600; color: var(--tone-text-secondary); background-color: var(--tone-control); border-radius: 8px; border: 0; }
</style>
