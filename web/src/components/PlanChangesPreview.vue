<template>
  <div class="changeset">
    <p>请核对所有操作。新周期只保存为草稿，不会启用；确认不会立即写入日历。</p>
    <ol>
      <li v-for="entry in entries" :key="entry.index">
        <strong>{{ labels[entry.operation] ?? entry.operation }} · {{ entry.ref }}</strong>
        <p v-if="entry.before?.workout_date || entry.after?.workout_date">
          {{ entry.before?.workout_date ?? "未安排" }}<span v-if="entry.before?.session_index"> 第 {{ entry.before.session_index }} 堂</span>
          → {{ entry.after?.workout_date }}<span v-if="entry.after?.session_index"> 第 {{ entry.after.session_index }} 堂</span>
        </p>
        <p v-if="entry.cancellation_reason">取消原因：{{ entry.cancellation_reason }}</p>
        <details>
          <summary>完整前后内容及资源引用</summary>
          <pre v-if="entry.before">变更前：{{ JSON.stringify(entry.before, null, 2) }}</pre>
          <pre>变更后：{{ JSON.stringify(entry.after, null, 2) }}</pre>
          <pre v-if="entry.template_source">模板来源：{{ JSON.stringify(entry.template_source, null, 2) }}</pre>
        </details>
      </li>
    </ol>
    <div v-if="weeks.length">
      <strong>完整周期周计划对比（仅所选周期内有日期的课表）</strong>
      <section v-for="week in weeks" :key="`${week.cycle}:${week.week_start}`">
        <p>周期 {{ week.cycle }} · {{ week.week_start }} 周</p>
        <p>跑量 {{ metric(week.before?.distance_km, "km") }} → {{ metric(week.after?.distance_km, "km") }}</p>
        <p>节奏／间歇主课距离 {{ metric(week.before?.quality_run_distance_km, "km") }} → {{ metric(week.after?.quality_run_distance_km, "km") }}</p>
        <p>时长 {{ metric(week.before?.duration_s, "秒") }} → {{ metric(week.after?.duration_s, "秒") }}</p>
        <p>明确的恢复跑日 {{ week.before?.explicit_recovery_days ?? "未知" }} → {{ week.after?.explicit_recovery_days ?? "未知" }}</p>
      </section>
    </div>
    <details v-if="receipts">
      <summary>已持久化的资源及版本</summary>
      <pre>{{ JSON.stringify(receipts, null, 2) }}</pre>
    </details>
  </div>
</template>

<script setup lang="ts">
import { computed } from "vue";

const props = defineProps<{ preview: unknown; receipts?: unknown }>();
type Metric = { kind: string; value: number | null };
type WeekSummary = { distance_km: Metric; quality_run_distance_km: Metric; duration_s: Metric; explicit_recovery_days: number };
type Entry = { index: number; operation: string; ref: string | number; before: Record<string, unknown> | null;
  after: Record<string, unknown>; cancellation_reason?: string; template_source?: unknown };
type Preview = { entries?: Entry[]; impact?: { weekly?: { cycle: string | number; week_start: string; before: WeekSummary; after: WeekSummary }[] } };
const entries = computed(() => (props.preview as Preview)?.entries ?? []);
const weeks = computed(() => (props.preview as Preview)?.impact?.weekly ?? []);
const labels: Record<string, string> = {
  CREATE_CYCLE: "创建草稿周期", RESIZE_CYCLE: "调整周期结束日", CREATE_PHASE: "新增阶段", UPDATE_PHASE: "修改阶段", ARCHIVE_PHASE: "归档阶段",
  CREATE_TEMPLATE: "新增课程模板", UPDATE_TEMPLATE: "修改课程模板", SCHEDULE_TEMPLATE: "从模板安排课程",
  CREATE_WORKOUT: "新增课程", UPDATE_WORKOUT: "修改课程", MOVE_WORKOUT: "移动课程", CANCEL_WORKOUT: "取消课程",
};
function metric(value: Metric | undefined, unit: string): string {
  if (value?.value == null || value.kind === "UNKNOWN") return "未知";
  return `${value.kind === "ESTIMATED" ? "约 " : ""}${value.value} ${unit}`;
}
</script>

<style scoped>
.changeset pre { white-space: pre-wrap; overflow-wrap: anywhere; }
.changeset li, .changeset section { margin-block: 8px; }
</style>
