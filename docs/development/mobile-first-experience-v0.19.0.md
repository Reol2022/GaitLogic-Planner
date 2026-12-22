# GaitLogic v0.19.0 候选 — 移动端首次体验、AI 计划生成与键盘修复记录

- **日期**：2026-12-22
- **工作区**：唯一主工作区 `master`，基线 HEAD `29a4af7db332`
- **目标版本**：建议 `v0.19.0`（待维护者批准后正式升版；当前代码版本源维持 `0.18.0` / Mobile `0.1.0`）
- **Forge 任务**：`task-20261222115126-924a19c4`（`Standard`）
- **数据库迁移**：无（`usage_event.event_name` 已为 `VARCHAR(64)`，异步计划任务复用既有 `ai_plan_job` 表）

## 一、Phase A 真实问题根因审计（已脱敏）

1. **新用户引导缺失与首页冷启动**：
   - Web 端已存在 `WelcomeView.vue`、`GET /api/onboarding/status` 与路由守卫，但 `mobile/pages/auth/login.uvue` 登录成功后直接 `switchTab('/pages/today/index')`，未查询引导状态；且 `mobile/migration-map.json` 中 `/welcome` 仍为 `pending`。
   - Web 端跳过引导仅写入 `localStorage`，同一账号跨设备登录会重复触发引导；且服务端缺少「未初始化 / 无记录无计划 / 有记录无计划 / 待确认草稿 / 活跃周期 / 周期完成 / 已跳过」统一生命周期语义。
   - 小程序 `pages/today/index.uvue` 对无计划新用户直接渲染 `0 公里` 黑底摘要卡，缺少明确下一步操作。
2. **AI 训练计划生成失败与表单过重**：
   - 移动端直接同步请求 `POST /api/ai-plan/generate`（600s 超时），微信真机与网关在长耗时生成期间极易超时/断连，且 `manifest.json` 未显式提升 `networkTimeout`。
   - 服务端 `ai_plan_job` 历史记录中存在真实 `Connection error.` 失败与 `Weekly review generation failed: BadRequestError` 记录，而移动端 `ApiClient` 将 `400/409/429/503` 错误笼统覆写为通用提示，导致用户无法获知真实失败原因（冷却、额度耗尽、约束冲突、超时等）。
   - `AIPlanGenerateRequest` 强制要求 `target_distance`，不支持无比赛目标的规律训练用户；`validate_generated_plan` 对结构化处方周跑量采用严格浮点等值比较，存在微小舍入误拦截风险。
   - 原移动端 `ai-plan.uvue` 将 20 个表单字段 + 7 个每日时间字段单页平铺，首次用户填写门槛过高。
3. **手机键盘弹出后输入框偏移与文字错位**：
   - 编译产物 `uvue.wxss` 对 `input` / `textarea` 全局设置 `display: flex; flex-direction: column;`，在微信小程序 Vapor 渲染下与原生输入覆盖层定位冲突。
   - 全量审计确认除 `pages/coach/index.uvue` 外，全部表单页（`RunnerForm`、`login`、`register`、`settings`、`runner-memory`、`pace`、`garmin-settings`、`imports`、`conversations` 等）均未处理键盘高度变化，未配置 `:always-embed="true"`，也缺乏统一的 `scroll-into-view` 与底部占位避让。
   - `coach/index.uvue` 开启 `:adjust-position="true"`，叠加 `flex` 全屏布局容易导致整页或输入栏双重抬升。

## 二、Phase B–E 核心实现与兼容性边界

1. **统一服务端生命周期状态（零迁移）**：
   - `planner_core/enums.py`：在 `UsageEventName` 中新增 `onboarding_skipped`、`onboarding_reopened`、`onboarding_completed`。
   - `server/schemas/onboarding.py`、`server/services/onboarding_service.py`、`server/api/routes/onboarding.py`：保留全部 4 个旧字段，向后兼容扩展 `lifecycle_stage`、`recent_record_count_28d`、`recent_distance_km_28d`（缺失距离保持 `null`）、待确认草稿、活跃周期、已完成周期、设备连接、活跃计划任务及 `recommended_next_action`；新增 `POST /api/onboarding/skip` 与 `POST /api/onboarding/reopen`（严格 JWT `get_current_user` 隔离）。
   - Web 端 `web/src/api/onboarding.ts`、`WelcomeView.vue`、`router/index.ts`、`MyView.vue` 同步接入服务端跳过与重开状态，保留离线 `localStorage` 缓存。
