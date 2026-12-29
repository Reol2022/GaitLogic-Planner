<template>
  <div class="page-stack training-plan-page">
    <PageHeader title="训练计划" subtitle="默认展示当前正在进行的训练周期。" />
    <TrainingJourney active="plan" />
    <nav class="experience-links" aria-label="计划相关操作"><router-link to="/training-calendar">按日历查看</router-link><router-link to="/welcome">创建或导入计划</router-link><router-link :to="coachEntry('plan')">和教练讨论安排</router-link></nav>

    <section v-if="!loading && !overview?.has_active_cycle && overview?.lifecycle?.state !== 'completed'" class="empty-panel">
      <div>
        <strong>当前没有生效中的训练周期</strong>
        <p>你可以先创建或导入一份计划，确认后再开始执行；也可以先记录训练。</p>
      </div>
      <div><el-button type="primary" @click="router.push('/welcome')">选择开始方式</el-button><el-button @click="router.push('/cycles')">已有计划：选择启用</el-button></div>
    </section>

    <section v-else-if="!loading && overview?.lifecycle?.state === 'completed'" class="empty-panel">
      <div>
        <strong>上一训练周期已完成</strong>
        <p>
          {{ overview.lifecycle.latest_completed_cycle?.name || "最近训练周期" }} 已结束。
          {{ overview.lifecycle.transition === "awaiting_next_cycle" ? "请创建或启用下一训练周期。" : "你可以查看下一周期安排。" }}
        </p>
      </div>
      <el-button type="primary" @click="router.push('/cycles')">管理训练周期</el-button>
    </section>

    <template v-else-if="loading && !overview">
      <section class="plan-hero" aria-busy="true" aria-label="正在加载训练计划">
        <div style="flex: 1">
          <span class="gl-skeleton" style="display: block; height: 13px; width: 72px; margin-bottom: 10px" />
          <span class="gl-skeleton" style="display: block; height: 26px; width: 46%; margin-bottom: 10px" />
          <span class="gl-skeleton" style="display: block; height: 14px; width: 62%" />
        </div>
        <div class="hero-actions">
          <span class="gl-skeleton" style="width: 88px; height: 32px; border-radius: 8px" />
          <span class="gl-skeleton" style="width: 88px; height: 32px; border-radius: 8px" />
        </div>
      </section>
      <section class="week-panel" aria-hidden="true">
        <div class="section-head">
          <span class="gl-skeleton" style="height: 16px; width: 140px" />
          <span class="gl-skeleton" style="height: 16px; width: 72px" />
        </div>
        <div class="week-list">
          <div v-for="n in 4" :key="n" class="week-item">
            <span class="gl-skeleton" style="height: 32px; width: 52px" />
            <div class="week-main">
              <span class="gl-skeleton" style="display: block; height: 14px; width: 56%; margin-bottom: 6px" />
              <span class="gl-skeleton" style="display: block; height: 12px; width: 38%" />
            </div>
            <span class="gl-skeleton" style="height: 22px; width: 54px; border-radius: 999px" />
          </div>
        </div>
      </section>
    </template>

    <template v-else>
      <section class="plan-hero">
        <div>
          <span class="eyebrow">当前周期</span>
          <h2>{{ overview?.active_cycle?.name || "读取中" }}</h2>
          <p>
            {{ dateRangeText }}
            <span v-if="overview?.current_block"> · {{ String(overview.current_block.name || "当前训练块") }}</span>
          </p>
        </div>
        <div class="hero-actions">
          <el-button type="primary" @click="router.push('/workouts')">查看计划</el-button>
          <el-button plain @click="router.push('/training-calendar')">训练日历</el-button>
        </div>
      </section>

      <section class="week-panel">
        <div class="section-head">
          <div>
            <strong>本周安排</strong>
            <span>{{ overview?.week_start }} 至 {{ overview?.week_end }}</span>
          </div>
          <el-button text @click="router.push('/workouts')">全部计划</el-button>
        </div>
        <div class="week-list">
          <router-link
            v-for="item in overview?.week_workouts || []"
            :key="item.id"
            :to="`/workouts/${item.id}/log`"
            class="week-item week-item--link"
          >
            <div class="week-date">
              <strong>{{ dayText(item.workout_date) }}</strong>
              <span>{{ item.weekday || "-" }}</span>
            </div>
            <div class="week-main">
              <p>{{ item.planned_content }}</p>
              <span>{{ item.planned_distance_km == null ? '距离未设置' : `${item.planned_distance_km} km` }} · {{ item.target_pace_text || "配速未设置" }}</span>
            </div>
            <div class="week-item-tail">
              <el-tag effect="plain">{{ statusLabel(item.workout_log?.status_normalized || "not_started") }}</el-tag>
              <el-icon class="week-item-arrow" aria-hidden="true"><ArrowRight /></el-icon>
            </div>
          </router-link>
          <el-empty v-if="!loading && (overview?.week_workouts || []).length === 0" description="本周暂无训练安排" />
        </div>
      </section>

      <section class="action-grid">
        <button v-for="action in overview?.primary_actions || []" :key="action.path" type="button" @click="router.push(action.path)">
          <el-icon><ArrowRight /></el-icon>
          <span>{{ action.label }}</span>
        </button>
      </section>

      <section class="panel advanced-panel"><el-collapse><el-collapse-item title="高级计划工具" name="advanced">
            <div class="advanced-grid">
              <router-link v-for="link in overview?.advanced_links || []" :key="link.path" :to="link.path">
                {{ link.label }}
              </router-link>
            </div>
      </el-collapse-item></el-collapse></section>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { useRouter } from "vue-router";
