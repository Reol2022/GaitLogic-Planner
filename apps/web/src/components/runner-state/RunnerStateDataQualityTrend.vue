<template>
  <section class="history-card" aria-labelledby="quality-trend-title">
    <h2 id="quality-trend-title">数据质量变化</h2>
    <p class="section-note">这些数值仅表示数据覆盖情况，不表示状态判断表现或风险概率。</p>
    <div v-if="items.length" class="quality-table-wrap">
      <table><thead><tr><th>截止日期</th><th>数据完整度</th><th>证据覆盖程度</th><th>RPE 数据覆盖率</th><th>心率数据覆盖率</th></tr></thead>
      <tbody><tr v-for="item in items" :key="item.id"><td>{{ formatDate(item.data_cutoff_date) }}</td><td>{{ formatPercent(item.data_completeness) }}</td><td>{{ formatPercent(item.evidence_coverage) }}</td><td>{{ formatPercent(item.rpe_coverage_28d) }}</td><td>{{ formatPercent(item.heart_rate_coverage_28d) }}</td></tr></tbody></table>
    </div>
    <el-empty v-else :image-size="60" description="当前范围没有数据质量记录" />
  </section>
</template>

<script setup lang="ts">
import type { RunnerStateTimelineItem } from "@/types/runnerState";
import { formatDate, formatPercent } from "@/utils/runnerStateFormat";
defineProps<{ items: RunnerStateTimelineItem[] }>();
</script>

<style scoped>
.history-card {
  min-width: 0;
  padding: 18px 20px;
  border: 1px solid var(--edge);
  border-radius: var(--radius-lg);
  background: var(--paper);
  box-shadow: var(--sh);
}
h2 {
  margin: 0;
  color: var(--ink);
  font-size: 16.5px;
  font-weight: 700;
}
.section-note {
  margin: 6px 0 14px;
  color: var(--mut);
  font-size: 12.5px;
}
.quality-table-wrap {
  overflow-x: auto;
  -webkit-overflow-scrolling: touch;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
}
table {
  width: 100%;
  min-width: 560px;
  border-collapse: collapse;
  font-size: 13px;
  font-variant-numeric: tabular-nums;
}
th, td {
  padding: 10px 12px;
  border-bottom: 1px solid var(--rule);
  text-align: left;
  white-space: nowrap;
}
th:not(:first-child), td:not(:first-child) {
  text-align: right;
}
tbody tr:last-child td {
  border-bottom: 0;
}
th {
  color: var(--mut);
  background: var(--wash);
  font-size: 12px;
  font-weight: 680;
}
td {
  color: var(--ink);
}
@media (max-width: 680px) {
  .history-card { padding: 14px; }
}
</style>