2. **AI 计划生成修复、异步任务与 3 步向导**：
   - `server/schemas/ai_plan.py` 与 `ai_plan_*` 服务：新增 `training_goal_type`（`race` / `regular_training`）、`goal_description`，无比赛目标允许 `target_distance=None`；周跑量合计校验对齐 `Decimal('0.1')` 容差。
   - 复用既有 `ai_plan_job` 表新增 `POST /api/ai-plan/jobs`、`GET /api/ai-plan/jobs/latest`、`GET /api/ai-plan/jobs/{job_id}`，支持 24h 缓存命中、防重复提交（同 prompt 幂等返回、不同 prompt 返回 `409`）、超时任务自动收敛（`max(600s, timeout+90s)`）、失败不扣额度及独立 `SessionLocal()` 后台执行（并保留同步 `POST /api/ai-plan/generate` 向后兼容）。
   - `mobile/services/api/client.ts`：严格采用安全 `error_code` / 固定文案白名单透传可操作错误（绝不回显任意上游诊断或敏感内容）；`mobile/manifest.json` 增加 `networkTimeout: 120000`。
   - `mobile/pages/workspace/ai-plan.uvue` 与 `mobile/domain/plan-form.ts`：精简为 3 步向导（1. 训练目标 → 2. 个人训练基础 → 3. 每周训练安排），默认折叠高级设置，切换 `regular_training` 自动清空 `target_distance`，展示真实任务状态（无虚假百分比），支持页面重进恢复、失败安全重试、`?draft_id=` 直达预览与激活后快速跳转今日/日历。
3. **移动端引导与首页重构**：
   - 新增 `mobile/pages/workspace/onboarding.uvue`（3 步引导，设备连接可选），注册于 `pages.json` 分包，更新 `mobile/migration-map.json`（`/welcome` → `implemented`）。
   - `mobile/pages/auth/login.uvue` 登录后按服务端 `should_show_welcome` 分流；`mobile/pages/profile/index.uvue` 增加「新手引导与开始设置」重进入口。
   - 新增 `mobile/domain/today-state.ts`，重构 `mobile/pages/today/index.uvue`：明确区分新用户欢迎卡、待确认草稿卡、有记录无计划卡、周期完成卡、活跃周期、休息日、无计划及未同步状态。
4. **表单与键盘系统性修复**：
   - 抽取纯逻辑 `mobile/domain/keyboard-state.ts` 与 Vue 组合式封装 `mobile/services/keyboard.ts`（`useKeyboardAvoidance`）。
   - `mobile/styles/tokens.css` 补充 Vapor 单类选择器 `.input` / `.textarea-input` 块级盒模型覆盖与统一设计变量。
   - 升级 `mobile/components/common/RunnerForm.uvue`（支持 `textarea`、`:adjust-position="false"`、`:always-embed="true"`、`:cursor-spacing="28"`、事件透传与输入抖动防护），覆盖全部 14 个表单页及 `pages/coach/index.uvue` 动态 `paddingBottom` 输入栏。

## 三、自动化测试与构建验证结果

- **移动端静态检查（`npm run typecheck`）**：**PASS**（TypeScript 5.9.3 + SFC 语法，`pages: 31`，`vapor: true`；注：非原生编译）。
- **移动端单元测试（`npm test`）**：**`81 passed, 0 failed`**（含新增键盘状态机、Today 生命周期状态机、规律训练 payload、安全错误白名单测试及既有 Vapor 约束检查）。
- **移动端组件测试（`npm run test:components`）**：**`10 files, 53 passed, 0 failed`**（含新增 `onboarding-and-ai-plan.spec.ts` 4 项与既有 `workspace.spec.ts` 27 项）。
- **Web 类型检查 / 单元 / 构建**：
  - `npm run typecheck`：**PASS**
  - `npm test`：**`51 files, 253 passed, 0 failed`**
  - `npm run build`：**PASS**（`built in 14.27s`）
