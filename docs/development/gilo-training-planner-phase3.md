# Gilo 训练规划第三阶段

依据 [集成审查](GILO_TRAINING_PLANNER_INTEGRATION.md)、[第一阶段实现](gilo-training-planner-phase1.md) 与 [第二阶段实现](gilo-training-planner-phase2.md) 完成受控正式应用、令牌绑定、幂等回执、日历回读与三端接入的加固与验证。工作目录为唯一主工作区 `E:\我的项目\Gaitlogic-planner`（`master@45f867c`），完整保留既有未提交修改，未执行提交、合并、推送或生产部署。

## 实现与审查修复

- **应用预览、绑定令牌与幂等回执**：`POST /api/ai-plan/drafts/{draft_id}/apply-preview` 生成 15 分钟有效的确认令牌并下发 `Cache-Control: no-store`，同时在任务快照保存 `_apply_preview` 绑定。`POST /api/ai-plan/drafts/{draft_id}/apply` 在账户锁与草稿行锁下核对当前版本、令牌摘要、启用方式（`activate`）、有效期与规则评估摘要，在同一事务内写入正式周期、执行正式课表回读校验并保存 `_apply_receipt`。`GET /api/ai-plan/drafts/{draft_id}/apply-receipt` 支持响应丢失后幂等回读。 [路由](../../server/api/routes/ai_plan.py) · [服务](../../server/services/ai_plan_service.py) · [Schema](../../server/schemas/ai_plan.py)
- **本轮审查修复（安全与边界隔离）**：
  1. `submit_ai_plan_revision` 复制父草稿输入快照时剔除 `_apply_preview` 与 `_apply_receipt`，防止改版后的新草稿继承旧确认令牌或回执。
  2. `_application_digest` 与 `_apply_preview` 显式绑定 `user_id`、`draft_id` 与版本号 `version`；`confirm_draft_application` 改用 `hmac.compare_digest` 校验 `token_hash`，并在回执重放与预览核验两处同时校验 `user_id`、`draft_id`、`version` 与 `activate`。
  3. `GET /api/ai-plan/drafts/{draft_id}/apply-receipt` 增加 `Cache-Control: no-store` 响应头与 `draft.job.user_id == current_user.id` 归属守卫。
  4. [TrainingCalendar.vue](../../apps/web/src/views/TrainingCalendar.vue) 适配 `AppLayout.vue` 的 `<KeepAlive :max="8">`：新增 `applyLinkedCalendarQuery`、`refreshCyclesAndCalendar`、query `watch` 与 `onActivated`，确保从 AI 计划页应用后跳转 `/training-calendar?tab=calendar&cycle_id=...&month=...` 时能刷新周期列表并定位新周期日历。
  5. [根 Web AI Plan](../../web/src/pages/workspace/ai-plan.vue) 与 [Mobile AI Plan](../../mobile/src/pages/workspace/ai-plan.vue) 在 `selectDraft`、`hide` 及取消确认面板时清空 `applicationPreview`，防止跨草稿残留预览元数据。
  6. 修复 [coachAgentDisplay.test.ts](../../apps/web/src/utils/coachAgentDisplay.test.ts) 因第一阶段新增 `TRAINING_PLAN_DRAFT` 枚举未同步断言导致的 1 项既有失败。

## 已通过的验证（Stage 3 `VERIFIED`）

