<template>
  <section v-if="shouldRender" class="plan-inbox">
    <div class="inbox-heading">
      <strong>MCP 课表提案</strong>
      <el-button size="small" :disabled="busy" @click="load(true)">刷新状态</el-button>
    </div>
    <p v-if="error" role="alert">{{ error }}</p>
    <p v-else-if="!proposals.length">暂无课表提案。</p>
    <details v-for="item in proposals" :key="item.proposal_ref">
      <summary>{{ item.preview.version === 4 ? "训练计划组合提案" : item.preview.library_preview ? libraryActions[item.preview.library_preview.operation] ?? "课程库提案" : `${entries(item).length} 堂课` }} · {{ states[item.state] ?? item.state }}<span v-if="item.preview.authorization_mode === 'DIRECT_WRITE'"> · 直接写入</span></summary>
      <PlanChangesPreview v-if="item.preview.version === 4" :preview="item.preview" :receipts="item.result?.operations" />
      <div v-if="item.preview.library_preview" class="entry">
        <template v-if="item.preview.library_preview.before">
          <strong>原课程模板与版本</strong>
          <pre>{{ JSON.stringify(item.preview.library_preview.before, null, 2) }}</pre>
        </template>
        <template v-if="item.preview.library_preview.after">
          <strong>提议的课程内容</strong>
          <pre>{{ JSON.stringify(item.preview.library_preview.after, null, 2) }}</pre>
        </template>
      </div>
      <p v-for="week in (item.preview.version === 4 ? [] : item.preview.impact?.weekly ?? [])" :key="week.week_start">
        {{ week.week_start }} 周 · 涉及 {{ week.changed_count }} 堂 · {{ week.planned_distance_delta_km == null ? '缺少计划距离，无法计算变化' : `改动堂次的净跑量变化 ${week.planned_distance_delta_km} km` }}
        <span v-if="week.planned_quality_session_delta != null"> · 节奏／间歇计划净变化 {{ week.planned_quality_session_delta }} 堂</span>
      </p>
      <div v-for="entry in entries(item)" :key="`${entry.operation.date}:${entry.operation.session_index}`" class="entry">
        <p>{{ entry.operation.date }} · 第 {{ entry.operation.session_index }} 堂 · {{ entry.operation.operation === "CREATE" ? "新增训练" : "修改已有训练" }}</p>
        <div v-if="entry.before">
          <strong>修改前</strong><pre>{{ entry.before.planned_content }}</pre>
          <p>距离 {{ entry.before.distance_km ?? "未指定" }} km · 配速 {{ entry.before.pace_text ?? "未指定" }}</p>
        </div>
        <strong>提案内容</strong><pre>{{ entry.after.planned_content }}</pre>
        <p>类型 {{ entry.after.main_type_normalized }} · 距离 {{ entry.after.planned_distance_km ?? "未指定" }} km · 配速 {{ entry.after.target_pace_text ?? "未指定" }}</p>
        <pre v-if="entry.after.focus_note">{{ entry.after.focus_note }}</pre>
      </div>
      <p v-if="item.result?.verified && item.preview.version === 4">组合提案已写入并回读验证。</p>
      <p v-else-if="item.result?.verified && item.result.template">模板 #{{ item.result.template.template_id }} · 版本 {{ item.result.template.revision }} 已回读验证</p>
      <p v-else-if="item.result?.verified">{{ item.result.workouts?.length ?? 1 }} 堂课已写入并回读验证<span v-if="item.result.workout">，课表 #{{ item.result.workout.workout_id }}</span></p>
      <p v-else-if="item.result?.code" role="status">{{ conflicts[item.result.code] ?? "计划未写入，请重新生成提案。" }}</p>
      <el-button v-if="item.state === 'PENDING'" type="primary" :disabled="busy" @click="approve(item)">确认此提案</el-button>
      <el-button v-if="item.state === 'PENDING' || item.state === 'APPROVED'" :disabled="busy" @click="approve(item, true)">拒绝提案</el-button>
    </details>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { ElMessageBox } from "element-plus";
import request from "@/api/request";
import PlanChangesPreview from "./PlanChangesPreview.vue";

const props = withDefaults(defineProps<{ hideWhenEmpty?: boolean }>(), {
  hideWhenEmpty: false,
});

