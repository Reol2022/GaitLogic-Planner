# GaitLogic Phase 2.2 · Web 与微信小程序体验统一及关键故障修复

> 状态：本地主工作区已实现并通过自动化、隔离 MySQL 联调及截图复核；**未提交、未合并、未推送、未升版、未部署生产**。  
> 分支 / 基线：`master` @ `c1ac545`（保留既有 Phase 2.1 未提交工作区变更，未创建额外 Worktree）。

---

## 1. Gilo 关键故障根因与修复证据

### 1.1 小程序输入框遮挡与无法点击

- **根因**：
  1. `mobile/src/pages/coach/index.vue` 中 scoped 规则 `.chat-note { padding-bottom: calc(10px + env(safe-area-inset-bottom)); }` 与 `mobile/src/styles/tokens-mp.css` 的 `.chat-shell .chat-note` 选择器优先级相近且后加载，导致输入区域落入自定义 `FloatingTabBar`（`position: fixed; z-index: 200`）覆盖区域。
  2. `mobile/src/styles/tokens-mp.css` 中 `.composer` 使用 `backdrop-filter`，在微信小程序原生 `<textarea>` 上可能影响触摸与合成层点击。
  3. 未订阅 `uni.onKeyboardHeightChange` / `offKeyboardHeightChange`，软键盘弹起/收起时缺少动态避让与恢复。
  4. H5 移动端（`< 1024px`）联调截图复核中还发现 `mobile/src/styles/layout.css` 保留了旧规则 `#app .chat-shell .chat-note { padding-bottom: calc(88px + env(safe-area-inset-bottom)); }`，与 `.composer-dock` 叠加形成约 `178px` 底部留白。
- **修复**：
  - `mobile/src/pages/coach/index.vue`：引入独立 `.composer-dock`（`z-index: 30`）承载输入栏、`chat-input-wrap` 与底部说明，按 `MP-WEIXIN` / `H5` 区分底部留白并在 `.kb-open` 时收敛为 `6px`；在 `MP-WEIXIN` 生命周期内注册/卸载 `uni.onKeyboardHeightChange`；统一为单一持续主对话（调用 `service.defaultConversation()`），移除新建对话、管理会话抽屉/搜索及独立「数据说明」/`.limits-box`。
  - `mobile/src/styles/tokens-mp.css`：移除 `.composer` 的 `backdrop-filter`（改为实底 `var(--bg)` 与顶部分隔线），将 `FloatingTabBar` 避让迁移至 `.chat-shell .composer-dock`。
  - `mobile/src/styles/layout.css`：将 H5 `< 1024px` 下 `#app .chat-shell .chat-note` 的 `padding-bottom` 调整为 `4px`，消除重复留白。
  - `mobile/src/components/coach/CoachStructuredResponse.vue`：新增 `evidenceRefs` prop，将折叠区收敛为去重且默认折叠的「训练知识依据」（仅保留 `knowledge_citation` 与 `evidenceRefs`，移除独立 `evidence_card` 区块）。

### 1.2 Gilo 回答长期停留在处理中 / 待核对

- **根因**：
  1. `server/services/coach_conversation_service.py` 中 `get_turn_status()`、`list_messages()` 与 `cursor_messages()` 未对超时租赁（expired lease）或孤立 `pending` 助手占位消息（`conversation.processing_turn_id != client_turn_id`）进行收敛，导致异常中断后消息长期滞留 `pending`。
  2. `server/services/coach_sse.py` 将 `stop.is_set` 直接作为 `disconnected` 回调传给 worker，客户端短暂断连或网关超时会误中止有界后台回合。
  3. `mobile/src/adapters/transport/stream.ts` 缺少网关整包缓冲未触发 `onChunkReceived` 时的回退读取、缺少 `TIMEOUT` 与 `NETWORK` 错误分类，并存在最终 chunk 与 `success` 同 tick 时的竞态风险；`mobile/src/services/chat/stream.ts` 未完整区分 HTTP 状态码与流式失败。
  4. `mobile/src/pages/coach/index.vue` 中 `load()` 在存在 `pendingTurn` 时未主动调用 `turnStatus` 核对，且「核对本轮状态与消息」按钮曾与共享 `loading` 状态耦合导致禁用。
