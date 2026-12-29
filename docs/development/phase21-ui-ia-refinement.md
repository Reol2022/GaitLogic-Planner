# GaitLogic Phase 2.1 · 全局 UI 精修与信息架构优化记录

- **状态**：`IMPLEMENTED / VERIFIED / REVIEWED / AWAITING_APPROVAL`（本地主工作区完成实现、自动化验证与浏览器截图核对；未提交、未合并、未推送、未升版、未部署生产）
- **范围**：`apps/web/`（Vue 3 + TypeScript + Element Plus + ECharts）与 `server/agent/prompts.py`（仅增加自然教练语气规则 `_TONE`，未弱化安全/事实/医疗/JSON 约束）；不涉及 `web/`、`mobile/`、`legacy/`，未启动微信小程序或原生 App 开发。
- **产品版本**：维持既有版本不变（治理与 UI/IA 精修未触发升版）。

## 1. 核心变更清单

### 1.1 首页精简与全局通知中心
- 移除 `apps/web/src/views/TodayView.vue` 顶部大面积待办提示条（`.gl-notice-strip`），首页优先展示今日训练、恢复状态、关键指标与训练进度；移除不再使用的 `dashboardTasks` 引用与冗余样式。
- 新增 `apps/web/src/composables/useNotifications.ts`：复用既有 `getTodos(30, true)`、`completeTodo` 与 `GET /training-plan-write/proposals`（best-effort），按用户隔离 `localStorage` 已读签名，严格区分「已读状态」与「待办完成状态」；监听 `garmin-facts-updated` 与 `gl-notifications-refresh` 实时刷新。
- 新增 `apps/web/src/components/common/NotificationCenter.vue`：在全局顶栏靠近主题/外观按钮处挂载铃铛入口，仅在存在真实未读或未完成待办时显示右上角红点；PC 端为悬浮液态玻璃面板，移动端为 `BottomSheet` 抽屉；支持「全部 / 未读」分段切换、全部已读、刷新、忽略、空态、加载态与失败重试态。
- 更新 `ScrollHeader.vue`、`GlassNavigation.vue`、`AppLayout.vue`：接入 `#notifications` 插槽、移动端 `/coach` `#mobile-context` 入口，以及基于真实待办数的侧边栏角标 `:todo-count="pendingCount"`。

### 1.2 训练中心信息架构调整
- 更新 `apps/web/src/views/TrainingCalendar.vue`：移除普通用户视角下的「MCP 课表提案」模块（`<TrainingPlanWriteInbox>`），保留完整布局与今日角标对比度修复。
- 保留全部后端 MCP 服务、权限校验、提案数据、写入控制及用户确认机制；更新 `TrainingPlanWriteInbox.vue`（增加可选 `hideWhenEmpty` 与 `refresh` 回调）并挂载至 `apps/web/src/views/TaskCenterView.vue`（`#mcp-proposals`，支持 `?section=proposals` 平滑定位与全局通知联动刷新）。

### 1.3 Gilo 教练：持续主对话模式与回答体验
- 新增 `apps/web/src/composables/useCoachContextDrawer.ts` 并重构 `apps/web/src/views/CoachAgentView.vue`：
  - 移除左侧会话栏、移动端历史抽屉、新建对话、历史列表、搜索、重命名、归档、删除会话与返回主对话入口（不删除任何历史会话数据或后端会话 API）。
  - 保留唯一持续主对话、历史消息分页、流式输出、停止生成、重新生成、复制、删除此轮、Markdown 渲染、关键词解释、实时训练上下文（支持桌面折叠/展开与移动端 BottomSheet）、训练知识依据与训练调整提案确认。
  - 移动端 `< 1024px` 合并重复顶部标题栏，仅保留单一全局顶栏与上下文入口。
  - 移除独立的「训练事实与统计口径」和「数据缺口与回答限制」折叠区；去重并默认折叠「训练知识依据」，补齐 `evidence_level` 中文映射（如 `moderate` → `中等证据`），调整消息流底部留白避免悬浮建议芯片遮挡。
