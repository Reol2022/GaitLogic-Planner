<template>
  <span class="term-text-root">
    <template v-for="(part, i) in parts" :key="i">
      <button
        v-if="part.term"
        type="button"
        class="term"
        :aria-expanded="selected?.term_id === part.term.term_id"
        @click.stop="toggleTerm(part.term)"
      >
        {{ part.text }}
      </button>
      <span v-else>{{ part.text }}</span>
    </template>
  </span>

  <div
    v-if="selected"
    class="term-overlay"
    role="dialog"
    aria-modal="false"
    :aria-label="`${selected.name_zh} 术语说明`"
    @click.self="selected = null"
  >
    <div class="term-popover gl-glass gl-glass--liquid" @click.stop>
      <header class="term-popover-head">
        <div class="term-title-group">
          <span v-if="selected.category" class="term-category">{{ categoryLabel(selected.category) }}</span>
          <h4>{{ selected.name_zh }} <small v-if="selected.name_en && selected.name_en !== selected.name_zh">{{ selected.name_en }}</small></h4>
        </div>
        <button type="button" class="term-close" aria-label="关闭术语说明" @click="selected = null">×</button>
      </header>

      <p class="term-definition">{{ selected.definition }}</p>

      <div class="term-sections">
        <div v-if="selected.applicability" class="term-box">
          <strong>适用条件</strong>
          <p>{{ selected.applicability }}</p>
        </div>
        <div v-if="selected.common_misconceptions" class="term-box is-caution">
          <strong>常见误解</strong>
          <p>{{ selected.common_misconceptions }}</p>
        </div>
      </div>

      <footer class="term-footer">
        <span>{{ selected.source_ids.join(" · ") }}</span>
        <span>v{{ selected.version }} · 通用术语说明</span>
      </footer>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from "vue";
import { termParts, type TermAnnotation } from "@gaitlogic/shared";

const props = defineProps<{ text: string; terms: TermAnnotation[] }>();
const selected = ref<TermAnnotation | null>(null);
const parts = computed(() => termParts(props.text, props.terms));

function toggleTerm(term: TermAnnotation) {
  selected.value = selected.value?.term_id === term.term_id ? null : term;
}

function categoryLabel(raw: string): string {
  const map: Record<string, string> = {
    physiology: "运动生理",
    recovery: "恢复信号",
    load: "训练负荷",
    pacing: "配速指标",
    training: "训练方法",
  };
  return map[raw.toLowerCase()] || raw;
}

function onKeydown(event: KeyboardEvent) {
  if (event.key === "Escape" && selected.value) selected.value = null;
}

onMounted(() => window.addEventListener("keydown", onKeydown));
onBeforeUnmount(() => window.removeEventListener("keydown", onKeydown));
</script>

<style scoped>
.term {
  display: inline;
  border: 0;
  border-bottom: 1.5px dashed color-mix(in srgb, var(--a) 72%, transparent);
  border-radius: 6px;
  padding: 1px 5px;
  margin: 0 1px;
  color: var(--a);
  background: color-mix(in srgb, var(--vivid) 12%, transparent);
  font: inherit;
  font-weight: 650;
  line-height: 1.45;
  cursor: pointer;
  transition: background-color var(--dur-fast) ease, color var(--dur-fast) ease;
}

.term:hover {
  background: var(--soft);
  color: var(--a);
}

.term:focus-visible {
  outline: 2px solid var(--vivid);
  outline-offset: 2px;
}

.term-overlay {
  position: fixed;
  inset: 0;
  z-index: var(--gl-z-popover, 2600);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 16px;
  background: var(--backdrop);
  backdrop-filter: blur(5px);
  -webkit-backdrop-filter: blur(5px);
}

.term-popover {
  width: min(440px, 100%);
  max-height: 82dvh;
  overflow-y: auto;
  padding: 18px 20px;
  border-radius: var(--radius-lg);
  background-color: var(--sheet);
  color: var(--ink);
  text-align: left;
  white-space: normal;
  animation: gl-msg-in 240ms var(--spring) both;
}

.term-popover-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  padding-bottom: 12px;
  border-bottom: 1px solid var(--gl-border-subtle);
}

.term-title-group {
  min-width: 0;
}

.term-category {
  display: inline-block;
  margin-bottom: 6px;
  padding: 2px 8px;
  border-radius: var(--gl-radius-pill);
  background: var(--gl-primary-soft);
  color: var(--gl-primary-strong);
  font-size: 11px;
  font-weight: 650;
}

.term-popover-head h4 {
  margin: 0;
  color: var(--gl-text-primary);
  font-size: 16px;
  font-weight: 700;
  line-height: 1.35;
}

.term-popover-head h4 small {
  display: inline-block;
  margin-left: 4px;
  color: var(--gl-text-muted);
  font-size: 12px;
  font-weight: 500;
}

.term-close {
  display: inline-grid;
  place-items: center;
  width: 28px;
  height: 28px;
  flex-shrink: 0;
  border: 1px solid var(--gl-border);
  border-radius: var(--gl-radius-sm);
  background: var(--gl-bg-subtle);
  color: var(--gl-text-secondary);
  font-size: 18px;
  line-height: 1;
  cursor: pointer;
}

.term-close:hover {
  background: var(--gl-bg-muted);
  color: var(--gl-text-primary);
}

.term-definition {
  margin: 12px 0;
  color: var(--gl-text-primary);
  font-size: 14px;
  line-height: 1.7;
}

.term-sections {
  display: grid;
  gap: 10px;
}

.term-box {
  padding: 10px 12px;
  border: 1px solid var(--gl-border-subtle);
  border-left: 3px solid var(--gl-brand);
  border-radius: var(--gl-radius-sm);
  background: var(--gl-bg-subtle);
}

.term-box.is-caution {
  border-left-color: var(--gl-warning);
  background: var(--gl-warning-bg);
}

.term-box strong {
  display: block;
  margin-bottom: 4px;
  color: var(--gl-text-primary);
  font-size: 12px;
  font-weight: 700;
}

.term-box p {
  margin: 0;
  color: var(--gl-text-secondary);
  font-size: 13px;
  line-height: 1.6;
}

.term-footer {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 6px 12px;
  margin-top: 14px;
  padding-top: 10px;
  border-top: 1px solid var(--gl-border-subtle);
  color: var(--gl-text-muted);
  font-size: 11px;
}

@media (max-width: 768px) {
  .term-overlay {
    align-items: flex-end;
    padding: 0;
  }

  .term-popover {
    width: 100%;
    border-radius: var(--gl-radius-lg) var(--gl-radius-lg) 0 0;
    padding: 18px 18px calc(22px + env(safe-area-inset-bottom, 0px));
  }
}
</style>
