<template>
  <div class="page-stack my-page">
    <PageHeader title="我的" />
    <nav class="experience-links" aria-label="使用帮助"><a href="/welcome" @click.prevent="reopenGuide">重新打开使用引导</a></nav>

    <section class="shortcut-grid">
      <router-link v-for="item in primaryItems" :key="item.path" :to="myEntryLink(item.path)" class="shortcut-card">
        <span class="shortcut-icon" aria-hidden="true">
          <el-icon><component :is="item.icon" /></el-icon>
        </span>
        <div class="shortcut-copy">
          <strong>{{ item.title }}</strong>
          <span>{{ item.desc }}</span>
        </div>
      </router-link>
    </section>

    <TrainingPlanWriteSettings />

    <section class="panel advanced-panel">
      <el-collapse>
        <el-collapse-item title="高级设置入口" name="advanced">
          <div class="advanced-grid">
            <router-link v-for="item in advancedItems" :key="item.path" :to="myEntryLink(item.path)" class="advanced-link">
              <span class="advanced-icon" aria-hidden="true">
                <el-icon><component :is="item.icon" /></el-icon>
              </span>
              <span>{{ item.title }}</span>
            </router-link>
          </div>
        </el-collapse-item>
      </el-collapse>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { useRouter } from "vue-router";
import {
  Calendar,
  ChatDotRound,
  Connection,
  DataAnalysis,
  DocumentAdd,
  Bell,
  FolderOpened,
  Grid,
  List,
  Message,
  Memo,
  Setting,
  TrendCharts,
} from "@element-plus/icons-vue";
import { listDataSyncProviders } from "@/api/dataSync";
import { reopenOnboarding } from "@/api/onboarding";
import { getStoredToken } from "@/api/auth";
import { preferenceKey } from "@/utils/coreExperience";
import TrainingPlanWriteSettings from "@/components/TrainingPlanWriteSettings.vue";

const router = useRouter();
const garminSyncVisible = ref(false);

async function reopenGuide() {
  const key = preferenceKey(getStoredToken(), "welcome-dismissed");
  if (key) localStorage.removeItem(key);
  try { await reopenOnboarding(); } catch { /* Best-effort server sync before navigating. */ }
  router.push("/welcome");
}

const allPrimaryItems = [
  { path: "/coach", title: "Gilo 教练", desc: "读懂训练，讨论你的下一个目标。", icon: ChatDotRound },
  { path: "/runner-state", title: "训练状态", desc: "查看当前跑量趋势、训练执行和训练压力信号。", icon: TrendCharts },
  { path: "/todos", title: "待办中心", desc: "处理缺少感受、待确认活动和周复盘。", icon: Bell },
  { path: "/data-sync", title: "数据同步", desc: "连接运动平台并同步跑步活动", icon: Connection },
  { path: "/data-management", title: "数据管理", desc: "导入课表、补录训练和查看导入历史。", icon: FolderOpened },
  { path: "/feedback", title: "反馈", desc: "提交问题或使用建议", icon: Message },
  { path: "/ai-coach-preference", title: "教练偏好", desc: "调整训练讨论的个人偏好。", icon: Setting },
  { path: "/runner-memory", title: "洛教练记忆", desc: "管理跨会话偏好、临时安排和待确认记忆。", icon: Memo },
];

const primaryItems = computed(() => allPrimaryItems.filter((item) => item.path !== "/data-sync" || garminSyncVisible.value));

const advancedItems = [
  { path: "/training-plan", title: "训练计划中心", icon: List },
  { path: "/weekly-review", title: "智能周复盘", icon: Memo },
  { path: "/dashboard", title: "训练统计", icon: DataAnalysis },
  { path: "/training-readiness", title: "负荷与恢复", icon: TrendCharts },
  { path: "/plan-imports", title: "课表导入", icon: DocumentAdd },
  { path: "/workout-import", title: "训练记录导入", icon: DocumentAdd },
  { path: "/cycles", title: "训练周期", icon: Calendar },
  { path: "/blocks", title: "训练块", icon: Grid },
  { path: "/pace-rules", title: "配速规则", icon: TrendCharts },
];

