# GaitLogic Phase 2.4 · Web 首页训练工作台优化

> 状态：本地主工作区已实现并通过自动化测试、生产构建、隔离 MySQL 联调及修改前后多视口/全场景截图复核；**未提交、未合并、未推送、未升版、未部署生产**。  
> 分支 / 基线：`master` @ `c1ac545`（完整保留既有 Phase 2.1 / 2.2 / 2.3 未提交工作区变更，未创建额外 Worktree）。

---

## 1. 优化目标与核心变更

将 `apps/web/` 首页（`/today`）从原有的独立三列布局升级为 **顶部 4 项核心指标 + 下方响应式双栏 Bento Grid 训练总览工作台**，消除三列布局失衡与中间留白，把核心跑量、活动、恢复与复盘能力汇总到首页并保持与训练中心同一数据契约。

- **未改动范围**：微信小程序 / uni-app 首页（`mobile/`、`web/`）、后端接口与业务规则、权限隔离、版本源（`pyproject.toml` `0.18.0` / `apps/web/package.json` `0.18.0` / `mobile/package.json` `0.1.0`）。

### 1.1 源码清单

- **公共工具与状态**：
  - `apps/web/src/utils/activityDisplay.ts`（从 `TrainingActivitiesTab.vue` 抽取并复用活动标题/来源/状态/时间/时长/配速/短日期格式化）
  - `apps/web/src/utils/todayWorkbench.ts`（`computeRollingAnchorDate`、`computeNaturalWeekQueryEnd`、`ruleCodeLabel`、`localizeCoachEvaluationSummary`、`buildLoadKpiCard`）
  - `apps/web/src/composables/useDeviceSyncSummary.ts`（统一设备同步状态单源管理、TTL 防抖与并发去重，联动 `garmin-facts-updated` 与 `gl-notifications-refresh`）
- **设计系统与全局外壳**：
  - `apps/web/src/design-system/components/MetricDisplay.vue`（新增 `showSign` 支持带符号百分比平滑变化，并修复缓动进度下界钳位）
  - `apps/web/src/design-system/tokens.css`（扩展 `html.theme-transitioning` 覆盖新增工作台卡片）
  - `apps/web/src/design-system/components/ScrollHeader.vue`、`GlassNavigation.vue`、`apps/web/src/layouts/AppLayout.vue`（顶栏统一展示设备同步入口与连接状态圆点：桌面端胶囊文案如「Garmin 已连接」，移动端铃铛旁紧凑图标徽章；收敛原首页重复同步卡片）
- **可复用工作台与训练中心组件**：
  - `apps/web/src/components/training/WorkbenchKpiStrip.vue`（通用 4 格 KPI 条，支持 `MetricDisplay` 动画与可选进度条）
  - `apps/web/src/components/training/WeeklyReviewEntryCard.vue`（从 `TrainingProgressTab.vue` 抽取并双处复用）
  - `apps/web/src/components/training/RecentActivitiesCard.vue`（最近 3–5 条独立跑步活动，点击反馈与 `RefreshingBar`）
  - `apps/web/src/components/training/RecoveryStateSummaryCard.vue`（恢复准备度 + 训练状态摘要 + 中文科学规则折叠面板，低数据质量/缺失数据如实展示）
  - `apps/web/src/components/training/TrainingActivitiesTab.vue`、`TrainingProgressTab.vue`（接入抽取的公共函数与组件）
  - `apps/web/src/components/training/RollingMileageHeroCard.vue`（修复切换与首绘时 ECharts DOM 重建/未初始化与首帧 `resize()` 时机问题）
  - `apps/web/src/components/training/ActivityDetailDrawer.vue`（桌面端 `el-drawer` 补充 `append-to-body` 与 `:z-index="2200"`，修复在带 `transform`/裁剪容器内抽屉右侧裁切空白问题）
