# GaitLogic Phase 2.4.1 — 响应式布局与数据展示精修

> 日期：2026-12-30  
> 状态：`IMPLEMENTED / VERIFIED / REVIEWED / AWAITING_APPROVAL`（未提交、未合并、未推送、未部署）  
> 版本判断：维持 `pyproject.toml` / `apps/web/package.json` `0.18.0` 与 `mobile/package.json` `0.1.0` 不变（本轮为局部精修，不升版）

## 1. 任务范围与原则

在保留 V7.1 整体视觉风格、动态主题引擎、液态玻璃材质、动效系统、业务契约与 Reol Model 安全边界的前提下，完成 Web PC、手机网页（`apps/web`）、微信小程序（`mobile`）与后端统计口径（`server`）的局部精修，不执行全局 UI 重构或额外原型开发。

## 2. 核心变更清单

### 2.1 后端数据一致性（`server/` 与 `tests/`）

- `server/integrations/activity_provider/garmin.py`：修正 `timer_time_seconds` 映射，从 `movingDuration` 改为 canonical `duration`（保留 `moving_time_seconds = movingDuration` 与 `elapsed_time_seconds = elapsedDuration`）。
- `server/services/garmin_sync_service.py`：`_recalculate_log_from_linked_activities` 与 `_fill_objective_log_fields` 优先采用计时时长 `duration_seconds` 与单条活动 `average_pace_seconds_per_km`（多条回退距离加权计时配速）。
- `server/mcp/facts_v2.py`：`pause_total_seconds` 计算优先读取 `duration_seconds`。
- `server/schemas/training_calendar.py` & `server/services/training_calendar_service.py`：
  - 新增向后兼容可选字段：`TrainingCalendarDayRead` 的 `activity_summary`、`total_duration_seconds`、`moving_time_seconds`、`pace_basis`；`TrainingCalendarSummaryRead` 的 `training_days`、`total_activities`、`planned_days`、`planned_completed_days`。
  - 修复选择训练周期时隐藏跨周期实际跑步活动的问题。
  - 无正式排课但有实际活动的日期返回 `planned_content = None` 并单独写入 `activity_summary`，防止计划外活动被误展示为正式计划。
  - 新增 `_resolve_day_pace_and_durations`，即使对于历史旧数据也统一按计时时长口径返回日级均配，与 `/api/mobile/activities` 对齐。
- `server/schemas/mobile.py` & `server/services/mobile_read_service.py`：
  - `MobileActivityItem` 新增可选 `moving_time_seconds`、`elapsed_time_seconds`。
  - `MobileActivitiesSummary` 新增可选 `training_days`、`planned_completed_sessions`、`unplanned_sessions`。
- `tests/test_phase241_data_consistency.py`：新增 4 项定向一致性回归测试。

### 2.2 Web 端响应式布局、信息精简与组件精修（`apps/web/`）

- **移动端卡片宽度与底栏避让**：
  - `apps/web/src/views/TodayView.vue`：修复 `@media (max-width: 767px)` 下 `.gl-workbench` 从 Grid 切为 Flex 纵向排列后未重置 `align-items: stretch; width: 100%` 导致的卡片缩窄与右侧留白问题（并补齐 `<= 879px` `minmax(0, 1fr)`）。
  - `apps/web/src/design-system/components/TrainingCard.vue`：补齐 `width: 100%; min-width: 0;`。
  - `apps/web/src/design-system/components/GlassNavigation.vue`：调整移动端 `.gl-scroll-stage` 底部安全留白为 `calc(var(--mobile-dock-h) + var(--safe-bottom) + 34px)`。
- **首页信息精简**：
  - `apps/web/src/views/TodayView.vue` & `WorkbenchKpiStrip.vue`：移除与「滚动 7 天跑量」重复的 KPI，改为 4 项互补指标（`本自然周跑量`、`近 7 天活动`、`近 7 天训练天数`、`近 7 天负荷变化`），移动端规则 `2×2` 等宽对齐。
  - `apps/web/src/utils/todayWorkbench.ts` & `TodayView.vue`：移除 Gilo 卡片重复的「评估依据 / 信息提示 / 数据完整度」低价值项，保留中文情境摘要与 `data_limited` 谨慎提示。
  - `apps/web/src/components/training/RecoveryStateSummaryCard.vue`：主卡收敛为 3 项核心指标（`疲劳信号`、`跑量趋势`、`恢复打卡` / `7日均 RPE`），数据不足时保留不确定性提示banner（不给出无依据的恢复充分或训练安全结论），将详细评估、数据质量、科学规则与重算入口移入「评估与规则详情」弹窗/抽屉。