- **修复**：
  - `server/services/coach_conversation_service.py`：新增 `_reconcile_stale_turn()`（行锁校验超时后收敛，绝不提前释放有效未过期租赁），并在 `list_messages()`、`cursor_messages()` 与 `get_turn_status()` 中调用；`get_turn_status()` 在 `processing_turn_id != client_turn_id` 时将孤立 `pending` 消息终态化。
  - `server/services/coach_sse.py`：将 `worker(emit, stop.is_set)` 调整为 `worker(emit, lambda: False)`，使短暂断连仅停止 SSE 推流而不误杀有界后台执行（显式取消仍通过清空 `processing_lease_id` 与租赁探测生效）。
  - `mobile/src/adapters/transport/stream.ts`、`mobile/src/services/chat/stream.ts`、`mobile/src/types/contracts.ts`：补齐 `toArrayBuffer`（复制 `Uint8Array` 规避 `SharedArrayBuffer` 类型错误）、整包回退、`setTimeout(..., 0)` 延后 `success` 结算、`TIMEOUT`/`NETWORK` 分类、HTTP 状态码保留（`401/409/429/400/422/403/503`），以及消息生命周期契约字段（`lifecycle`、`progress`、`evidence_refs`、`created_at`、`completed_at`、`message_id`）。
  - `mobile/src/pages/coach/index.vue`：建立显式状态机（`idle | processing | pending_check | completed | failed | cancelled`），按用户隔离持久化未决回合（`gaitlogic.coach.pending_turn.v1`），提供有界自动轮询核对、独立可点击的「核对本轮状态与消息」按钮（`checkingTurn`）、显式取消与人工重试（禁止盲目自动重发）。
  - `apps/web/src/views/CoachAgentView.vue`：在存在 `restoredTurn` 时补充「核对本轮状态与消息」按钮（`checkRestoredTurn()`），回合完成后自动清理残留 `submitError`/`retryPayload`。

---

## 2. Web 与微信小程序训练中心统一源码

两端统一为「**进度**（默认）/ **日历** / **活动**」三个一级子页面，保留各自平台交互优势（Web PC 多栏宽屏与右侧日期详情面板，手机网页与小程序保持一致移动端结构）。

- **Web 端 (`apps/web/`)**：
  - 入口与路由：`apps/web/src/views/TrainingCalendar.vue`（同步 `?tab=overview|calendar|records`）、`apps/web/src/router/index.ts`（`/training-calendar` 标题更新为「训练中心」，新增 `/training` 重定向）、`apps/web/src/design-system/components/GlassNavigation.vue`（命令面板标签更新为「训练中心」）。
  - 数据接口与类型：`apps/web/src/api/mobileTraining.ts`、`apps/web/src/types/models.ts`（扩展 `TrainingCalendarDay` 可选字段）。
  - 子页面与图表组件：`apps/web/src/components/training/`
    - `TrainingProgressTab.vue`、`TrainingCalendarTab.vue`、`TrainingActivitiesTab.vue`
    - `RollingMileageHeroCard.vue`（暖白/浅暖橙渐变卡片与深色自适应，7/28 天切换，干净 Y 轴刻度 `interval: yMax / 2`）
    - `DistanceTrendChart.vue`（缺失或无记录日期自动断线）
    - `TrainingLoadChart.vue`、`TrainingTypeChart.vue`、`ActivityDetailDrawer.vue`
  - 单元测试：`apps/web/src/views/TrainingCenterAndTodos.test.ts`（补充 `runnerState` / `mobileTraining` mock，保留 `TrainingPlanWriteInbox` 缺失断言）。
- **微信小程序 / H5 端 (`mobile/`)**：
  - `mobile/src/pages/training/index.vue`（默认「进度」，接入暖色/深色 `--mileage-hero-*` 令牌，活动页与日历当天活动切换为 `/api/mobile/activities`，修复 `.act-dist-num` 390px 下 `km` 换行）。
  - `mobile/src/components/training/PlanCalendar.vue`、`mobile/src/types/calendar.ts`、`mobile/src/utils/training-ref.ts`（支持可选 `activityRef`）。

---

## 3. 实际运行截图清单 (`apps/web/evidence/phase22/`)