| 检查项 | 实际结果 | 覆盖范围 |
| --- | --- | --- |
| 原冬训端到端隔离 MySQL 回归 | **9 passed**（`36.86s`） | [test_gilo_training_planner.py](../../tests/test_gilo_training_planner.py)：确认前正式周期/块/课/日志/提案零变动；旧版（v1/v2）`apply-preview` 与 `apply` 返回 `409`；v2 令牌在 v3 改版后失效且不泄漏 `_apply_preview`/`_apply_receipt`；篡改草稿 `planned_content` 返回 `409`；规则评估 `facts_hash` 变更返回 `409`；`activate` 不一致与过期令牌返回 `409`；跨账号访问 `apply-preview` / `apply`（携本人有效令牌）/ `apply-receipt` 均返回 `404`；`Cache-Control: no-store`；两次并发确认返回 `[200, 200]` 且回执一致、仅创建一个新周期、换用其他令牌返回 `409`；`2026-12` / `2027-01` / `2027-02` 三个月日历 API 与 DB `PlannedWorkout` 明细同草稿逐项一致。 |
| 后端 AI Plan / Gilo / 规则 / 日历组合回归 | **255 passed, 23 skipped**（`143.28s`） | 22 个测试文件：`test_ai_plan_*`、`test_structured_workout_plan`、`test_gilo_training_planner`、`test_gilo_automation`、`test_coach_conversation_*`、`test_coach_agent_api`、`test_coach_task_classifier`、`test_coach_presentation`、`test_training_rule_loop_presentation`、`test_agent_rule_tools`、`test_training_calendar`、`test_training_cycle_lifecycle`。 |
| `apps/web` 类型检查与全量单测 | `typecheck` 通过；**62/62 文件 / 314 项测试通过**（`25.35s`） | 新增预览→确认→带 `approval_token` 跳转日历、网络失败回读幂等回执与 `activated` 不一致拒收、历史版本禁用应用按钮测试（[AIPlanGeneratorFeedback.test.ts](../../apps/web/src/views/AIPlanGeneratorFeedback.test.ts)），并修复 `coachAgentDisplay.test.ts`。 |
| 根 `web` 类型检查与全量单测 | `typecheck` 通过；**3/3 文件 / 28 项测试通过**（`3.42s`） | [web/tests/ai-plan.spec.ts](../../web/tests/ai-plan.spec.ts) 新增 `apply-preview`、`approval_token`、`apply-receipt`、`is_current_version` 与 `applicationPreview` 清理断言。 |
| `mobile` `verify` | `typecheck` 通过；**7/7 文件 / 41 项测试通过**（`1.66s`） | [mobile/tests/ai-plan.spec.ts](../../mobile/tests/ai-plan.spec.ts) 新增同上三阶段接线及预览组件版本守卫断言。 |
| 隔离正式构建（未覆盖 `web-dist/`） | 全部成功 | 产物写入 `.deploy/stage3-builds/`（已被 `.gitignore` 忽略），清单见 `.deploy/stage3-builds/build-manifest.json`：`apps-web`（103 文件 / `5,327,784` bytes）、`root-web-h5`（111 文件 / `767,992` bytes）、`mobile-h5`（109 文件 / `883,364` bytes）、`mobile-mp-weixin`（288 文件 / `1,227,109` bytes），并记录 29 个阶段 1–3 源文件的 SHA-256。 |

## 发布门禁与待验收项（Part 2 `AWAITING_APPROVAL` / `BLOCKED`）

### 1. 真实 Provider（`deepseek-v4-flash`）端到端验收（已完成，隔离 MySQL）

按批准使用本机配置的 `deepseek-v4-flash`（`https://api.deepseek.com`，`thinking_mode=disabled`，`parallel_generation=true`）与合成跑者数据在隔离临时 MySQL 上执行了两轮验收（未触碰主库，未捏造计费单价，仅记录实测 token 消耗；`ai_plan_daily_limit=10`、`cooldown=0` 仅在隔离测试进程内放宽）。

- **首轮（推断 3 天/周，60 km/周，半马 `1:10:59`）**：SSE 受理 `0.266s`；因合成日志仅 3 天/周，`gilo_training_planner.py` 推断硬上限 `available_training_days_per_week=3`，导致 4 个并发 2 周批次全部触发 `第 1 周训练天数超过上限` 并重试至失败（**13 次调用**、墙钟 `20.579s`）。**保护生效**：未保存无效草稿、`formal_unchanged=true`、未扣除成功生成额度。此项暴露了在竞技目标下由低频日志推断刚性训练天数上限的产品质量风险，建议后续优先澄清或放宽默认提示。
- **第二轮（明确每周可训练 6 天，5×12 km 合成基线）**：共 **8 次 Provider 调用**、总 token **`39,998`**（输入 `30,408` / 输出 `9,590`；实际费用取决于当前账户计费档位）。

| 场景 | 墙钟 / 受理耗时 | Provider 调用与 Token | 实际结果与质量校验 |
| --- | --- | --- | --- |
| **S1 全周期冬训生成** | SSE `0.297s` / 总 `12.0s` | 6 次（大纲+4×2周+末周），`26,597` in / `7,526` out / `34,123` total | `success`（草稿 `#1`，`2026-12-30..2027-02-28`，`1:10:59`）；61 课次（52 结构化、含半马比赛日）；`STRUCTURED_CHECKED`；RAG 2.0 `USED`（4 条引用）；7 条风险提示；周跑量 `[60.9, 63.5, 66.9, 56.5, 68.9, 72.4, 64.9, 52.5, 41.8]` km；正式表零变动。 |
| **S2 下一自然周修改**（`01-04..01-10`） | `4.719s` | 1 次，`2,688` in / `1,832` out / `4,520` total | `success`（v2，`2` 课次变动）；窗口外逐项相同、`friday_is_rest=true`、`sunday_has_lsd=true`、`v1_is_current=false`；正式表零变动。 |
| **S3 单堂质量课修改**（`2027-02-06` `Mixed → T1/T2`） | `2.125s` | 1 次，`1,123` in / `232` out / `1,355` total | 真实模型未按要求改为阈值课型；第二阶段护栏正确拦截并返回 `模型未按要求调整目标课型，原草稿已保留。`，正式表零变动。 |
| **S4 在线取消**（第 3 周） | 取消接口 `0.172s` | 调用开始后立即取消 | `provider_started_before_cancel=true`、终态 `cancelled`、`draft_id=null`、额度保持 `2` 未扣减、v2 仍为当前版本、正式表零变动。 |
| **S5 正式应用与日历回读** | 本地事务 | 0 次模型调用 | v2 仅保存（`cycle_id=2`、`activated=false`），`apply-receipt` 一致，`2026-12` / `2027-01` / `2027-02` 三个月日历明细与草稿 100% 匹配。 |