- 更新 `CoachStructuredResponse.vue`（增加 `hideKnowledgeBlocks` 与 V7.1 token）、`CoachMessageBody.vue`（优化 Markdown/表格排版与滚动）、`CoachTermText.vue`（`<Teleport to="body">` 防止浮层被父容器裁切）、`GiloAutomationPanel.vue`（统一手风琴与水平外边距）。
- 更新 `server/agent/prompts.py`：在 `build_coach_agent_system_prompt` 增加 `_TONE` 约束，提升回答直接性与自然教练感，同时保留全部安全验证、事实约束、医疗边界与确认机制。

### 1.4 我的与设置页面标准化
- 新增并在 `apps/web/src/design-system/index.ts` 导出 `SettingRow.vue`（左侧标题与说明自然换行，右侧操作控件固定对齐，避免挤压开关或卡片高度不一），同步导出 `type { IconName }` 修复 `ToolsHubView.vue` 既有 TS2305 错误。
- 重写 `TrainingPlanWriteSettings.vue`：采用 `SettingRow` 修复「AI 训练计划写入权限」（“只适用于你的本地未开始课表，不会修改训练日志或下发手表。”）对齐、换行、控件尺寸及深浅色主题一致性；保留原 API `/training-plan-write/policy`、选项范围、`DIRECT_WRITE` 确认与错误回滚逻辑。
- 统一 `MyView.vue`、`GarminSmartSyncSettings.vue`、`AICoachPreference.vue`、`RunnerMemoryView.vue` 的设置行、开关样式、圆角、边框与移动端换行表现，保留原生 checkbox 语义。

### 1.5 全局设计桥接、表格与次级页面审计修复
- 重写 `apps/web/src/design-system/legacy-bridge.css`：将 `--gl-*` 与历史别名桥接至 V7.1 动态主题变量，消除 `.gl-scroll-stage .page-stack` 双重外边距，统一 Element Plus 控件、表格、分页、弹窗与深浅色/主题色表现。
- 修复 `apps/web/src/styles/global.css`：移除移动端破坏布局的 `.el-table { width: max-content !important; }` hack；将第 330 行 `.el-table__row:nth-child(even) { background: #fafcff; }` 改为 `transparent`，并在 `legacy-bridge.css` 增加 `.el-table__row:nth-child(even) { background-color: transparent !important; }`，彻底消除深色模式下偶数行白底渗透。
- 统一 `.el-button--danger` 对比度 token（`#dc2626` 底 / `#ffffff` 字），并新增 `.table-actions--nowrap .el-button { padding: 5px 10px; }`。
- 调整操作列宽防裁剪：`PlannedWorkoutsView.vue` `width="236"` → `width="268"`（此前已移除 `fixed="right"` 并精简按钮为 `编辑 / 日志 / 删除`）；`TrainingBlocksView.vue` 与 `PaceRulesView.vue` `width="170"` → `width="190"` 并加上 `table-actions--nowrap`。
- 更新 `RunnerStateDataQualityTrend.vue`、`RunnerStateVolumeChart.vue`、`RunnerStateCard.vue`、`RunnerStateEvidence.vue`、`RunnerStateSummary.vue`（移除硬编码颜色与过重装饰性顶/左彩条）、`TrainingPlanCenterView.vue`、`TrainingCyclesView.vue`、`GarminSyncView.vue`、`PaceCalculator.vue`、`AIPlanGenerator.vue`、`AdminRuleGovernance.vue`、`FeedbackView.vue` 及 `admin/AI.vue`、`admin/Audit.vue`、`admin/Users.vue`。

## 2. 全局页面与表格审查清单