| 类别 | 文件 | 说明 |
| --- | --- | --- |
| Web PC (1440/1920) | `web-training-progress-light-1440.png`、`web-training-progress-dark-1440.png`、`web-training-progress-28d-1440.png`、`web-training-progress-1920.png` | 进度总览（浅/深/28天/宽屏），Y 轴刻度 `0 / 5 / 10` 整洁 |
| Web PC 日历与活动 | `web-training-calendar-light-1440.png`、`web-training-activities-light-1440.png`、`web-training-activity-drawer-1440.png` | 月历+右侧日期详情、独立活动列表及抽屉 |
| Web PC 其他页 | `web-runner-state-light-1440.png`、`web-runner-state-dark-1440.png`、`web-coach-1440.png` | 训练状态页主题统一、单一主对话 Gilo |
| Web 手机端 (390px) | `web-training-progress-390.png`、`web-training-calendar-390.png`、`web-training-activities-390.png` | 手机浏览器适配（日历格隐藏拥挤「跑」角标并垂直堆叠圆点） |
| Mobile H5 (390px) | `mobile-training-progress-light-390.png`、`mobile-training-progress-dark-390.png`、`mobile-training-calendar-390.png`、`mobile-training-activities-390.png` | 暖白/深色滚动跑量卡片、单行 `8.74 km / 8.12 km / 6.2 km` 活动卡片 |
| Mobile H5 状态与 Gilo | `mobile-status-390.png`、`mobile-coach-light-390.png`、`mobile-coach-dark-390.png` | 训练状态枚举中文化、Gilo 输入框与底部导航无重叠且留白均衡 |
| 微信开发者工具模拟器 | `mp-simulator-home.png`（`mp-simulator-training.png`、`mp-simulator-coach.png` 停留在登录重定向页） | `iPhone 12/13 (Pro)` `390×762`，登录页真实渲染通过 |
| 审计 JSON | `phase22-web-audit.json`、`phase22-mobile-h5-audit.json` | 自动化断言与布局测量输出 |

---

## 4. 跨端训练数据统计一致性审计报告

| 现象 | 根因 | 处理方案 |
| --- | --- | --- |
| 小程序训练进度近 7 天显示 4 次，而训练状态页显示 5 次 | `/api/mobile/training` 的 `summary.total_sessions` 仅统计**已完成**日志（`COMPLETED_STATUSES`）；`RunnerState` 同时提供 `sessions_7d`（含未完成/跳过等非休息日志）与 `completed_sessions_7d`。两者口径不同但此前主标题文案相同。 | `mobile/src/pages/workspace/status.vue` 与 `apps/web/src/components/runner-state/RunnerStateMetrics.vue`、`RunnerStateView.vue` 将主数值统一对齐为 `completed_sessions_7d` / `28d`（文案标注「已完成训练」）；当 `sessions_7d !== completed_sessions_7d` 时以次级说明标出差异。 |
| Web 训练日历大量显示「休息日」，但小程序存在实际训练记录 | `server/services/training_calendar_service.py` 在 `selected_cycle is None` 时提前返回全 `status_normalized=rest`；查询限制 `WorkoutLog.cycle_id == cycle_id`；同日日志使用字典覆盖（丢失多堂训练）；且忽略未关联的 `ExternalActivity`。 | 重写 `get_training_calendar()` 与 `build_day()`：无活跃周期时仍加载真实 `WorkoutLog` 与未删除/未忽略的未关联 `ExternalActivity`，按日聚合为列表；新增向后兼容字段 `day_state`（`planned_completed | planned_partial | planned_missed | planned_upcoming | unplanned_activity | confirmed_rest | no_plan_no_record`）、`has_plan`、`has_confirmed_rest`、`actual_activity_count`，严格区分无计划无记录、无计划有活动与已确认休息日。保留旧字段 `status_normalized=rest` 兼容既有调用方。 |

- **隔离 MySQL 实时联调校验（`127.0.0.1:18732`）**：
  - `training_7d_sessions: 2` == `runner_state_completed_7d: 2` == `activities_7d_completed_logs: 2`
  - `activities_7d_total: 5`（`2` 条已完成日志 + `3` 条待确认归属设备活动）
  - `calendar_day_states`: `{"no_plan_no_record": 25, "unplanned_activity": 2, "planned_completed": 2, "planned_upcoming": 2}`

---

## 5. 多活动独立展示测试结果