function myEntryLink(path: string) {
  return { path, query: { from: "/my" } };
}

onMounted(async () => {
  try {
    await listDataSyncProviders(true);
    garminSyncVisible.value = true;
  } catch {
    garminSyncVisible.value = false;
  }
});
</script>

<style scoped>
.my-page {
  gap: 14px;
}

.shortcut-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
  align-items: stretch;
}

.shortcut-card,
.advanced-link {
  display: flex;
  align-items: center;
  gap: 14px;
  min-width: 0;
  color: var(--ink);
  text-decoration: none;
}

.shortcut-card {
  min-height: 76px;
  height: 100%;
  padding: 16px 18px;
  border: 1px solid var(--edge);
  border-radius: var(--radius-lg);
  background: var(--paper);
  box-shadow: var(--sh);
  transition:
    border-color var(--dur-fast) var(--curve),
    box-shadow var(--dur-fast) var(--curve),
    transform var(--dur-fast) var(--curve);
}

.shortcut-card:hover {
  border-color: color-mix(in srgb, var(--vivid) 36%, var(--edge));
  box-shadow: var(--sh-pop);
  transform: translateY(-1px);
}

.shortcut-card:active {
  transform: scale(0.99);
}

.shortcut-icon {
  display: grid;
  place-items: center;
  width: 40px;
  height: 40px;
  flex-shrink: 0;
  border-radius: 12px;
  background: var(--soft);
  color: var(--icon-accent);
  font-size: 20px;
}

.shortcut-copy {
  display: grid;
  gap: 3px;
  min-width: 0;
  flex: 1;
}

.shortcut-copy strong {
  font-size: 14.5px;
  font-weight: 680;
  line-height: 1.35;
  color: var(--ink);
}

.shortcut-copy span {
  color: var(--mut);
  font-size: 12.5px;
  line-height: 1.5;
  overflow-wrap: break-word;
}

.advanced-panel {
  padding: 0;
  overflow: hidden;
  border: 1px solid var(--edge);
  border-radius: var(--radius-lg);
  background: var(--paper);
  box-shadow: var(--sh);
}

.advanced-panel :deep(.el-collapse) {
  border: 0;
}

.advanced-panel :deep(.el-collapse-item__header) {
  padding: 14px 20px;
  height: auto;
  min-height: 54px;
  font-size: 14.5px;
  font-weight: 680;
  color: var(--ink);
  background: transparent;
  border-bottom: 0;
}

.advanced-panel :deep(.el-collapse-item__wrap) {
  background: transparent;
  border-bottom: 0;
}

.advanced-panel :deep(.el-collapse-item__content) {
  padding: 0 20px 18px;
}

.advanced-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
}

.advanced-link {
  min-height: 48px;
  padding: 10px 14px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  background: var(--wash);
  font-size: 13.5px;
  font-weight: 560;
  transition: border-color var(--dur-fast) ease, background-color var(--dur-fast) ease, color var(--dur-fast) ease;
}

.advanced-link:hover {
  border-color: color-mix(in srgb, var(--vivid) 30%, var(--edge));
  background: var(--soft);
  color: var(--a);
}

.advanced-icon {
  display: grid;
  place-items: center;
  width: 28px;
  height: 28px;
  flex-shrink: 0;
  border-radius: 8px;
  background: var(--paper);
  color: var(--icon-accent);
  font-size: 15px;
}

@media (max-width: 1024px) {
  .advanced-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 768px) {
  .shortcut-grid,
  .advanced-grid {
    grid-template-columns: 1fr;
  }

  .shortcut-card {
    min-height: 68px;
    padding: 14px 16px;
  }

  .advanced-panel :deep(.el-collapse-item__header) {
    padding: 12px 16px;
  }

  .advanced-panel :deep(.el-collapse-item__content) {
    padding: 0 16px 14px;
  }
}
</style>