- **训练中心图表整合与未分类状态**：
  - `apps/web/src/components/training/RollingMileageHeroCard.vue`：新增 `allowChartTypeToggle` 支持 `柱状 | 折线` 切换（保留真实缺失日 `null` 与 `connectNulls: false` 断线逻辑，不补零不插值）；按容器宽度自适应 X 轴 `interval`、`hideOverlap: true`、`showMaxLabel: true`；修正 `.gl-mh-seg__thumb.gl-mh-seg__thumb--subtle` 与 `.gl-mh-seg--mode button.is-active` 的 CSS 层叠顺序，确保切换胶囊白底清晰。
  - `apps/web/src/components/training/TrainingLoadChart.vue`：补齐响应式 X 轴防重叠与 `width: 100%; min-width: 0`。
  - `apps/web/src/components/training/TrainingTypeChart.vue`：全部训练未分类时销毁 ECharts 圆环图并呈现简洁的未分类说明状态卡。
  - `apps/web/src/views/TrainingCalendar.vue` & `TrainingProgressTab.vue`：移除重复的独立「跑量趋势」折线图卡片；摘要条统一为 4 格（PC `4×1`，移动端 `2×2`：`训练天数`、`独立活动`、`平均用力程度`、`RPE 覆盖率`）。
- **日历、活动列表、工具箱与页脚**：
  - `apps/web/src/components/training/TrainingCalendarTab.vue`：移动端筛选栏收敛为紧凑双行；汇总卡明确区分 `训练天数`、`独立活动`、`课表完成`；修复 `summaryPlannedCompletedLabel` 回退逻辑（禁止在缺少 `planned_completed_days` 时回退到包含计划外活动的 `completed_days`，并已在重启新后端后实测呈现 `3/4 天`）；分离计划外活动摘要与正式 `计划内容`；统一配速四舍五入并标注计时/移动时长说明。
  - `apps/web/src/components/training/ActivityDetailDrawer.vue`：展示 `计时用时`、`移动时间`、`移动均配` 并统一配速四舍五入。
  - `apps/web/src/components/training/TrainingActivitiesTab.vue`：PC（`>= 1024px`）采用紧凑分组表格布局减少空白，移动端（`< 1024px`）保持触屏独立卡片，同日多条独立活动分开展示。
  - `apps/web/src/views/ToolsHubView.vue`：4 项核心工具（`AI 制定计划`、`负荷与恢复`、`配速计算器`、`数据管理`）改为移动端/平板 `2×2` 紧凑网格、PC `4×1` 横排；移除装饰标签与独立的「打开工具」文字，整卡可点击并保留按压反馈；更多工具维持紧凑列表。
  - `apps/web/src/components/SiteFilingFooter.vue` & `apps/web/src/design-system/tokens.css`：主题令牌化页脚并紧凑移动端排版（高度由 `94px` 降至 `50px`，完整保留备案信息与链接），同步更新主题过渡选择器列表。
  - 同步更新 `apps/web/src/types/models.ts`、`apps/web/src/api/mobileTraining.ts`、`apps/web/src/utils/activityDisplay.ts`。

### 2.3 微信小程序与统一移动端对齐（`mobile/`）

- `mobile/src/pages/tools/index.vue`：4 项核心工具调整为 `2×2` 紧凑卡片并与 Web 信息架构一致，其余工具保留紧凑列表。
- `mobile/src/pages/training/index.vue` & `mobile/src/pages/analytics/index.vue`：整合每日跑量柱状/折线切换，移除重复「跑量趋势」卡，更新 `2×2` 指标卡。
- `mobile/src/components/charts/TrainingTypeDonut.vue`：全未分类时抑制无分析价值的圆环/堆叠图并显示状态说明。
- `mobile/src/types/calendar.ts` & `mobile/src/components/training/PlanCalendar.vue`：同步 DTO 字段，防止计划外标题显示于「计划内容」下，区分训练天数、活动次数与课表完成。