- **后端接口**：新增 `GET /api/mobile/activities`（`server/api/routes/mobile.py`、`server/schemas/mobile.py`、`server/services/mobile_read_service.py`），按每条独立关联的 `ExternalActivity`、每条未关联手动 `WorkoutLog`、以及每条未关联/待核对 `ExternalActivity` 输出独立记录；按日期倒序分组、同日按 `start_time_local ASC` 排序，保留来源去重规则且不将早/晚跑或热身/主课/冷身错误合并。
- **回归测试**：`tests/test_phase22_consistency.py` 覆盖同日多活动独立输出与关联去重、日历无周期/无计划有活动/未关联活动/确认休息日/空日期状态区分、4 vs 5 `completed_sessions_7d` vs `sessions_7d` 对齐及缺失距离保持 `None`。
- **更新 Allowlist**：`tests/test_mobile_api.py` 补充 `'/api/mobile/activities'`。
- **实时 UI 核验**：Web 与 Mobile H5 均实测展示 `5` 张独立活动卡片（`webActivityCardCount: 5`、`mobileActivityCardCount: 5`），同日多条记录（如 `2026-12-28` 两条记录）各自显示时间、来源、距离、用时、均配、均心率与状态，并在日期标题汇总 `2 条活动 · 合计 14.32 km`。

---

## 6. Gilo 对话正常及异常恢复测试报告

- **后端回归测试**（`tests/test_coach_conversation_service.py`，新增 5 项均通过）：
  - `test_get_turn_status_reconciles_expired_lease_only`
  - `test_get_turn_status_finalizes_orphaned_pending_message`
  - `test_list_and_cursor_messages_reconcile_expired_lease`
  - `test_cancel_turn_transitions_active_turn_to_cancelled`
  - `test_stream_coach_turn_does_not_cancel_worker_on_client_disconnect`
- **隔离环境端到端测试**：发送 `我今天跑什么？` 返回 `200`，`lifecycle: "completed"`，`status: "completed"`，`turn_status_code: 200`，`terminal: true`，`active_turn_after: null`。
- **Web 与 Mobile H5 交互审计**：
  - Web：`webCoachInputInteractive: true`，存在可点击输入框与「核对本轮状态与消息」恢复入口。
  - Mobile H5：真实点击 `<textarea>` 并输入 `我今天跑什么？` 后发送按钮可用（`mobileCoachSendEnabled: true`）；单一主对话检查通过（`hasNewChat: false`、`hasDrawerToggle: false`、`hasDataNotes: false`）；输入框与底部导航零遮挡（`pillBottom: 683`、`tabTop: 777`、`gapPx: 94`、`noOverlap: true`）。

---

## 7. 全局样式修改清单

1. **滚动跑量卡片 Design Tokens（5 处同步）**：新增 `--mileage-hero-bg-start`、`--mileage-hero-bg-end`、`--mileage-hero-border`、`--mileage-hero-ink`、`--mileage-hero-muted`、`--mileage-hero-bar`、`--mileage-hero-bar-active`、`--mileage-hero-grid`、`--mileage-hero-seg-bg`、`--mileage-hero-badge-bg`：
   - `mobile/src/services/theme.ts`
   - `mobile/src/styles/tokens.css`
   - `mobile/src/styles/tokens-mp.css`（通过 `floating-tabbar.spec.ts` WXSS 兼容检查）
   - `packages/shared/src/theme/index.ts`
   - `apps/web/src/design-system/tokens.css`
   - 配套图表色板：`mobile/src/wxcomponents/gait-bar-chart/chart-options.js`（浅色 `#6ec5b8` / `#ee6a24`，深色 `#3b9e93` / `#ff8c4c`）及对比度/令牌测试 `mobile/tests/theme.spec.ts`。
   - 实测渲染：浅色 `linear-gradient(148deg, rgb(255, 252, 248) 0%, rgb(255, 226, 206) 100%)`，深色 `linear-gradient(148deg, rgb(39, 38, 44) 0%, rgb(53, 40, 31) 100%)`。
2. **二级页面主题与枚举清理**：
   - `apps/web/src/components/runner-state/RunnerStateMetrics.vue`、`apps/web/src/views/RunnerStateView.vue`：移除硬编码浅色（`#fff`、`#fbfcfd`、`#1976d2`、`#344054`、`#1f4e79`），统一使用 V7.1 令牌。
   - `mobile/src/pages/workspace/status.vue`：中文化 `data_quality_level` / `freshness` / `source`，格式化时间戳并去除裸 `Asia/Shanghai`（`mobileStatusHasNoRawQualityEnum: true`）。
   - `mobile/src/pages/analytics/index.vue`：在可折叠「查看数据说明」内中文化 `gaps` 代码。
   - `mobile/src/pages/training/detail.vue`：中文化 `segment_validation.detail_status` 与 `source`，格式化 `fetched_at`。