### 2. 浏览器（`apps/web` / `mobile` H5）与微信开发者工具 CLI 验收

- **`apps/web`（Playwright + 本机 Chrome，隔离后端 `127.0.0.1:18089`）**：
  - 预热 `/training-calendar` 触发 `<KeepAlive :max="8">` 缓存后，经 `/ai-plan?job_id=...` 打开 v2 草稿、切回历史 v1（显示 `当前查看的是历史版本` 且 `保存并启用` 禁用）、切回 v2 预览确认弹窗显示 `第 2 版 · 2026-12-30 至 2027-02-28 · 19 堂训练`。
  - **真实丢响应恢复**：在 `POST /apply` 透传后端返回 `200` 后中止响应；前端自动调用 `GET /apply-receipt` 恢复同一回执、跳转 `/training-calendar?tab=calendar&cycle_id=2&month=2026-12`，周期下拉框刷新并选中新周期、日历展示 `合成轻松跑 跑步 5000 米 E`。`overflow_1440=0`、`overflow_390=0`、`page_errors=[]`。
  - **体验细节记录（非阻塞）**：丢响应中止瞬间 Axios 全局拦截器先弹出红色网络错误提示，随后恢复回执再弹出绿色成功提示；后续可为 `applyAIPlanDraft` 增设 `skipErrorMessage: true` 并仅在回执恢复失败时报错。
- **`mobile` H5（Playwright + 本机 Chrome，`390×844`）**：
  - 确认 `mobile/src/config/environment.ts` 严格拒绝明文 HTTP API 地址（仅接受 HTTPS）；通过 Playwright HTTPS 路由桥接至隔离后端 `18089`。
  - 历史 v1 草稿正确显示 `当前查看历史版本，请选择最新版本继续确认。`、禁用 `第 1 版` 并隐藏应用按钮（`第 2 版` 按钮文案在 `390px` 下「变动」两字换行，属轻微排版细节）。
  - 新草稿 `#3` 预览与确认弹窗显示 `第 1 版 · 2026-12-30 至 2027-02-28 · 19 堂训练` 与风险勾选按钮；在 `POST /apply` 模拟丢响应（后端因同名周期保护返回 `400`）时前端触发了 `GET /apply-receipt` 回读且未误报成功。`overflow_390=0`、`page_errors=[]`。
- **微信开发者工具 CLI**：`cli.bat open --project mobile/unpackage/dist/build/mp-weixin` 成功（`√ open`，IDE 端口 `42933`）；产物总计 **`1,198.3 KB`**（主包 `1,025.0 KB`、`pages/workspace` 分包 `173.4 KB`）。**物理真机微信运行与弱网操作仍待人工验收。**

### 3. 两套 Web 构建核对与可追溯候选发布包

- **生产 Web 目标确认**：核对最近一次发布归档 `.deploy/release-5d2ce3262ce9.tar.gz`，其 `web-dist/` 来自 **`apps/web`（`0.18.0`）**（含 `index.html` 与 `admin.html`）。根 `web/package.json` 与 `mobile/package.json` 仍为在途迁移版 `0.1.0`，`vite.web.config.mjs` 与 `scripts/deploy.ps1` 会整目录打包并混入当前工作区 WIP；[test_release_version_consistency.py](../../tests/test_release_version_consistency.py) 仍有 3 项既有失败（`web/package.json` `0.1.0 != 0.18.0`、缺少 `web/src/config/app.ts`、README 锚点变化）。
- **可追溯候选发布包（已生成，未部署）**：基于干净 `git archive HEAD`（`45f867c`）仅叠加 12 个阶段 1–3 运行时文件 + `.deploy/stage3-builds/apps-web/`（`0.18.0`），排除全部无关 WIP，未改动根 `web-dist/`：
  - 归档：`.deploy/stage3-release/release-gilo-planner-stage3.tar.gz`（`11,164,733` bytes，SHA-256 `6965b2fd94430a463b77cda17d7ab5e0b3ba3db5e3c8e3c15fd19ee712495c30`）
  - `code.tar`：SHA-256 `2b4e5dfa1185745c1069ac486569e9eced2437195b97df17faf21925ca4ab958`
  - 清单：`.deploy/stage3-release/release-bundle-manifest.json`（含 12 项运行时覆盖文件 SHA-256 与 `103` 个 `web-dist` 文件）

