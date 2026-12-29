<template>
  <section class="runner-summary" :class="`tone-${summary.tone}`" aria-labelledby="runner-state-summary-title">
    <el-icon class="summary-icon"><component :is="icon" /></el-icon>
    <div>
      <span class="summary-kicker">综合摘要</span>
      <h2 id="runner-state-summary-title">{{ summary.title }}</h2>
      <p>{{ summary.body }}</p>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed } from "vue";
import { CircleCheck, InfoFilled, TrendCharts, Warning } from "@element-plus/icons-vue";
import type { RunnerStateSummaryCopy } from "@/utils/runnerStateSummary";

const props = defineProps<{ summary: RunnerStateSummaryCopy }>();

const icon = computed(() => ({
  positive: CircleCheck,
  notice: TrendCharts,
  attention: Warning,
  neutral: InfoFilled,
})[props.summary.tone]);
</script>

<style scoped>
.runner-summary {
  display: grid;
  grid-template-columns: 44px minmax(0, 1fr);
  gap: 16px;
  align-items: start;
  padding: 20px;
  border: 1px solid var(--edge);
  border-radius: var(--radius-lg);
  background: var(--paper);
  box-shadow: var(--sh);
}

.runner-summary.tone-positive { border-color: color-mix(in srgb, var(--ok) 34%, var(--edge)); }
.runner-summary.tone-notice { border-color: color-mix(in srgb, var(--warn) 36%, var(--edge)); }
.runner-summary.tone-attention { border-color: color-mix(in srgb, var(--err) 34%, var(--edge)); }

.summary-icon {
  display: grid;
  place-items: center;
  width: 44px;
  height: 44px;
  border-radius: 14px;
  color: var(--icon-accent);
  background: var(--soft);
  font-size: 22px;
}

.summary-kicker { color: var(--mut); font-size: 12px; font-weight: 680; }
h2 { margin: 4px 0 0; color: var(--ink); font-size: 20px; font-weight: 720; }
p { margin: 6px 0 0; color: var(--mut); line-height: 1.65; }

@media (max-width: 520px) {
  .runner-summary { grid-template-columns: 36px minmax(0, 1fr); padding: 16px; }
  .summary-icon { width: 36px; height: 36px; font-size: 20px; }
  h2 { font-size: 18px; }
}
</style>
