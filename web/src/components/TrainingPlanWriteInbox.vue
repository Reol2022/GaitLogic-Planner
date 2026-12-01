<template>
  <section v-if="enabled" class="plan-inbox">
    <div class="inbox-heading">
      <strong>MCP 课表提案</strong>
      <el-button size="small" :disabled="busy" @click="load(true)">刷新状态</el-button>
    </div>
    <p v-if="error" role="alert">{{ error }}</p>
    <p v-else-if="!proposals.length">暂无课表提案。</p>
    <details v-for="item in proposals" :key="item.proposal_ref">
      <summary>{{ item.preview.operation.date }} · 第 {{ item.preview.operation.session_index }} 堂 · {{ states[item.state] ?? item.state }}</summary>
      <p>{{ item.preview.operation.operation === "CREATE" ? "新增训练" : "修改已有训练" }}</p>
      <div v-if="item.preview.before">
        <strong>修改前</strong><pre>{{ item.preview.before.planned_content }}</pre>
        <p>距离 {{ item.preview.before.distance_km ?? "未指定" }} km · 配速 {{ item.preview.before.pace_text ?? "未指定" }}</p>
      </div>
      <strong>提案内容</strong><pre>{{ item.preview.after.planned_content }}</pre>
      <p>类型 {{ item.preview.after.main_type_normalized }} · 距离 {{ item.preview.after.planned_distance_km ?? "未指定" }} km · 配速 {{ item.preview.after.target_pace_text ?? "未指定" }}</p>
      <p v-if="item.result?.verified">已写入并回读验证，课表 #{{ item.result.workout?.workout_id }}</p>
      <p v-else-if="item.result?.code" role="status">{{ conflicts[item.result.code] ?? "计划未写入，请重新生成提案。" }}</p>
      <el-button v-if="item.state === 'PENDING'" type="primary" :disabled="busy" @click="approve(item)">确认此提案</el-button>
    </details>
  </section>
</template>

<script setup lang="ts">
import { onMounted, ref } from "vue";
import { ElMessageBox } from "element-plus";
import request from "@/api/request";

type Proposal = {
  proposal_ref: string;
  content_hash: string;
  state: string;
  preview: {
    operation: { date: string; session_index: number; operation: string };
    before: { planned_content: string; distance_km: string | null; pace_text: string | null } | null;
    after: { planned_content: string; main_type_normalized: string; planned_distance_km: string | null; target_pace_text: string | null };
  };
  result?: { verified: boolean; code?: string; workout?: { workout_id: number } } | null;
};
const states: Record<string, string> = {
  PENDING: "待确认", APPROVED: "已确认，待 MCP 执行", APPLIED: "已写入", EXPIRED: "已过期", CONFLICT: "冲突，未写入",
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

async function approve(item: Proposal) {
  busy.value = true;
  error.value = "";
  try {
    await ElMessageBox.confirm("确认后，发起提案的 MCP 客户端可执行这次课表变更。此操作本身不会写入计划。", "确认本地课表提案");
    const result = await request.post<Proposal>(`${path}/${encodeURIComponent(item.proposal_ref)}/approve`,
      { content_hash: item.content_hash }, { skipErrorMessage: true });
    proposals.value = proposals.value.map(p => p.proposal_ref === result.proposal_ref ? result : p);
  } catch (cause) {
    if (cause !== "cancel" && cause !== "close") error.value = "无法确认提案，可能已过期或发生变更，请刷新。";
  } finally {
    busy.value = false;
  }
}
onMounted(() => { void load(); });
</script>

<style scoped>
.plan-inbox { padding: 14px; border: 1px solid var(--el-border-color); border-radius: 8px; }
.inbox-heading { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
details { margin-top: 10px; }
summary { cursor: pointer; }
pre { white-space: pre-wrap; overflow-wrap: anywhere; }
</style>
