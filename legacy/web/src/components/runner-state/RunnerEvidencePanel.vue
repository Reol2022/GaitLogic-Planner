<template>
  <details v-if="report" class="evidence-panel">
    <summary>训练证据概览 · {{ report.as_of }}</summary>
    <p>这是现有数据的覆盖情况，不是训练安全许可。</p>
    <dl>
      <template v-for="item in dimensions" :key="item.key">
        <dt>{{ item.title }}</dt>
        <dd>{{ item.text }}</dd>
      </template>
    </dl>
  </details>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import request from "@/api/request";

type Evidence = { status: string; samples: number | null; eligible: number | null; facts: Record<string, unknown> };
type Report = { as_of: string; dimensions: Record<string, Evidence> };
const report = ref<Report | null>(null);
const props = defineProps<{ asOf?: string }>();
const titles: Record<string, string> = {
  fitness: "跑力", volume_load: "跑量", intensity_load: "强度与主观负荷", recovery: "恢复证据",
  training_response: "同类训练对比", readiness: "训练准备状态", data_confidence: "数据覆盖", data_freshness: "同步时效",
};
const status: Record<string, string> = {
  AVAILABLE: "有记录", PARTIAL: "部分证据", UNKNOWN: "证据不足", NOT_AUTHORIZED: "未授权",
};
const dimensions = computed(() => Object.entries(titles).flatMap(([key, title]) => {
  const result = report.value?.dimensions[key];
  if (!result) return [];
  const parts = [status[result.status] ?? "暂不可用"];
  if (result.samples != null && result.eligible != null && result.eligible > 0) {
    parts.push(`覆盖 ${result.samples}/${result.eligible}${key === "recovery" ? " 天" : " 堂"}`);
  }
  if (key === "volume_load" && typeof result.facts.distance_km === "number") parts.push(`${result.facts.distance_km} km`);
  if (key === "recovery" && typeof result.facts.hrv_baseline_median_ms === "number") parts.push(`历史 HRV 中位数 ${result.facts.hrv_baseline_median_ms} ms`);
  if (key === "data_freshness") {
    if (result.facts.freshness === "STALE") parts.push("设备同步数据可能已过期");
    if (result.facts.freshness === "FRESH") parts.push("最近同步成功");
  }
  return [{ key, title, text: parts.join(" · ") }];
}));
onMounted(async () => {
  try {
    report.value = await request.get<Report>("/training-intelligence/runner", {
      params: { as_of: props.asOf }, skipErrorMessage: true,
    });
  } catch {
    // The additive endpoint may be disabled; keep the existing report unchanged.
  }
});
</script>

<style scoped>
.evidence-panel { padding: 12px 14px; border: 1px solid var(--el-border-color); border-radius: 8px; }
summary { cursor: pointer; }
dl { display: grid; grid-template-columns: minmax(8em, auto) 1fr; gap: 6px 12px; }
dd { margin: 0; }
</style>