- **隔离 MySQL 8.0（`127.0.0.1:3307`）专项**：
  - `tests/test_onboarding_state.py` + `tests/test_ai_plan_async_jobs.py`：**`17 passed in 54.70s`（0 failed, 0 skipped）**
  - `tests/test_ai_plan_personalization_mysql.py`：**`16 passed in 49.73s`（0 failed, 0 skipped）**
  - `tests/test_mobile_api_mysql.py` + `tests/test_mobile_https_mysql.py`：**`18 passed in 6.23s`（0 failed, 0 skipped）**
- **后端全量回归（`pytest -q --tb=short -rs`）**：**`1,783 passed, 230 skipped in 394.45s`（0 failed, 0 errors）**；较基线 `1,766 passed, 230 skipped, 0 failed, 0 errors` 新增 **`17 passed`**、无新增跳过或回归。
- **`git diff --check`**：**PASS**。
- **既有基线问题核查**：此前报告的过期版本断言与 MCP lifespan 错误已在基线 `29a4af7` 修复，本次全量运行维持 0 failed / 0 errors。

## 四、阻塞项与人工真机验收步骤（`BLOCKED`）

- **微信小程序与 Android 原生构建**：`BLOCKED`（`D:\HBuilderX\cli.exe` 返回 `未检测到已打开的HBuilderX，请先执行cli open启动HBuilderX后再重试`，无头环境无法启动 GUI 编译上传）。
- **真机键盘与实盘 AI Provider 端到端验收**：`BLOCKED`（缺少真机设备与授权微信测试账号）。

**建议真机验收步骤（常规屏 + 窄屏 iOS/Android）**：
1. 在 HBuilderX 打开 `mobile/`，执行「发行 → 小程序-微信」并通过 `tools/prepare-wechat-upload.cjs` 检查包体 `< 2 MB`。
2. 使用全新测试账号登录，核验自动进入 3 步新手引导，跳过后返回今日页显示欢迎卡而非冷启动 `0 公里`。
3. 依次打开登录、注册、AI 计划 3 步表单、训练日志、恢复反馈、配速换算、意见反馈与 Gilo 聊天页：弹出/切换/关闭系统键盘时，确认输入文字与可见框位置一致、无双重抬升、焦点不被遮挡、收起后底栏恢复正常。
4. 在 AI 计划向导中分别提交「规律训练（无比赛）」与「备赛目标」：确认真实任务状态轮询、离开重进状态恢复、失败原因提示及安全重试、草稿确认激活后今日页与训练日历同步更新，且已有活跃周期时触发保护提示。

## 五、Forge / RES v0.2.0 真实使用评价

- **主动执行**：Agent 已主动执行 `doctor`、`begin`、`status`、`examination`（L1/L2/L3）与 `finish --plan`，无需用户逐条手动输入命令。
- **变更归属与配置细节**：`forge.project.json` 在 `begin` 前创建、随后修复 `server/mcp/catalog.py` 单引号正则，导致其被准确标为 `MIXED`；同时验证了 Forge 对 `.forge/` 未入仓、开发记录与 `docs/更新历史.md` 必填门禁的识别准确。
- **非阻断问题（仅记录，不修改 Forge 仓库）**：
  1. `examination` 将 9 个任务内新建未跟踪源码/测试文件同时计入 `untrackedRuntimeSources` 与 `silentSourceOverlays`，报告 `18` 条 `ProvenanceAnomalies`（存在重复计数）。
  2. `server/mcp/catalog.py` 等 Python 常量采用单引号时，正则模板示例未提示单/双引号兼容。
  3. Windows 下 `forge.project.json` 的 `checks` 若配置 `["npm", ...]`，Forge `spawnSync` 无 shell 启动会触发 `ENOENT`（需改为直接 `["node", ...]` 脚本入口）；本轮已通过改用 `node` 直呼解决，未修改 Forge 仓库。
- **证据新鲜度与审批门禁**：验证与结构化语义审查在代码与文档最终落盘后执行，证据保持新鲜；严格停在 Delivery Plan 审批节点，未越权提交、推送或部署。