3. **截图复核细节修复**：
   - `mobile/src/pages/training/index.vue`：`.act-left { flex: 1; }` 与 `.act-dist-num { white-space: nowrap; flex-shrink: 0; }`，解决 390px 下 `8.12 k` / `m` 换行。
   - `mobile/src/styles/layout.css`：修复 H5 移动端 `.chat-note` 与 `.composer-dock` 重复 `padding-bottom`。
   - `apps/web/src/components/training/RollingMileageHeroCard.vue`：Y 轴改为清晰整刻度（`interval: yMax / 2`）。
   - `apps/web/src/components/training/TrainingCalendarTab.vue`：`< 768px` 窄屏隐藏 `.gl-cell-badge` 并将圆点垂直置于日期下方。

---

## 8. 自动化测试与构建结果

- **后端 pytest**（7 个定向测试套件：`tests/test_phase22_consistency.py`、`tests/test_coach_conversation_service.py`、`tests/test_training_calendar.py`、`tests/test_mobile_api.py`、`tests/test_runner_state_service.py`、`tests/test_coach_presentation.py`、`tests/test_gilo_context_v31.py`）：**84 passed, 3 skipped（10.32s）**。
- **Web 端 `apps/web`**：`typecheck` PASS、`vitest` ALL PASS、修复图表/日历后 `build` PASS（`18.26s`）。
- **Mobile 端 `mobile`**：`typecheck` PASS、`vitest`（`layout.css` 修复后复跑）**4 files / 29 tests passed**、`build:h5` PASS、`uni build -p mp-weixin` PASS（`mobile/dist/build/mp-weixin` 总计 **1,173,218 bytes / 1,145.7 KB**，低于 2 MB 限制）。
- **Playwright 审计**：
  - Web（`apps/web/scripts/phase22_audit.cjs`）：`webDefaultTabIsProgress: true`、`webActivityCardCount: 5`、`webCoachInputInteractive: true`、`390 / 768 / 1280 / 1920` 宽度均 `docOverflow: 0`、`pageErrors: []`。
  - Mobile H5（`apps/web/scripts/phase22_mobile_h5_audit.cjs`）：全部断言通过、`pageErrors: []`、`consoleErrors: []`。
- **微信开发者工具模拟器**（`miniprogram-automator` 连接 `ws://127.0.0.1:9437`）：成功启动并捕获 `pages/auth/login`（`mp-simulator-home.png`，`iPhone 12/13 (Pro)` `390×762`）。

---

## 9. 已知问题与未验证 / `BLOCKED` 项

1. **微信开发者工具登录后页面（`BLOCKED`）**：本地隔离后端为明文 HTTP（`http://127.0.0.1:18732`），小程序强制要求受信任 HTTPS API 域名，故未能进入已登录的训练中心/Gilo 模拟器页面；登录页渲染正常。
2. **`mobile/output.cjs` 重命名提示**：执行 `build:mp-weixin` 后半步 `node output.cjs` 时，因微信开发者工具当时正打开 `mobile/unpackage/dist/build/mp-weixin` 而触发 `EBUSY`；最新小程序产物已完整写入 `mobile/dist/build/mp-weixin`（`1,173,218 bytes`）。关闭开发者工具后重新执行 `npm --prefix mobile run build:mp-weixin` 即可同步至 `unpackage/`。
3. **真机与外部实盘服务（`BLOCKED` / 未执行）**：微信真机软键盘弹起/收起与弱网断连恢复、真实外部 LLM 流式服务、真实 Garmin 同步及生产部署均未执行。
4. **Web 审计控制台日志说明**：`phase22_audit.cjs` 的 `consoleErrors` 含 4 条预期的未登录初始 `/auth/me` `401` 或可选端点 `404` 响应，`pageErrors` 为 `[]`。
5. **版本与工作区**：版本源未修改（`pyproject.toml` `0.18.0`、`apps/web/package.json` `0.18.0`、`mobile/package.json` `0.1.0`）；主工作区原有 Phase 2.1 未提交变更完整保留。