### 4. 阶段 1–3 完整源文件清单（29 项，排除无关 WIP）

- 后端与配置（13 项）：`.env.example`、`planner_core/config.py`、`server/agent/enums.py`、`server/api/routes/ai_plan.py`、`server/schemas/ai_plan.py`、`server/schemas/coach_agent.py`、`server/schemas/coach_conversation.py`、`server/services/ai_plan_revision.py`、`server/services/ai_plan_service.py`、`server/services/coach_conversation_service.py`、`server/services/gilo_training_planner.py`、`server/services/training_rule_loop_service.py`、`tests/test_gilo_training_planner.py`。
- `apps/web`（11 项）：`apps/web/src/api/aiPlan.ts`、`apps/web/src/components/AIPlanSchedulePreview.vue`、`apps/web/src/types/coachAgent.ts`、`apps/web/src/types/models.ts`、`apps/web/src/utils/coachAgentDisplay.ts`、`apps/web/src/utils/coachAgentDisplay.test.ts`、`apps/web/src/views/AIPlanGenerator.vue`、`apps/web/src/views/AIPlanGeneratorFeedback.test.ts`、`apps/web/src/views/CoachAgentView.vue`、`apps/web/src/views/CoachAgentView.test.ts`、`apps/web/src/views/TrainingCalendar.vue`。
- 根 `web` 与 `mobile`（5 项）：`web/src/pages/workspace/ai-plan.vue`、`web/tests/ai-plan.spec.ts`、`mobile/src/pages/workspace/ai-plan.vue`、`mobile/src/components/training/AiPlanSchedulePreview.vue`、`mobile/tests/ai-plan.spec.ts`。

### 5. Forge Stack 活跃任务实查（只读，未修改）

执行 `node E:\我的项目\forge-stack\cli\forge.mjs doctor` 返回 `BLOCKED doctor | Can start new task: NO`：
- Blockers：`HEAD changed outside recorded delivery receipts`；`Version mismatch detected across web/package.json`。
- Warnings：活跃任务 `task-20261223072656-0a5e0411`（RAG 2.0，`baselineHead: e1b4abcd`）仍为 `STARTED / OPEN`；`Verification status is STALE`（7 项检查 `invalidations: 7`）；`Recorded semantic review is stale`（`review.json` 仍对应 `e1b4abcd` 的 `APPROVE`）。
- 本轮完整保留 `.forge/tasks/task-20261223072656-0a5e0411/` 及全部证据，待维护者明确指定结项/归档方式后登记发布任务。

### 6. 生产部署与开关启用（仍待目标与单独授权 / `BLOCKED`）

- 本工作区不含生产 SSH 主机、凭据与获准冒烟账号，未执行生产部署、建立回滚点、启用 `GILO_TRAINING_PLANNER_ENABLED`（默认仍为 `false`）及线上健康/版本/开关回读。

## 交付状态

- 第三阶段代码、隔离 MySQL 回归、三端构建、真实 `deepseek-v4-flash` 端到端基准、Playwright `apps/web` + `mobile` H5 验收、微信开发者工具 CLI 打开与可追溯候选发布包：`IMPLEMENTED / VERIFIED / REVIEWED`。
- 物理微信真机验收、Forge 旧任务结项/新登记、根 `web` `0.1.0` vs `0.18.0` 对齐、Git `commit` / `push` 与生产目标部署及 `GILO_TRAINING_PLANNER_ENABLED` 灰度启用：`AWAITING_APPROVAL / BLOCKED`。
- 版本判断：不升版（产品/后端/`apps/web` `0.18.0`，根 `web`/`mobile` 在途迁移 `0.1.0`）。变更归入 [待发布更新历史](../更新历史.md)。
- 未创建新分支或 Worktree，未执行 `commit` / `merge` / `push` / `deploy`。建议提交信息：`feat(gilo): add preview token binding, idempotent apply receipt, and calendar readback`。
