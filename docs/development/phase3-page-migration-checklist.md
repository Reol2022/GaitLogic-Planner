# GaitLogic Phase 3 — 全站页面 V7.1 设计系统迁移清单

> 前置条件：等待用户完成 Phase 0–2（`TodayView`、`CoachAgentView`、全局玻璃导航、主题与动效系统）的视觉验收确认后，再推进以下全部页面迁移。  
> 工程路径：`apps/web/`（标准 Vue 3 + TypeScript + Vite 5）+ `packages/shared/`。

---

## 1. 迁移优先级与分组

| 优先级 | 页面 / 路由 | 当前文件 | 迁移目标与关键组件 |
| --- | --- | --- | --- |
| P0（已完成待验收） | 全局壳层 & 导航 | `src/layouts/AppLayout.vue` | `ThemeProvider`, `GlassNavigation`, `DesktopSidebar`, `MobileTabBar`, `ScrollHeader`, `ThemeQuickPanel` |
| P0（已完成待验收） | 今日工作台 `/today` | `src/views/TodayView.vue` | `TrainingCard` (Hero 跑道), `MetricDisplay`, 自然周柱环图, Session RPE, `Dialog` / `BottomSheet` |
| P0（已完成待验收） | Gilo 洛教练 `/coach` | `src/views/CoachAgentView.vue` | 3 栏工作台, 液态玻璃输入框, 流式 4 柱波形, 证据手风琴, 上下文抽屉 |
| P1（核心训练闭环） | 训练日历 `/training-calendar` | `src/views/TrainingCalendar.vue` | `SegmentedControl`（进度/日历/活动）, 暗色 Hero 统计卡, 交互式月历与右侧联动详情 |
| P1（核心训练闭环） | 训练统计 `/dashboard` | `src/views/DashboardView.vue` | ECharts 跟随深浅色/种子色主题, 7/28 天趋势组合图, 7 区间分布堆叠条 |
| P1（核心训练闭环） | 每周复盘 `/adaptive-weekly-review` | `src/views/AdaptiveWeeklyReviewView.vue` | 前后 Diff 对比卡, 确认光晕 (`gl-just-confirmed`), 风险提示折叠 |
| P1（核心训练闭环） | 训练日志填写 `/workouts/:id/log` | `src/views/WorkoutLogEditView.vue` | 原生/无样式精修表单, Session RPE 滑块, 移动软键盘避让 |
| P1（核心训练闭环） | 训练准备度 `/training-readiness` | `src/views/TrainingReadinessView.vue` | 诚实数据缺口提示, HRV/睡眠/RHR 趋势图 |
| P1（核心训练闭环） | 训练状态 `/runner-state` | `src/views/RunnerStateView.vue` | 快照时间轴, 风险证据手风琴 |
| P2（计划与工具） | 训练计划中心 `/training-plan` | `src/views/TrainingPlanCenterView.vue` | 周期/训练块/课表统一列表与过滤 |
| P2（计划与工具） | 周期 / 训练块 / 课表 | `TrainingCyclesView`, `TrainingBlocksView`, `PlannedWorkoutsView` | 结构化课表强度条（REC–R 7 色）, 移动端卡片化 |
| P2（计划与工具） | AI 制定计划 `/ai-plan` | `src/views/AIPlanGenerator.vue` | 3 步向导进度条, 草稿预览与主动确认 |
| P2（计划与工具） | 配速计算器 `/pace-calculator` | `src/views/PaceCalculator.vue` | 双轨输入（数值直输 + 滚轮）, `MetricDisplay` 大字结果 |
| P2（计划与工具） | 配速规则 `/pace-rules` | `src/views/PaceRulesView.vue` | VDOT 7 区间色卡列表 |
| P2（计划与工具） | 数据导入导出 | `DataManagementView`, `PlanImportView`, `WorkoutImportView` | 上传校验状态机, 逐行预览确认 |
| P3（设备、档案与辅助） | 设备与同步 `/data-sync`, `/data-sync/garmin` | `DataSyncView`, `GarminSyncView` | 连接状态胶囊, 智能同步回执轮询 |
| P3（设备、档案与辅助） | 个人中心与偏好 `/my` | `MyView`, `AICoachPreference`, `RunnerMemoryView`, `TaskCenterView`, `FeedbackView` | 跑者身份头, 暗色周期卡, 内嵌外观主题切换器 |
| P3（认证与引导） | 登录 / 注册 / 引导 | `LoginView`, `RegisterView`, `WelcomeView`, `NotFoundView` | 液态玻璃登录面板, 动态主题色同步 |
| 保留独立 | 管理控制台 `admin.html` | `src/admin/*` | 维持独立 HTML 入口与管理员鉴权隔离，不纳入跑者端视觉改写 |

---

## 2. 迁移规范与验收门槛

1. **逐批迁移**：每完成 1 组（P1 / P2 / P3）必须跑 `typecheck` + `test` + `build` + 真实浏览器 9 档宽度截图核对。
2. **禁止视觉退化**：所有新迁移页面必须使用 `@gaitlogic/shared` 与 `src/design-system/` 的 Token、玻璃组件和 Motion Tokens；禁止引入新的硬编码浅色背景（如 `#ffffff` / `#f5f7fa`）。
3. **测试零弱化**：既有 51 套测试全部保持通过，新增交互必须补充组件测试。
4. **旧工程保护**：在 Phase 3 完成并经维护者批准正式切流前，完整保留 `legacy/web/`、`web/`、`mobile/` 作为可回退参考。