### 2.4 单测同步

- 新增 `apps/web/src/components/training/Phase241Components.test.ts`（4 tests）。
- 更新 `apps/web/src/views/TodayViewWorkbench.test.ts`、`apps/web/src/views/ToolsHubView.test.ts`、`apps/web/src/design-system/motion-phase23.test.ts`。

## 3. 数据口径审查结果

1. **近 7 天 4 次训练 vs 5 条独立跑步活动**：
   - `GET /api/mobile/training` 按已完成的 `WorkoutLog` 统计课表/日志次数（示例中为 `4`）。
   - `GET /api/mobile/activities` 按独立跑步活动展开每条关联 `ExternalActivity`，并同时包含未关联或 `needs_review` 的 `ExternalActivity`（示例中为 `5`）。
   - 已在后端摘要接口与首页、进度页、日历页、活动页明确拆分 `训练天数`、`独立活动` 与 `课表完成次数`（并在隔离预览数据中准确展示 `训练天数 5 天` / `独立活动 6 条（含 3 条待核对）` / `课表完成 3/4 天`）。
2. **12 月 29 日活动列表与日历详情平均配速不一致**：
   - **根因**：`server/integrations/activity_provider/garmin.py` 此前将 Garmin `movingDuration` 映射进 `timer_time_seconds`，`garmin_sync_service.py` 按 `timer_time_seconds`（实为移动时间）重算 `WorkoutLog.avg_pace_seconds_per_km`；而 `ExternalActivity.average_pace_seconds_per_km` 基于 Garmin `averageSpeed`（计时时长口径）。此外 `training_calendar_service.py` 此前直接返回历史 `WorkoutLog.avg_pace_seconds_per_km`。
   - **统一口径**：主平均配速统一采用 **计时时长 `duration_seconds / 距离`**；`moving_time_seconds` 与 `移动均配` 在活动详情抽屉与日历时长说明中独立标注，不混淆计算。
3. **训练日历周期筛选与计划外活动**：
   - 切换训练周期筛选时不再隐藏该周期之外日期的真实跑步活动。
   - 计划外活动日期保持 `planned_content = None`，仅在 `activity_summary` 与当天活动列表中展示，避免误标为正式课表。

## 4. 验证与构建报告

### 4.1 自动化测试与构建

| 范围 | 命令 | 结果 |
| --- | --- | --- |
| 后端定向 pytest | `.venv\Scripts\python.exe -m pytest tests/test_phase241_data_consistency.py tests/test_phase22_consistency.py tests/test_mobile_api.py tests/test_training_calendar.py tests/test_garmin_rpe_pipeline.py tests/test_race_lap_fidelity.py -q` | **71 passed, 3 skipped**（`17.14s`，3 项 skipped 为需实盘 MySQL 的 `test_training_calendar.py` 用例） |
| Web `apps/web` | `npm run typecheck` | **PASS**（0 error） |
| Web `apps/web` | `npm run test` | **PASS**（**61/61 test files, 300/300 tests**, `29.50s`） |
| Web `apps/web` | `npm run build` | **PASS**（`15.46s`） |
| 小程序 `mobile` | `npm run typecheck` / `npm run test` / `npm run build:h5` / `npm run build:mp-weixin` | 上轮改动后未再修改 `mobile/`：**PASS**（typecheck 0 error、vitest **36/36**、H5 与 `mp-weixin` 构建均成功） |
| 微信开发者工具 CLI | `cli.bat open --project mobile\unpackage\dist\build\mp-weixin` | **PASS**（exit code 0，`√ open`，IDE 监听 `http://127.0.0.1:42933`） |

### 4.2 8 视口浏览器审计（隔离 MySQL + Playwright）

脚本：[phase241_audit.cjs](../../apps/web/scripts/phase241_audit.cjs)  
报告：[before/audit-report.json](../../apps/web/evidence/phase241/before/audit-report.json) / [after/audit-report.json](../../apps/web/evidence/phase241/after/audit-report.json)