type Entry = {
  operation: { date: string; session_index: number; operation: string };
  before: { planned_content: string; distance_km: string | null; pace_text: string | null } | null;
  after: { planned_content: string; main_type_normalized: string; planned_distance_km: string | null; target_pace_text: string | null; focus_note?: string | null };
};
type Proposal = {
  proposal_ref: string;
  content_hash: string;
  state: string;
  preview: Partial<Entry> & { version?: number; entries?: Entry[]; authorization_mode?: string;
    library_preview?: { operation: string; before: unknown; after: unknown };
    impact?: { weekly: { week_start: string; changed_count: number; planned_distance_delta_km: string | null;
      planned_quality_session_delta?: number }[] } };
  result?: { verified: boolean; code?: string; workout?: { workout_id: number }; workouts?: { workout_id: number }[];
    template?: { template_id: number; revision: number }; operations?: unknown } | null;
};
function entries(item: Proposal): Entry[] {
  const preview = item.preview;
  if (preview.version === 4) return [];
  if (preview.entries) return preview.entries;
  return preview.operation && preview.after ? [{ operation: preview.operation, before: preview.before ?? null, after: preview.after }] : [];
}
const states: Record<string, string> = {
  PENDING: "待确认", APPROVED: "已确认，待 MCP 执行", APPLIED: "已写入", EXPIRED: "已过期", CONFLICT: "冲突，未写入",
  REJECTED: "已拒绝",
};
const libraryActions: Record<string, string> = {
  CREATE_TEMPLATE: "新增课程模板", UPDATE_TEMPLATE: "修改课程模板",
  ARCHIVE_TEMPLATE: "归档课程模板", SCHEDULE_TEMPLATE: "将模板安排到训练日历",
};
const conflicts: Record<string, string> = {
  LOG_ASSOCIATED: "课表已有训练日志，不能覆盖。", SLOT_OCCUPIED: "该日期与序号已有课表。",
  VERSION_CONFLICT: "课表版本已变化，请重新生成提案。", PLAN_CHANGED: "课表或训练周期已变化，请重新生成提案。",
};
const emit = defineEmits<{ refresh: [] }>();
const proposals = ref<Proposal[]>([]);
const enabled = ref(false);
const busy = ref(false);
const error = ref("");
const path = "/training-plan-write/proposals";
const shouldRender = computed(() =>
  enabled.value && (!props.hideWhenEmpty || proposals.value.length > 0 || Boolean(error.value)),
);

async function load(refresh = false) {
  error.value = "";
  try {
    proposals.value = await request.get<Proposal[]>(path, { skipErrorMessage: true });
    enabled.value = true;
    if (refresh) emit("refresh");
  } catch {
    if (enabled.value) error.value = "读取提案失败，请重试。";
  }
}

async function approve(item: Proposal, reject = false) {
  busy.value = true;
  error.value = "";
  try {
    await ElMessageBox.confirm(reject ? "拒绝后，客户端不能执行这次变更。" : "确认后，获得权限的 MCP 客户端可执行此提案。确认本身不会写入。", reject ? "拒绝提案" : "确认提案", {
      confirmButtonText: reject ? "拒绝此提案" : "确认允许执行",
      cancelButtonText: "取消",
    });
    const result = await request.post<Proposal>(`${path}/${encodeURIComponent(item.proposal_ref)}/${reject ? 'reject' : 'approve'}`,
      { content_hash: item.content_hash,
        ...(!reject && item.preview.version === 4 ? { preview_contract: "TRAINING_PLAN_CHANGES_V1" } :
          !reject && item.preview.library_preview ? { preview_contract: "TRAINING_MANAGEMENT_V1" } : {}) }, { skipErrorMessage: true });
    proposals.value = proposals.value.map(p => p.proposal_ref === result.proposal_ref ? result : p);
    emit("refresh");
  } catch (cause) {
    if (cause !== "cancel" && cause !== "close") error.value = "无法更新提案，可能已过期或发生变更，请刷新。";
  } finally {
    busy.value = false;
  }
}
onMounted(() => { void load(); });
</script>

<style scoped>
.plan-inbox {
  padding: 16px 18px;
  border: 1px solid var(--edge);
  border-radius: var(--radius-lg);
  background: var(--paper);
  box-shadow: var(--sh);
}

.inbox-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.inbox-heading strong {
  color: var(--ink);
  font-size: 14.5px;
  font-weight: 680;
}

.plan-inbox > p {
  margin: 8px 0 0;
  color: var(--mut);
  font-size: 13px;
}

details {
  margin-top: 10px;
  padding: 10px 14px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  background: var(--wash);
}

summary {
  cursor: pointer;
  color: var(--ink);
  font-size: 13px;
  font-weight: 600;
}

pre {
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  font-family: var(--font-mono);
  font-size: 12px;
  padding: 8px 10px;
  border-radius: var(--radius-xs);
  background: var(--paper);
  border: 1px solid var(--rule);
  color: var(--ink);
}

.entry {
  border-bottom: 1px solid var(--rule);
  padding: 10px 0;
}

.entry:last-of-type {
  border-bottom: 0;
}
</style>