- **首页重构**：
  - `apps/web/src/views/TodayView.vue`：
    - 桌面宽屏/标准屏采用 **62:38** 双栏比例（实测 `1440px` 下主栏 `700px` / 次栏 `438px`）。
    - 顶部 KPI 条：本自然周实际跑量、近 7 天跑量、近 7 天训练次数、近 7 天负荷变化（严格区分自然周与滚动 7 天）。
    - 左栏：今日训练安排（含无排课但有实际活动展示 & 集成 Session RPE）→ 滚动跑量柱状图（复用 `RollingMileageHeroCard`，7/28 天切换）→ 最近 5 条独立活动（复用 `RecentActivitiesCard` + `ActivityDetailDrawer`）。
    - 右栏：Gilo 洛教练（全中文评估摘要）→ 恢复与训练状态摘要 → 接下来安排 → 每周复盘入口。
    - 手机网页端（`<= 767px`）优先级顺序：`今日训练 → Gilo 建议 → 恢复状态 → 核心训练指标 → 近期跑量 → 最近活动 → 接下来安排 → 每周复盘`（不把桌面 KPI 强行堆到首屏）。
    - 复用请求缓存与序号防竞态：合并本周与未来 7 天课表查询；默认 7 天图表直接复用滚动 7 天结果；切换 `28天` 不改变顶部 7 天 KPI，切回 `7天` 命中缓存 **0 重复请求**。
- **测试与审计脚本**：
  - `apps/web/src/views/TodayViewWorkbench.test.ts`（新增）
  - `apps/web/scripts/phase24_home_audit.cjs`（新增修改前后多视口与全场景 Playwright 验收脚本）

---

## 2. 自动化测试与构建结果

- `npm --prefix apps/web run typecheck`：**PASS** (`EXIT=0`)
- `npm --prefix apps/web run test`：**PASS**（**60 / 60 文件，293 / 293 用例全部通过**，含新增 `TodayViewWorkbench.test.ts`）
- `npm --prefix apps/web run build`：**PASS**（`EXIT=0`，`13.12s`，`2,616 modules`）

---

## 3. 修改前后截图与全场景验收结果

运行环境：本地隔离 MySQL 后端（`http://127.0.0.1:18732`，账号 `v71_preview`）+ Vite dev server（`http://127.0.0.1:5175`）+ Playwright Chromium headless。

- **修改前截图**：`apps/web/evidence/phase24/before/`（`before-desktop-1440.png`、`before-laptop-1280.png`、`before-tablet-820.png`、`before-mobile-390.png`）
- **修改后截图**：`apps/web/evidence/phase24/after/`（`after-desktop-1440-light.png`、`after-desktop-1440-lower.png`、`after-desktop-1440-dark.png`、`after-desktop-1440-28d.png`、`after-wide-1920.png`、`after-laptop-1280.png`、`after-tablet-1024.png`、`after-tablet-820.png`、`after-mobile-390-light.png`、`after-mobile-390-dark.png`、`after-activity-drawer-1440.png`、`after-mobile-activity-sheet-390.png`、`scenario-unplanned-with-activity-1440.png`、`scenario-empty-missing-recovery-1440.png`、`scenario-after-retry-1440.png`）
- **审计报告**：`apps/web/evidence/phase24/after/phase24-audit.json`

### 关键实测指标

| 检查项 | 结果 |
| --- | --- |
| 横向溢出（`1920 / 1440 / 1280 / 1024 / 820 / 390`） | 全部 `docOverflow: 0` |
| 页面运行时异常（`pageErrors`） | `[]`（`consoleErrors` 仅 1 条预期的初始未登录 `401`） |
| 桌面主次栏宽度比例（1440px） | `700 : 438`（**`62:38`**） |
| 重复同步卡片移除 & 顶栏同步状态 | `noOldSyncCard: true`、`headerSyncVisible: true`（`Garmin 已连接`）、`mobileSyncBtnVisible: true` |
| Gilo 首页摘要中文化 | `coachCopyHasChinese: true`、`coachCopyNoRawUpperEnum: true` |
| 7天 ↔ 28天 切换 | `kpi7Before: "14.9"` == `kpi7After28: "14.9"`、`canvasCount28: 1`、`callsDuring28d: 2`、`callsDuringBack7dCacheHit: 0` |
| 活动详情弹窗 | 桌面 `activityDrawerOpened: true`（抽屉完整渲染于最上层）、手机 `mobileActivityBottomSheet: true` |
| 日期切换 | `dateSteppedBack: true`、`dateJumpedToday: true` |
| 手机端垂直顺序（`390×844`） | `today(158) < coach(598) < recovery(856) < kpi(1224) < mileage(1474) < activities(1842) < upcoming(2238) < review(2545)`，`mobileOrderValid: true` |
| 无排课但有实际活动场景 | `showsNoPlan: true`、`showsActualActivity: true`、`coachMentionsActivity: true` |
| 无排课无活动 + 恢复数据缺失 | `showsNoPlan: true`、`showsNoActivityEmpty: true`、`honestMissingRecovery: true` |
| 加载失败（500）与重试恢复 | `errVisible: true`、`errCleared: true` |