import { ArrowRight } from "@element-plus/icons-vue";
import { getTrainingPlanOverview } from "@/api/simplifiedWorkflow";
import type { TrainingPlanOverview } from "@/types/models";
import { statusLabel } from "@/utils/statusLabels";
import TrainingJourney from "@/components/common/TrainingJourney.vue";
import { coachEntry } from "@/utils/coreExperience";

const router = useRouter();
const loading = ref(false);
const overview = ref<TrainingPlanOverview | null>(null);

const dateRangeText = computed(() => {
  const cycle = overview.value?.active_cycle;
  if (!cycle) return "";
  return `${cycle.actual_start_date || cycle.start_date || "-"} 至 ${cycle.actual_end_date || cycle.end_date || "进行中"}`;
});

function dayText(value?: string | null) {
  if (!value) return "-";
  return value.slice(5);
}

async function load() {
  loading.value = true;
  try {
    overview.value = await getTrainingPlanOverview();
  } finally {
    loading.value = false;
  }
}

onMounted(load);
</script>

<style scoped>
.training-plan-page {
  gap: 14px;
}

.empty-panel,
.plan-hero,
.week-panel {
  border: 1px solid var(--card-border);
  border-radius: var(--card-radius);
  background: var(--paper);
  box-shadow: var(--card-shadow);
}

.empty-panel,
.plan-hero {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  padding: 18px;
}

.empty-panel strong,
.plan-hero h2,
.section-head strong {
  color: var(--ink);
}

.empty-panel p,
.plan-hero p,
.section-head span,
.week-main span {
  color: var(--mut);
}

.plan-hero h2 {
  margin: 4px 0;
  font-size: 24px;
}

.eyebrow {
  color: var(--vivid);
  font-size: 12px;
  font-weight: 700;
}

.hero-actions {
  display: flex;
  gap: 10px;
}

.week-panel {
  padding: 16px;
}

.section-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 10px;
}

.section-head > div {
  display: grid;
  gap: 2px;
}

.week-list {
  display: grid;
  gap: 8px;
}

.week-item {
  display: grid;
  grid-template-columns: 72px minmax(0, 1fr) auto;
  align-items: center;
  gap: 12px;
  padding: 12px;
  border: 1px solid var(--gl-border-subtle);
  border-radius: var(--gl-radius-sm);
  background: var(--gl-bg-subtle);
  color: inherit;
  text-decoration: none;
  transition: border-color var(--gl-duration-fast) var(--gl-ease), background-color var(--gl-duration-fast) var(--gl-ease);
}

.week-item--link:hover {
  border-color: var(--gl-brand-border);
  background: var(--gl-bg-surface);
}

.week-item-tail {
  display: inline-flex;
  align-items: center;
  gap: 8px;
}

.week-item-arrow {
  color: var(--gl-text-muted);
  font-size: 14px;
}

.week-date {
  display: grid;
  gap: 2px;
}

.week-date strong {
  color: var(--ink);
}

.week-date span {
  color: var(--mut);
  font-size: 12px;
}

.week-main {
  min-width: 0;
}

.week-main p {
  overflow: hidden;
  margin: 0 0 5px;
  color: var(--ink);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.action-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 10px;
}

.action-grid button,
.advanced-grid a {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
  padding: 12px 14px;
  border: 1px solid var(--edge);
  border-radius: var(--radius-sm);
  background: var(--paper);
  color: var(--ink);
  font: inherit;
  text-decoration: none;
  cursor: pointer;
  transition: border-color var(--dur-fast) ease, background-color var(--dur-fast) ease;
}

.action-grid button:hover,
.advanced-grid a:hover {
  border-color: color-mix(in srgb, var(--vivid) 32%, var(--edge));
  background: var(--soft);
  color: var(--a);
}

.action-grid button .el-icon {
  color: var(--vivid);
}

.advanced-panel {
  padding: 0 16px;
}

.advanced-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 10px;
  padding-bottom: 14px;
}

@media (max-width: 768px) {
  .empty-panel,
  .plan-hero {
    align-items: stretch;
    flex-direction: column;
  }

  .hero-actions {
    width: 100%;
  }

  .hero-actions .el-button {
    flex: 1;
  }

  .week-item {
    grid-template-columns: 58px minmax(0, 1fr);
  }

  .week-item .week-item-tail {
    grid-column: 1 / -1;
    justify-self: start;
  }

  .action-grid,
  .advanced-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
</style>
