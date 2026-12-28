<template>
  <section class="panel recent-activities" :aria-busy="loading" aria-label="最近设备活动">
    <header><div><h2>最近同步的实际活动</h2><p>最多展示最近 12 条设备活动，不代表完整时间段或所有手动日志。</p></div><el-button :loading="loading" @click="load">刷新</el-button></header>
    <el-alert v-if="error" :title="error" type="info" :closable="false" />
    <div v-if="loading && !activities.length" class="activity-skeletons" aria-hidden="true">
      <div v-for="n in 3" :key="n" class="activity-row activity-row--skeleton">
        <div style="flex: 1">
          <span class="gl-skeleton" style="display: block; height: 14px; width: 46%; margin-bottom: 7px" />
          <span class="gl-skeleton" style="display: block; height: 12px; width: 64%" />
        </div>
        <span class="gl-skeleton" style="width: 68px; height: 24px; border-radius: 8px" />
      </div>
    </div>
    <router-link
      v-for="item in activities"
      :key="item.id"
      :to="item.planned_workout_id ? `/workouts/${item.planned_workout_id}/log` : '/data-sync'"
      class="activity-row"
    >
      <div><strong>{{ item.activity_date }} · {{ item.activity_name || '跑步活动' }}</strong><p>{{ distance(item.distance_m) }} · 来源 {{item.provider}} · {{ statusLabel(item.processing_status) }}</p><small>{{ item.planned_workout_id ? '已关联计划，实际类型请以活动及关联结果为准' : '未关联计划，不直接认定为漏练或计划外训练' }}</small></div>
      <span class="activity-row__cta">{{ item.planned_workout_id ? '查看记录 ›' : '查看关联 ›' }}</span>
    </router-link>
    <p v-if="!loading && !error && !activities.length">还没有同步活动。可以连接设备，或从上方入口导入实际训练记录。</p>
  </section>
</template>
<script setup lang="ts">
import { onMounted, ref } from 'vue';
import { listSyncedActivities } from '@/api/dataSync';
import type { ExternalActivityRead } from '@/types/models';
import { statusLabel } from '@/utils/statusLabels';
const activities = ref<ExternalActivityRead[]>([]);
const loading = ref(false);
const error = ref('');
async function load() {
  if (loading.value) return;
  loading.value = true; error.value = '';
  try { activities.value = (await listSyncedActivities()).activities; }
  catch { error.value = '设备活动暂不可用或尚未开放。你仍可查看已有周期统计、手动日志或导入记录。'; }
  finally { loading.value = false; }
}
function distance(value?: number | string | null) { return value == null ? '距离缺失' : `${(Number(value) / 1000).toFixed(2)} km`; }
onMounted(load);
</script>
<style scoped>
.recent-activities {
  padding: 20px 22px;
}

.recent-activities header,
.recent-activities .activity-row {
  display: flex;
  gap: 16px;
  justify-content: space-between;
  align-items: center;
}

.recent-activities h2 {
  margin: 0;
  color: var(--gl-text-primary);
  font-size: 16px;
  font-weight: 650;
}

.recent-activities p {
  color: var(--gl-text-muted);
  font-size: 13px;
  margin: 4px 0 0;
  font-variant-numeric: tabular-nums;
}

.activity-skeletons {
  margin-top: 14px;
}

.recent-activities .activity-row {
  border-top: 1px solid var(--gl-border-subtle);
  padding: 13px 10px;
  margin: 0 -10px;
  border-radius: var(--gl-radius-sm);
  color: inherit;
  text-decoration: none;
  transition: background var(--gl-duration-fast) var(--gl-ease);
}

.recent-activities .activity-row:hover {
  background: var(--gl-bg-subtle);
}

.recent-activities .activity-row:first-of-type {
  margin-top: 14px;
}

.recent-activities .activity-row strong {
  color: var(--gl-text-primary);
  font-size: 14px;
  font-weight: 650;
  font-variant-numeric: tabular-nums;
}

.recent-activities small {
  display: block;
  margin-top: 3px;
  color: var(--gl-text-muted);
  font-size: 12px;
}

.activity-row__cta {
  color: var(--gl-text-secondary);
  font-size: 12.5px;
  font-weight: 600;
  white-space: nowrap;
  flex-shrink: 0;
}

.recent-activities .activity-row:hover .activity-row__cta {
  color: var(--gl-brand-strong);
}

@media (max-width: 640px) {
  .recent-activities {
    padding: 16px;
  }

  .recent-activities .activity-row {
    align-items: flex-start;
    flex-direction: column;
    gap: 8px;
  }
}
</style>