| 页面 / 路由 | 审查结果与主要问题 | 处理状态 |
| --- | --- | --- |
| 今日训练 `/today` | 原顶部大面积待办横条占屏 | `VERIFIED`（已移除，改由顶栏铃铛承载；深浅/青绿/橙主题均核对） |
| 通知中心（全局顶栏） | 原无统一通知入口 | `VERIFIED`（PC 悬浮玻璃面板与移动 BottomSheet 均验证；已读与待办完成分离验证通过） |
| 训练日历 `/training-calendar` | 原内嵌 MCP 课表提案模块 | `VERIFIED`（已移除，保留今日角标对比度） |
| 待办中心 `/todos` | 需承接 MCP 课表提案入口 | `VERIFIED`（`#mcp-proposals` 正常呈现 `1 堂课 · 待确认`，移动端卡片布局正常） |
| Gilo 教练 `/coach` | 多会话侧栏与重复标题栏；重复知识卡片；英文证据标签；浮层裁切；悬浮芯片遮挡 | `VERIFIED`（单主对话、合并顶栏、去重折叠知识依据、中文标签、Teleport 术语弹窗与底部留白均通过截图核对） |
| 我的与设置 `/my` | AI 训练计划写入权限排版错位、高度不一致 | `VERIFIED`（`SettingRow` 统一，浅蓝/浅橙/深橙及移动端 390px 对比清晰） |
| 我的训练计划 `/workouts` | 深色模式偶数行白底渗透；操作列按钮换行/右侧裁剪；移动端表格溢出 | `VERIFIED`（修复白底渗透、`删除` 对比度及 `width="268"` 单行不裁剪；移动端使用卡片列表） |
| 训练周期 `/cycles` | 数值列对齐与操作列间距 | `VERIFIED`（1440px 截图及零溢出通过） |
| 训练块 `/blocks`、配速规则 `/pace-rules` | 固定操作列 `170px` 偏紧易折行 | `VERIFIED`（扩宽至 `190px` 并加 `.table-actions--nowrap`，自动化零溢出；未单独留存最终 PNG） |
| 训练状态 `/runner-state` | 硬编码浅色与过重顶/左装饰条 | `VERIFIED`（已收敛为 V7.1 token，1440px 截图清爽统一） |
| Dashboard `/dashboard`、训练工具箱 `/tools`、配速计算器 `/pace-calculator`、佳明同步 `/data-sync/garmin`、教练偏好 `/ai-coach-preference`、反馈 `/feedback` | 与 V7.1 动态主题桥接与表格/控件统一 | `VERIFIED`（1440px 审计与截图零溢出通过） |
| 训练计划中心 `/training-plan`、洛教练记忆 `/runner-memory`、负荷与恢复 `/training-readiness`、数据管理 `/data-management` | 响应式零溢出与样式桥接 | `VERIFIED`（1440px 零溢出检查通过） |
| 管理控制台 `/admin/*`（AI / Audit / Users / RuleGovernance） | 已做样式桥接与表格对齐源码修复 | `NOT TESTED`（隔离验收账号非管理员，未执行管理员真实浏览器截图） |
| 历史未迁移前端 (`web/` / `mobile/` / `legacy/`) | 不在本轮 Phase 2.1 `apps/web/` 范围 | `NOT TESTED`（未修改） |

## 3. 自动化测试、构建与浏览器验收结果

### 3.1 静态检查、单元测试与构建
- **前端类型检查**（`apps/web`: `npm run typecheck`）：`VERIFIED`（exit 0，无 TS 错误）。
- **前端单元测试**（`apps/web`: `npm run test`）：`VERIFIED`（**58 passed (58)**，**280 passed (280)**，`24.27s`；含新增 `NotificationCenter.test.ts`、`TrainingPlanWriteSettings.test.ts`、`TrainingCenterAndTodos.test.ts` 及更新后的 `CoachAgentView.test.ts`、`CoachMessageBody.test.ts`、`CoachStructuredResponse.test.ts`）。
- **前端生产构建**（`apps/web`: `npm run build`）：`VERIFIED`（exit 0，`2,575 modules transformed`，`built in 12.71s`）。
- **后端提示词与教练单元测试**（`pytest tests/test_agent_prompts.py tests/test_gilo_coaching_sprint.py`）：`VERIFIED`（前序执行通过：`13 passed in 2.67s`；本轮未再改动后端代码）。

### 3.2 真实浏览器验收（`apps/web/scripts/phase21_audit.cjs`）
使用本地隔离 MySQL 8 + FastAPI（`127.0.0.1:18732`）与独立 Vite 预览服务（`127.0.0.1:5175`）执行，未干扰既有 `5174` 端口服务；验收完成后已清理临时后台进程。

