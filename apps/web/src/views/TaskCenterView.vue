<template>
  <div class="page-stack task-center-page">
    <PageHeader title="待办中心" subtitle="只保留需要你处理的训练闭环事项。" />

    <section class="summary-strip">
      <div>
        <strong>{{ tasks.length }}</strong>
        <span>待处理</span>
      </div>
      <div>
        <strong>{{ highPriorityCount }}</strong>
        <span>优先处理</span>
      </div>
      <div>
        <strong>{{ subjectiveCount }}</strong>
        <span>训练感受待补</span>
      </div>
    </section>

    <section class="task-list" :aria-busy="loading">
      <template v-if="loading && tasks.length === 0">
        <div v-for="n in 3" :key="n" class="task-row task-row--skeleton" aria-hidden="true">
          <span class="gl-skeleton" style="width: 40px; height: 40px; border-radius: 8px" />
          <div class="task-main">
            <span class="gl-skeleton" style="display: block; height: 15px; width: 42%; margin-bottom: 8px" />
            <span class="gl-skeleton" style="display: block; height: 12px; width: 68%" />
          </div>
          <span class="gl-skeleton" style="width: 72px; height: 28px; border-radius: 8px" />
        </div>
      </template>

      <article
        v-for="task in tasks"
        :key="task.task_key"
        class="task-row task-row--clickable"
        role="button"
        tabindex="0"
        @click="goTask(task)"
        @keydown.enter.prevent="goTask(task)"
      >
        <div class="task-icon">
          <el-icon><component :is="iconFor(task.task_type)" /></el-icon>
        </div>
        <div class="task-main">
          <div class="task-title">
            <strong>{{ task.title }}</strong>
            <el-tag v-if="task.count > 1" size="small" effect="plain">{{ task.count }} 项</el-tag>
          </div>
          <p v-if="task.description">{{ task.description }}</p>
        </div>
        <div class="task-actions">
          <el-button type="primary" size="small" @click.stop="goTask(task)">{{ actionLabelFor(task.task_type) }}</el-button>
          <el-button size="small" text @click.stop="dismissTask(task.task_key)">忽略</el-button>
        </div>
      </article>

      <el-empty v-if="!loading && tasks.length === 0" description="今天没有需要处理的事项">
        <el-button type="primary" @click="router.push('/today')">回到今日训练</el-button>
      </el-empty>
    </section>

    <div id="mcp-proposals" class="task-proposals-wrap">
      <TrainingPlanWriteInbox :hide-when-empty="true" @refresh="handleProposalsRefresh" />
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { Bell, Calendar, CircleCheck, Connection, EditPen, Warning } from "@element-plus/icons-vue";
import { ElMessage } from "element-plus";
import { completeTodo, getTodos } from "@/api/simplifiedWorkflow";
import { notifyStateChanged } from "@/composables/useNotifications";
import TrainingPlanWriteInbox from "@/components/TrainingPlanWriteInbox.vue";
import type { TaskItem } from "@/types/models";

const route = useRoute();
const router = useRouter();
const loading = ref(false);
const tasks = ref<TaskItem[]>([]);

const highPriorityCount = computed(() => tasks.value.filter((task) => task.priority <= 30).length);
const subjectiveCount = computed(() => tasks.value.filter((task) => task.task_type === "subjective_data_missing").length);

function iconFor(taskType: string) {
  if (taskType === "subjective_data_missing") return EditPen;
  if (taskType === "activity_needs_review" || taskType === "sync_failed") return Warning;
  if (taskType === "provider_reauthentication_required") return Connection;
  if (taskType === "weekly_review_ready" || taskType === "cycle_ending_soon") return Calendar;
  if (taskType === "plan_adjustment_ready") return Bell;
  return CircleCheck;
}

function actionLabelFor(taskType: string) {
  const labels: Record<string, string> = {
    subjective_data_missing: "补录感受",
    activity_needs_review: "核对活动",
    sync_failed: "重试同步",
    provider_reauthentication_required: "重新连接",
    weekly_review_ready: "查看周复盘",
    plan_adjustment_ready: "核对调整",
    cycle_ending_soon: "管理周期",
  };
  return labels[taskType] || "去查看";
}

function goTask(task: TaskItem) {
  router.push(task.action_path || "/today");
}

async function dismissTask(taskKey: string) {
  const response = await completeTodo(taskKey);
  tasks.value = response.items;
  notifyStateChanged();
  ElMessage.success("已从当前列表移除");
}

function handleProposalsRefresh() {
  notifyStateChanged();
  void load();
}

function scrollToProposalsIfRequested() {
  if (route.query.section === "proposals") {
    void nextTick(() => {
      document.getElementById("mcp-proposals")?.scrollIntoView({ behavior: "smooth", block: "start" });
    });
  }
}

async function load() {
  loading.value = true;
  try {
    const response = await getTodos();
    tasks.value = response.items;
    scrollToProposalsIfRequested();
  } finally {
    loading.value = false;
  }
}

watch(
  () => route.query.section,
  () => {
    scrollToProposalsIfRequested();
  },
);

onMounted(load);
</script>

<style scoped>
.task-center-page {
  gap: 14px;
}

.summary-strip {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
}

.summary-strip > div {
  display: grid;
  gap: 2px;
  padding: 14px 16px;
  border: 1px solid var(--card-border);
  border-radius: var(--card-radius);
  background: var(--paper);
  box-shadow: var(--card-shadow);
}

.summary-strip strong {
  color: var(--ink);
  font-size: 24px;
}

.summary-strip span,
.task-main p {
  color: var(--mut);
  font-size: 13px;
}

.task-list {
  display: grid;
  gap: 10px;
}

.task-row {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto;
  align-items: center;
  gap: 12px;
  min-width: 0;
  padding: 14px;
  border: 1px solid var(--card-border);
  border-radius: var(--card-radius);
  background: var(--gl-bg-surface);
  box-shadow: var(--card-shadow);
  transition: border-color var(--gl-duration-fast) var(--gl-ease), background-color var(--gl-duration-fast) var(--gl-ease);
}

.task-row--clickable {
  cursor: pointer;
}

.task-row--clickable:hover {
  border-color: var(--gl-brand-border);
  background: var(--gl-bg-subtle);
}

.task-icon {
  display: grid;
  place-items: center;
  width: 40px;
  height: 40px;
  border-radius: 8px;
  background: var(--soft);
  color: var(--vivid);
  font-size: 20px;
}

.task-main {
  min-width: 0;
}

.task-title {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.task-title strong {
  overflow: hidden;
  color: var(--ink);
  font-size: 15px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.task-main p {
  margin: 5px 0 0;
  line-height: 1.5;
}

.task-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}

@media (max-width: 768px) {
  .summary-strip {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }

  .summary-strip > div {
    padding: 12px 10px;
  }

  .summary-strip strong {
    font-size: 20px;
  }

  .task-row {
    grid-template-columns: auto minmax(0, 1fr);
  }

  .task-actions {
    grid-column: 1 / -1;
    justify-content: flex-end;
  }
}
</style>
