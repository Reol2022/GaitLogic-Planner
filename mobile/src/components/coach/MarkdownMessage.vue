<template>
  <view>
    <view v-for="(block, index) in blocks" :key="index" :class="blockClass(block.kind)">
      <scroll-view v-if="block.kind === 'table'" scroll-x class="table-wrap" @touchstart.stop="ignoreTouch">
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

    <!-- Responsive Term Explanation: bottom sheet on mobile, centered modal on desktop -->
    <view v-if="selected" class="term-backdrop" @click="selected = null">
      <view class="term-sheet liquid-glass" @click.stop="ignoreTouch">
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
        <view v-if="selected.applicability" class="callout callout-blue term-box">
          <text class="term-box-title">适用条件</text>
          <text class="term-box-copy">{{ selected.applicability }}</text>
        </view>
        <view v-if="selected.common_misconceptions" class="callout callout-amber term-box">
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
.heading-block { margin-top: 12px; margin-bottom: 6px; padding-bottom: 4px; border-bottom: 1px solid var(--rule); }
.list-block { margin-bottom: 5px; padding-left: 4px; }
.table-block { margin: 8px 0 10px; border: 1px solid var(--rule); border-radius: 12px; overflow: hidden; }
.table-wrap { width: 100%; }
.code-block { background-color: var(--wash); border: 1px solid var(--rule); border-radius: 11px; padding: 12px; margin-bottom: 10px; }
.code-text { color: var(--ink); font-size: 12.5px; line-height: 20px; }
.quote-block { background-color: var(--wash); border-left: 3px solid var(--vivid); border-radius: 0 10px 10px 0; padding: 9px 12px; margin: 8px 0 10px; }
.quote-text { color: var(--mut); font-size: 14px; line-height: 22px; }
.message-text { color: var(--ink); font-size: 14.5px; line-height: 1.76; }
.list-text { color: var(--ink); font-size: 14px; line-height: 1.68; }
.message-heading { color: var(--ink); font-size: 15.5px; font-weight: 720; line-height: 24px; }
.message-table-row { display: flex; flex-direction: row; }
.message-table-cell { width: 108px; flex-shrink: 0; padding: 7px 9px; border-bottom: 1px solid var(--rule); color: var(--ink); font-size: 12px; line-height: 18px; font-variant-numeric: tabular-nums; }
.table-heading { background-color: var(--wash); color: var(--mut); font-weight: 700; }

/* V7.1 Soft Dashed Highlight Term Button */
.term-link {
  padding: 1px 5px;
  margin: 0 1px;
  border-radius: 6px;
  background-color: var(--soft);
  color: var(--a);
  font-weight: 650;
  border-bottom: 1.5px dashed var(--a);
  cursor: pointer;
}

.term-backdrop {
  position: fixed;
  inset: 0;
  z-index: 1600;
  background-color: var(--tone-backdrop);
  /* #ifdef H5 */
  backdrop-filter: blur(4px);
  -webkit-backdrop-filter: blur(4px);
  /* #endif */
  display: flex;
  flex-direction: column;
  justify-content: flex-end;
  align-items: center;
}
.term-sheet {
  width: 100%;
  max-width: 520px;
  border-radius: 26px 26px 0 0;
  padding: 12px 20px 28px;
  padding-bottom: calc(28px + env(safe-area-inset-bottom));
  display: flex;
  flex-direction: column;
  background-color: var(--sheet);
}
.term-sheet-handle {
  width: 38px;
  height: 4px;
  border-radius: 2px;
  background-color: var(--rule);
  align-self: center;
  margin-bottom: 14px;
}
.term-sheet-head { display: flex; flex-direction: row; justify-content: space-between; align-items: flex-start; margin-bottom: 10px; }
.term-sheet-titles { flex: 1; display: flex; flex-direction: column; padding-right: 10px; }
.term-category { align-self: flex-start; padding: 2px 9px; border-radius: 999px; background-color: var(--soft); color: var(--a); font-size: 11px; font-weight: 650; margin-bottom: 6px; }
.term-sheet-title { color: var(--ink); font-size: 18px; font-weight: 750; line-height: 24px; }
.term-sheet-en { color: var(--dim); font-size: 12px; line-height: 18px; margin-top: 2px; }
.term-definition { color: var(--ink); font-size: 14px; line-height: 22px; margin-bottom: 6px; }
.term-box { display: flex; flex-direction: column; margin-top: 8px; }
.term-box-title { color: var(--ink); font-size: 12px; font-weight: 700; margin-bottom: 3px; }
.term-box-copy { color: var(--mut); font-size: 13px; line-height: 20px; }
.source-text { font-size: 11px; color: var(--dim); margin-top: 12px; line-height: 18px; }
.close-term { margin: 0; padding: 0 12px; height: 30px; line-height: 30px; font-size: 12px; font-weight: 600; color: var(--mut); background-color: var(--wash); border-radius: 999px; border: 1px solid var(--rule); }

/* #ifdef H5 */
@media (min-width: 768px) {
  .term-backdrop {
    justify-content: center;
    padding: 24px;
  }
  .term-sheet {
    border-radius: 24px;
    padding: 22px 24px 24px;
  }
  .term-sheet-handle {
    display: none;
  }
}
/* #endif */
</style>