### 复核中发现并修复的缺陷

1. **`RollingMileageHeroCard` 首绘与切换 28 天空白**：补齐 `props.loading` 监听、DOM 节点变更重初始化、`resize()` 调用及切换中保留上一组有效序列，避免卸载重建和动画卡顿空白；复跑后 `1440 / 820 / 28d` 全部正常绘制且 `canvasCount28: 1`。
2. **`ActivityDetailDrawer` 桌面端右侧空白裁切**：`el-drawer` 补充 `append-to-body` 与 `:z-index="2200"`，复跑后完整清晰覆盖在遮罩层之上。
3. **无排课有活动场景 Gilo 摘要未提及活动**：调整 `localizeCoachEvaluationSummary` 优先级，无排课且无命中规则但存在当日活动时直接给出中文活动汇总与咨询引导。

---

## 4. 已知限制与未验证项

1. **开源候选边界**：`WorkbenchKpiStrip.vue` 与通用图表容器布局无私有业务字段耦合，后续可评估作为通用仪表盘组件提取；核心训练业务规则、配速/负荷模型及用户数据继续保持私有。
2. **数据样例说明**：隔离验收种子日期为 `2026-12-29`（周二），仅有周一、周二两条已完成记录，故该日自然周跑量与滚动 7 天跑量数值均为 `14.9 km`，但界面与测试均已严格分离两者计算窗口（`12.28–01.03` vs `12.23–12.29`）。
3. **未执行项**：`390×844` 下 `stageOverflow: 414` 为内部横向隐藏滚区测量值（`docOverflow: 0`，截图无水平滚动或裁剪，后续可按需细查移动端卡片子元素宽度）；未在物理真机与生产环境验证；微信小程序首页按本轮范围保持不变；未执行 commit/merge/push/deploy。

---

## 5. 补充修复：活动列表读取失败与单条跑步记录独立展示

### 根因
- 远端后端（`https://backgait.reol2020.cn`）尚未部署 `GET /api/mobile/activities`（返回 `404`），而 `apps/web/src/api/mobileTraining.ts` 的 404 降级分支直接将 `limit: 100` 透传给 `GET /api/mobile/training`（后端限制 `limit <= 20`），触发 `422` 导致「活动列表读取失败，请稍后重试。」。
- 原 404 降级仅返回 `WorkoutLog`，同日多条 Garmin 活动同步合并后只显示一条，且不包含未关联的独立设备活动。

### 修复（`apps/web/src/api/mobileTraining.ts`）
- `/mobile/activities` 返回 `404` 时，分片分页拉取 `/mobile/training`（单页 `limit` 严格钳位为 `1..20`，`days` 钳位为 `1..28`，最多 5 页）。
- 同步拉取 `/data-sync/activities?limit=200`（无权限或 403/404 时安全降级为空数组），按 `workout_log_id` 将合并日志逐条展开为独立 `ExternalActivity`，并保留未关联/`needs_review` 的设备活动与手动日志，按 `date DESC`、`start_time_local DESC` 排序，绝不合并每日数据。
- 非 404 错误（如 `500`）仍原样抛出。

### 验证结果
- `npm --prefix apps/web run typecheck`：**PASS** (`EXIT=0`)
- `npm --prefix apps/web run test`：**PASS**（**60 / 60 文件，294 / 294 用例**，更新 `motion-phase23.test.ts` 覆盖 `limit` 钳位为 `20` 与 1 条合并日志 + 2 条关联活动 + 1 条未关联活动展开为 4 条独立记录，新增 `TodayViewWorkbench.test.ts` 同日多跑独立行测试）
- `npm --prefix apps/web run build`：**PASS** (`13.37s`)
- 隔离环境 Playwright 模拟 `/api/mobile/activities` 返回 `404`：
  - 首页：`homeRows: 5`、`homeError: 0`、`homeDrawerOpened: true`
  - 训练中心「活动」Tab：`tcCards: 5`、`tcError: 0`、`badLimitRequests: []`、`pageErrors: []`
- 说明：降级路径在无 `activity_name` 的手动日志上仍显示默认「跑步记录」（远端后端部署 `GET /api/mobile/activities` 后可返回更完整的课表标题与 `linked_activity` 明细）。