- **功能断言**（`apps/web/evidence/phase21/phase21-audit.json`）：全部通过
  - `todayNoPendingBanner: true`、`bellDotVisibleWithPending: true`
  - `pcNotificationPopoverOpen: true`、`pcNotificationHasRealItems: true`、`pcNotificationShowsProposal: true`、`markReadPreservesPendingTodos: true`
  - `trainingCalendarNoMcpBlock: true`、`taskCenterHasMcpProposal: true`
  - `coach`: `hasLeftRail: false`、`hasRightRail: true`、`hasKnowledgeSummary: true`、`knowledgeOpen: false`、`hasFactDisclosure: false`、`hasLimitDisclosure: false`、`hasConvMgmt: false`、`hasRegenerate: true`、`hasCopy: true`、`hasDeleteTurn: true`、`knowledgeCardCount: 0`
  - `termPopoverVisible: true`、`mobileNotificationSheetOpen: true`、`mobileCoachSingleHeader: true`
- **响应式矩阵**：9 档视口（`320, 390, 430, 768, 1024, 1280, 1440, 1920, 2560px`）× 6 核心页面 = **54 / 54 通过**，**0 处横向溢出**（`docOverflow === 0` 且 `stageOverflow === 0`）。
- **主题矩阵**：`dark-orange`、`dark-teal`、`light-blue` × 4 核心页面 = **12 / 12 零溢出通过**。
- **动态效果与运行态证据**：
  - 滚动联动渐进模糊（移动端 `/today`）：`scrollTop: 0 → 260`，`--scroll-p: 0 → 1.000`，`backdropFilter: blur(0px) saturate(1) → blur(22px) saturate(1.7)`（`changed: true`）。桌面端 `/my` 在 `1440×900` 下 `scrollHeight === clientHeight === 900`，无需滚动故保持 `0`。
  - 移动端 Dock 弹性胶囊：`matrix(1, 0, 0, 1, 0, 0) → matrix(0.995799, 0, 0, 1.00233, 69.9638, 0)`，`stretchingObserved: true`。
  - 关键帧截图：`apps/web/evidence/phase21/motion/motion-01-scroll-top.png` 至 `motion-05-dark-mode.png`。
- **运行时错误说明**：
  - `pageErrors: 0`、`httpErrors`（5xx）`: 0`。
  - `http4xxCount: 13`（均为已知非故障项）：`1× 401 /api/auth/me`（登录页未认证探测），以及 `11× 404 /api/training-intelligence/workout-templates?archived=false` 与 `1× 404 /api/training-intelligence/runner`（隔离后端未启用 `require_library` 特性开关返回 404）。

## 4. 状态分类边界（VERIFIED / FAILED / BLOCKED / NOT TESTED）

| 状态 | 项目 | 说明 |
| --- | --- | --- |
| `VERIFIED` | 功能重构、通知中心、Gilo 单主对话、SettingRow、表格修复、9 档视口、3 组主题、类型检查、58/280 单元测试、生产构建、关键帧动效测量 | 已实际运行并通过源码/测试/真实浏览器截图复核 |
| `FAILED` | 无 | 本轮修复后无失败用例或未解决视觉回归 |
| `BLOCKED` | `.webm` 连续录屏采集 | 本机缺少 Playwright `ffmpeg-1011/ffmpeg-win64.exe` 及系统 `ffmpeg`，已以 5 张连续关键帧 PNG 与 DOM/CSS 实测值替代记录 |
| `NOT TESTED` | 真机 iOS/Android 软键盘与安全区、真实外部 LLM 流式回答、真实 Garmin OAuth/同步接口、管理员控制台真实截图、`/blocks` 与 `/pace-rules` 最终独立截图 | 受本地隔离合成环境与权限边界限制，待后续真机/联调环境人工验收 |

## 5. 证据索引
- 审计 JSON：`apps/web/evidence/phase21/phase21-audit.json`
- 修复前基准（7 张）：`apps/web/evidence/phase21/before/`
- 修复后截图（31 张）：`apps/web/evidence/phase21/after/`
- 动效关键帧（5 张）：`apps/web/evidence/phase21/motion/`
- 本地预览入口：`apps/web/scripts/start-local-preview.ps1`