| 视口 | Before 首页宽度偏差 | After 首页宽度偏差 | `docOverflow` / `stageOverflow` | 底部遮挡 (`occludedPx`) | 页脚高度 |
| --- | --- | --- | --- | --- | --- |
| `320×640` | `.gl-area-mileage:-17`, `.gl-area-upcoming:-43` | **无（全部 `0`）** | `0 / 0` | `0` | `94px → 50px` |
| `360×780` | `.gl-area-mileage:-49`, `.gl-area-upcoming:-75` | **无（全部 `0`）** | `0 / 0` | `0` | `94px → 50px` |
| `390×844` | `.gl-area-mileage:-79`, `.gl-area-activities:-18`, `.gl-area-upcoming:-105` | **无（全部 `0`）** | `0 / 0` | `0` | `94px → 50px` |
| `430×932` | `.gl-area-mileage:-119`, `.gl-area-activities:-58`, `.gl-area-upcoming:-145` | **无（全部 `0`）** | `0 / 0` | `0` | `94px → 50px` |
| `768×1024` | 无 | **无（全部 `0`）** | `0 / 0` | `0` | `47px → 46px` |
| `1280×800` | 62:38 双栏设计 | 62:38 双栏设计 | `0 / 0` | n/a（桌面侧栏） | — |
| `1440×900` | 62:38 双栏设计 | 62:38 双栏设计 | `0 / 0` | n/a（桌面侧栏） | — |
| `1920×1080` | 62:38 双栏设计 | 62:38 双栏设计 | `0 / 0` | n/a（桌面侧栏） | — |

额外断言：`overviewHasSeparateTrendChart` 由 `true` 变为 `false`；`unclassifiedStateVisible: true`、`unclassifiedHasNoDonutCanvas: true`；`pageErrors: []`；`tools` 全 8 视口 `coreCount: 4`、`hasOpenToolText: false`、`hasTagChips: 0`、`docOverflow: 0`。

（注：`after/audit-report.json` 记录的一条 `401 (Unauthorized)` 来自 Playwright 未登录前首次探测会话的预期响应，页面无任何 JS 运行时异常。）

### 4.3 视觉复核与临时进程清理

- 已人工复核更新后的 `training-overview-390-28d.png`、`training-overview-390-line.png`、`training-calendar-390.png`、`training-calendar-1440.png`、`today-320.png`、`today-1920.png`、`tools-1440.png`：
  - `柱状 | 折线` 切换胶囊已恢复清晰白底（`var(--paper)`）；`7天 | 28天` 保持暖橙高亮。
  - `training-calendar-390.png` 与 `training-calendar-1440.png` 中「课表完成」已正确显示 **`3/4 天`**；经放大截图排查 `.gl-cal-cycle-select` 文字无任何 CSS 线条遮挡或裁剪（缩略图中的视觉横线来自中文字体横画对齐）。
- 验证结束后已优雅关闭隔离后端（`18732` / 临时 MySQL `33972`）与 Vite 开发服务器（`5175`），确认三端口均已释放且 `.stop-backend` 已清理。

## 5. 限制与未验证项

- 当前无连接物理手机真机，微信小程序真机软键盘、触觉反馈与弱网表现尚未执行真机实测。
- 生产环境未部署、未执行线上回归。
- `tests/test_training_calendar.py` 中 3 项需实盘 MySQL 的测试在本地 pytest 中跳过（隔离后端联调与 Playwright 页面审计已覆盖日历主链路）。

## 6. 开源候选与私有边界

- **通用布局 / 视觉 / 图表候选（未来可考虑抽离开源）**：
  - `RollingMileageHeroCard.vue`（通用柱状/折线切换与断线图表壳）
  - `TrainingTypeChart.vue`（含全未分类空态处理的通用分布图）
  - `TrainingLoadChart.vue`（响应式防重叠坐标轴趋势图）
  - `WorkbenchKpiStrip.vue`（响应式 4×1 / 2×2 KPI 条）
  - `TrainingActivitiesTab.vue`（PC 紧凑表格 + 移动端独立卡片双态列表模式）
  - `SiteFilingFooter.vue`（紧凑多端合规页脚布局）
- **严格私有核心（不开源）**：
  - Gilo 教练提示词、规则与编排逻辑
  - 训练领域服务、配速/负荷/恢复算法及 Reol Model 安全判断
  - `runner_memory`、设备同步映射与所有用户隐私数据
