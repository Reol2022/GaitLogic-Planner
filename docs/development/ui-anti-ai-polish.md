# `apps/web/` 十项 UI 去「AI 味」审查与优化记录

> 日期：2026-12-28 · 分支：`feat/web-v71-client` · 基线：`e1b4abc` · 状态：**未发布（Unreleased）**

## 1. 范围与边界

- 仅优化标准 Vue 3 工程 `apps/web/src/**` 及对应验收脚本选择器 `apps/web/scripts/{phase0_2_acceptance_audit,record_motion_videos,visual_motion_verify}.cjs`。
- 未修改 `legacy/`、`web/`、`mobile/`、`server/`、`sql/`、`knowledge/`、`apps/web/src/admin/*` 及任何版本源；未提交、合并、推送或部署。
- 完整保留 AI 风险提示、计划变更人工确认门控、V7.1 玻璃材质 / 动态主题 / 动效 token 及多用户数据隔离。

## 2. 十项审查对照与改动

| # | 审查要点 | 关键改动 |
|---|---|---|
| 1 | 删装饰性彩条 | 移除 `global.css` `.excel-subtitle`/`.excel-note`、`CoachStructuredResponse.vue` `.proposal-action-card`、`CoachAgentView.vue` `.notice-list.warning` 的 3px 左侧竖条，以及 `CoachConversationList.vue` 激活态左侧 `inset 3px` 色条，统一改用细边框 + 浅底色。 |
| 2 | 删重复说明文字 | 移除 `LoginView.vue` / `AuthDialog.vue` 中与标签重复的 `请输入用户名` / `请输入密码` placeholder；精简 `CoachAgentView.vue` 头部英文 eyebrow、标语与左侧重复的“对话列表”标题；移除 `MyView.vue` 冗余副标题与重复入口、`TaskCenterView.vue` 的“无需额外说明。”兜底文案。 |
| 3 | 不嵌套弹窗 | 将 `CoachAgentView.vue` 中重命名与删除会话从 `ElMessageBox.prompt` / `ElMessageBox.confirm` 替换为桌面左栏与移动端抽屉内的非模态内联表单/确认条（`[data-testid="coach-rename-form"]`、`[data-testid="coach-delete-confirm"]`），避免弹窗叠抽屉。 |
| 4 | 文案说人话 | 将笼统按钮/确认文案改为具体动作：`TaskCenterView.vue` 按任务类型区分（补录感受 / 核对活动 / 重试同步 / 重新连接 / 查看周复盘 / 核对调整 / 管理周期）；`TodayView.vue` 使用“按调整完成 / 完整日志 ›”；`PaceCalculator.vue`、`PaceRulesView.vue`、`PlannedWorkoutsView.vue`、`TrainingBlocksView.vue`、`TrainingCyclesView.vue`、`AdminUsers.vue`、`RunnerMemoryView.vue`、`AIPlanGenerator.vue`、`WeeklyReviewView.vue`、`AdaptiveWeeklyReviewView.vue`、`TrainingPlanWriteInbox.vue`、`TrainingPlanWriteSettings.vue` 补齐具体动词与确认按钮文案。 |
| 5 | 删无关模块 | 删除 `DashboardView.vue` 与上方 6 卡片重复的单行「执行摘要」表；删除 `FeedbackView.vue` 右侧凑版面的「可以反馈什么？」卡片并收敛为单栏；`TodayView.vue` 单堂训练时移除 Hero 内重复的嵌套子卡、合并恢复卡重复入口、删去 Gilo 卡中重复的计划/本周里程行。 |
| 6 | 醒目标签只给异常 | 将正常/已完成/待训练/可用等非异常状态收敛为中性样式（`global.css`、`TodayView.vue`、`TrainingReadinessView.vue`、`DataSyncView.vue`、`GarminSyncView.vue`、`AdminUsers.vue`），仅在错误、警告、未执行、需复核、高 RPE（≥ 8）或降负荷状态保留醒目色。 |
| 7 | 图片提前留位 | 在 `tokens.css` 为 `img` 增加 `display: block; max-width: 100%; background-color: var(--wash);` 基础占位；为 `TrainingCard.vue` 装饰 SVG 补齐 `width="260" height="220"`；为 `LoginView.vue` / `RegisterView.vue` 背景图补齐 `#0f172a` 兜底底色。 |
| 8 | 单操作整行可点 | 将 `TodayView.vue` 设备同步条（已连接态保留 `同步` 按钮 `@click.stop`）、`TaskCenterView.vue` 任务行（保留 `忽略` `@click.stop`）、`RecentActivities.vue` 活动行、`TrainingPlanCenterView.vue` 周课表行、`PlanImportView.vue` 草稿条目行改为整行可点击并带悬停反馈。 |
| 9 | 对标成熟产品 | 统一列表行点击反馈、内联确认交互与单主操作层级，保持移动端 44px 级触控热区与桌面/移动双端一致的信息密度。 |
| 10 | 骨架屏一套到底 | 统一采用 `.gl-skeleton` 并与最终布局几何对齐：补齐 `TodayView.vue` 首屏 3 栏 Bento 骨架、`CoachConversationList.vue` 会话行骨架、`TaskCenterView.vue` 任务行骨架、`RecentActivities.vue` 活动行骨架、`TrainingPlanCenterView.vue` 英雄+列表骨架、`AdaptiveWeeklyReviewView.vue` 四列概览骨架。 |

## 3. 测试与构建结果

- `npm --prefix apps/web run typecheck`：`EXIT 0`（无类型错误）。
- `npm --prefix apps/web run test`：`53/53` 测试套件、`265/265` 用例通过（含更新后的 `CoachAgentView.test.ts` 内联重命名与新增非模态内联删除测试；既有 `el-button` / `el-empty` / `el-tag` / `router` injection stderr 警告未新增）。
- `npm --prefix apps/web run build`：`EXIT 0`（`15.40s`，2,563 modules；仅保留既有 vendor chunk > 500 kB 警告）。

## 4. 限制与未完成项

- 本次仅针对 `apps/web/`，未同步修改 `web/` 与 `mobile/`（uni-app 候选包）或 `apps/web/src/admin/*`。
- 尚未在真实浏览器/真机中重新截取优化后的全页面对比截图或重跑 `phase0_2_acceptance_audit.cjs`（需本地预览后端与隔离 MySQL 环境）。
- 部分 `v-loading` 表格页（如 `PlannedWorkoutsView`、`TrainingCyclesView`、`TrainingBlocksView`、`PaceRulesView`、`PaceCalculator`）与 `RunnerStateView.vue` 既有 `el-skeleton` 本轮未改动，后续可随 Phase 3 视觉迁移统一收口。
