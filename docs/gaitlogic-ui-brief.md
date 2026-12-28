# GaitLogic 产品界面与数据结构简报

核对范围为本机 Gaitlogic-planner 工作树，基线 HEAD 为 `e1b4abc`，包含扫描时已有的未提交改动。Web 和 FastAPI 标记为 0.18.0，移动工程为 0.1.0。以下为静态代码核对。[已实现] 表示找到页面与数据路径，或明确注明已实现的接口层。[开发中] 表示找到模型、预留类型或部分界面。功能开关、账号权限和部署环境会影响入口可见性。示例均为虚构数据，字段、枚举和单位取自代码。

## 1. 页面架构与多端清单

### Web（Vue 3）

| 一级导航或入口 | 二级页面及核心职责 |
|---|---|
| 固定快捷入口 [已实现] | `/today` 今日计划、实际记录、恢复和同步入口。`/training-calendar` 按日期看计划与执行、查看个人课程库。`/todos` 汇总待处理任务。`/coach` Gilo 对话、训练解释及提案入口。 |
| 训练记录 [已实现] | `/dashboard` 训练记录、统计及趋势。`/workout-import` 导入训练记录并预览。 |
| 状态与恢复 [已实现] | `/runner-state` 跑者状态、数据质量、证据和历史快照。`/training-readiness` 负荷趋势、恢复打卡和准备度。 |
| 训练与计划 [已实现] | `/training-plan` 活跃周期和当周计划总览。`/workouts` 每日课表，`/workouts/:id/log` 实际日志。`/cycles` 周期及目标赛事，`/blocks` 训练周和训练块。`/ai-plan` 生成、预览和应用 AI 草稿。`/plan-imports` 模板导入。`/weekly-review` 周复盘与调整草稿，`/adaptive-weekly-review` 本周复盘和自适应方案。`/pace-calculator` VDOT 和配速档案，`/pace-rules` 配速规则维护。 |
| 设备与数据 [已实现] | `/data-sync` 连接总览，`/data-sync/garmin` 认证、同步和待关联活动，设备入口受可见性配置控制。`/data-management` 数据管理入口。 |
| 个人与设置 [已实现] | `/my` 我的主页，`/runner-memory` 洛教练记忆，`/ai-coach-preference` 教练偏好，`/feedback` 反馈，`/welcome` 使用引导。 |
| 登录、错误及管理员 [已实现] | `/login`、`/register`、`/404`。主站管理页为 `/admin/users`、`/admin/ai-settings`、`/admin/system-settings`、`/admin/rule-governance`。独立 `/admin.html` 控制台使用 Hash 路由 `/login`、`/`、`/users`、`/ai`、`/system`、`/audit`，对应登录、概览、用户、AI、系统和审计。 |
| 路由别名 [已实现] | `/` → `/today`，`/excel-import` → `/plan-imports`，`/my-training-plan` → `/training-plan`，`/plan-import` → `/training-plan?tab=import`，`/garmin-sync` → `/data-sync/garmin`，`/admin` → `/admin/users`，未知路径 → `/404`。 |

导航可自定义。Web 窄屏复用相同路由，一级底部入口按今日、训练、Gilo、分析、我的归组，同时保留移动抽屉和「我的」二级入口。来源为 `web/src/router/index.ts`、`web/src/utils/sidebarNavigation.ts`、`web/src/layouts/AppLayout.vue`、`web/src/admin/main.ts`。

### 微信小程序与差异

- [已实现] 原生 TabBar 按 `mobile/pages.json` 为今日 `pages/today/index`、训练 `pages/training/index`、Gilo `pages/coach/index`、工具 `pages/tools/index`、我的 `pages/profile/index`。`pages/analytics/index` 分析从工具箱进入。
- [已实现] 主包还有 `pages/auth/login`、`pages/auth/register`、`pages/training/detail`、`pages/profile/settings`、`pages/profile/runner-memory`、`pages/profile/mcp-plan-write`。
- [已实现] `pages/workspace/` 分包页面为 `resources` 训练计划管理、`log` 日志、`pace` 配速换算、`recovery` 恢复、`feedback` 反馈、`ai-plan` AI 草稿、`cycle-state` 周期状态、`preferences` 教练偏好、`sync` Garmin 同步、`weekly` 周复盘、`tasks` 待办、`status` 训练状态、`pace-profile` VDOT 档案、`conversations` 对话管理、`imports` 模板导入、`exports` 下载导出、`garmin-settings` 设备设置、`history` 历史趋势、`onboarding` 使用引导。
- [已实现] 小程序以工具箱聚合多个 Web 侧栏功能，训练详情可独立打开，对话提案跳到分包周复盘。小程序管理员控制台和 Web 同等的个人结构化模板库界面，未在仓库中找到。

### 当前代码优先级

按页面、API 和数据闭环完整度归类。[已实现] 核心为周期 → 日历/今日 → 手工记录或 Garmin 入库 → 统计、恢复、周复盘 → 用户确认调整。Gilo 对话和 AI 计划草稿也有独立入口和应用路径。[开发中] 个人课程库后端写入能力多于 Web UI。COROS 有 `coros_native` 负荷来源契约，实际连接、认证、拉取适配器和设置页未在仓库中找到。教练团队端、队伍成员/权限流和团队工作台未在仓库中找到。

## 2. 六大核心模块的真实字段与交互口径

### 2.1 今日工作台

- [已实现] `TodayDashboardRead` 含 `today`、`has_active_cycle`、`lifecycle`、`workouts[]`、`tasks[]`、`data_sync`、`recovery_checkin_completed`。计划卡用 `id`、`workout_date`、`session_index`、`planned_content`、`main_type_normalized`、`planned_distance_km`、`target_pace_text`、`focus_note`。`workout_log` 可为空，关联执行字段有 `status_normalized`、`actual_distance_km`、`actual_duration_seconds`、`avg_pace_seconds_per_km`、`avg_heart_rate`、`rpe`。当天支持多堂，小程序明确显示堂次。未排课、明确休息、有计划且未关联日志、计划外活动分别处理。
- [已实现] 执行状态为 `not_started / completed_high / completed_normal / completed_adjusted / missed / rest / rest_or_cancelled / skipped / unknown`。Dashboard 汇总有计划/实际公里、`completion_rate`、训练/完成/缺课数、平均 RPE、最大疼痛及类型分布。
- [已实现] Garmin 作业状态包括 `queued / running / succeeded / partially_succeeded / failed / cancelled`。智能同步状态包括 `DISABLED / NOT_CONNECTED / AUTO_SYNC_DISABLED / RECOVERY_SYNC_DISABLED / REAUTH_REQUIRED / BACKOFF / QUEUED / RUNNING / WAITING_FOR_OTHER_SCOPE / CHECK_UNAVAILABLE`，空闲时 `sync_status=IDLE`。另有独立 `data_freshness=FRESH/STALE/UNKNOWN`，按活动和恢复分别给出。服务用最近 15 分钟成功拉取判定新鲜度。异常或延迟可展示上次成功/尝试、下次重试、`error_category`、作业执行计数、待确认数量和部分提交状态。Web 提示排队、重新认证、限流等待、重试或处理待确认活动。成功拉取时间只证明完成一次拉取。
- 来源为 `server/schemas/{simplified_workflow,dashboard,workout_log,smart_sync}.py`、`server/services/garmin_smart_sync_service.py`、`web/src/utils/coreExperience.ts`。

### 2.2 训练计划与日历

| 层级 | 真实字段与约束 |
|---|---|
| Cycle [已实现] | `id, name, goal, start_date, end_date, target_race_name, target_race_date, target_result, description, status`，另有实际起止、激活/结束时间和接替周期。展示生命周期 `draft / upcoming / active / ending_soon / completed / cancelled`。 |
| Phase / Week [已实现] | 正式课表归 `cycle_id + block_id`。ORM 用 `TrainingBlock`；`block_type=week/transition/special`，另有 `block_name, week_index, sort_order, phase_name, start_date, end_date, date_range_text, target_text, target_distance_min_km, target_distance_max_km, planned_distance_km, focus, archived`。批量管理契约另有 Phase 操作。独立 Phase 和 Week 两层 ORM 实体未在仓库中找到。 |
| 每日课表 [已实现] | `workout_date, session_index, planned_content, focus_note, target_pace_text, planned_distance_km, main_type_raw, main_type_normalized, sort_order, is_locked, lock_reason, plan_version, lifecycle_status`。读取可带 `structured_workout, workout_schema_version`。常规 `PlannedWorkoutCreate/Update` 与专用结构化写入契约各有自己的字段。 |

- [已实现] `WorkoutSpecification` 有 `name, description, sport_type=RUNNING, workout_version, estimated_distance_m, estimated_duration_s, steps`。步骤类型 `WARMUP / RUN / RECOVERY / REST / COOLDOWN`，`end` 为 `DISTANCE{meters} / TIME{seconds} / LAP_BUTTON`。`target` 为 `OPEN / PACE_RANGE{fastest_seconds_per_km,slowest_seconds_per_km} / HEART_RATE_RANGE{min_bpm,max_bpm}`，配速数值越小越快。可选 `intensity_zone`。`REPEAT{iterations,steps}` 允许 2–50 次、1–32 个子步骤，无嵌套。顶层 1–64 项，展开最多 500 步。末次也执行组内恢复。预览区分 `EXACT / ESTIMATED / UNKNOWN`，计时恢复距离缺失可保留未知。
- [已实现] 训练类型 `easy, easy_with_speed, interval_speed, tempo, recovery, long_run, rest, mixed, unknown`。配速区 `REC/E/M/T1/T2/I/R` 基于 VDOT 模型的 vVO₂max 速度比例，依次为 58–63%、63–72%、76–82%、83–86%、86–89%、95–100%、103–108%。心率目标可录 BPM 区间，统一心率 Z1–Z5 模型未在仓库中找到。Web 有类型色和图表配色映射，例如 `tempo=#f59e0b`、`interval_speed=#e11d48`。统一跨端 REC–R 色彩规范未在仓库中找到。
- [已实现] 个人模板 `template_id, revision, archived, name, training_type, scope, purpose, tags, specification`，`scope=FULL_WORKOUT / MAIN_SET_ONLY`，后者禁止热身和冷身。后端支持创建、更新、归档、按日期及堂次排入日历。[开发中] Web 日历面板支持分页、归档筛选、查看详情和 JSON。可视化拖拽/逐步骤模板编辑和从该面板排课未在仓库中找到。日常课表有文本与类型等字段编辑，结构化课表可通过专用写入通道提交。
- 来源为 `server/schemas/{training_cycle,training_block,planned_workout,workout_library,plan_changes}.py`、`server/domain/structured_workout.py`、`web/src/components/WorkoutLibraryPanel.vue`、`web/src/utils/trainingTypeStyle.ts`。

### 2.3 运动数据与训练分析

- [已实现] 日志含实际距离 km，实际/移动/经过时间 s，均配 s/km，平均/最大心率 bpm，步频 spm，爬升 m，热量 kcal、RPE、疼痛以及 `i/t1/t2/m/r_effective_km`。设备详情还有速度 m/s、下降 m、暂停总时长、步幅 m、垂直振幅 cm、垂直比 %、触地 ms。`McpSegment` 提供 `index, role, quality, activity_ref, start_time, start_offset_seconds, distance_m, duration_seconds, timer_time_seconds, moving_time_seconds, average_pace_seconds_per_km, average_heart_rate_bpm, max_heart_rate_bpm, average_cadence_spm, elevation_gain_m, lap_type`。分段无独立 RPE/sRPE 字段。
- [已实现] `segments` 是原始存储行，可能有重叠分类汇总。`normalized_segments` 每个活动最多回传 100 行，结合 `segment_validation.detail_status=UNAVAILABLE/SUMMARY_ONLY/PARTIAL/COMPLETE/CONFLICTED`，以及距离/时间一致性、截断和重叠提示。多活动日志可要求选择 `activity_ref`，按选中设备活动展示分段。设备活动自评 `rpe` 与日志级 session RPE 保持来源区分。
- [已实现] `srpe_load_au` 为符合条件的已完成日志时长（分钟）× session RPE，缺必要输入可为 null。每日同时有公里、时长、高/中/低强度公里和关键课次数。滚动 7 天/截至同一评估日的滚动 28 天口径提供 `rolling_7d_distance_km, rolling_7d_duration_minutes, rolling_7d_srpe_load_au, rolling_7d_high_intensity_distance_km, baseline_28d_weekly_distance_km, baseline_28d_weekly_srpe_load_au, recent_to_baseline_load_ratio, load_change_percentage, distance_change_percentage, srpe_coverage_ratio, recovery_checkin_coverage_ratio`。28 天窗口包含近 7 天，周基线为 28 天总量 ÷ 4，负荷比是近 7 天 sRPE 与周基线的比值。Garmin 单活动设备负荷有 `exercise_load`（`device_score`）、`aerobic_effect`、`anaerobic_effect`（0–5）。[开发中] `NativeDailyLoadSnapshot` 定义急性/慢性负荷、比例、最优上下限、低/高有氧及无氧，活动适配器未填充该日快照。产品计算中的独立 TRIMP、CTL/ATL/TSB 或名为 ACWR 的正式指标未在仓库中找到。
- [已实现] 恢复含 `hrv_value, hrv_metric, hrv_source`，MCP 在单位明确时给 `hrv_unit`；`resting_heart_rate_bpm, resting_heart_rate_source`；`sleep_duration_minutes, sleep_quality`（主观 1–5）、`sleep_source, sleep_score`（可空的设备评分）。另有疲劳、酸痛、压力、情绪、腿感（1–5）、疼痛（0–10）、平均/最大设备压力、Body Battery 起止高低、呼吸率和血氧。恢复准备度用 `status=insufficient_data/normal/watch/reduce_load`、`data_quality=low/medium/high`，并有信号、理由、建议和缺项。深睡/浅睡/REM 分钟及综合准备度数值评分未在仓库中找到。
- [已实现] 周复盘有独立 Web 页面和小程序分包页，也能从 Gilo 进行上下文复盘或打开方案。周复盘契约含周起止和是否结束、计划/实际公里、完成率、计划/完成天数、完成分级/漏跑/休息、类型分布、关键课、长跑、逐日训练、RPE/疼痛、近 7/28 天跑量、sRPE 与恢复覆盖和缺项。AI 板块为总结、做得好的地方、关注点、训练状态及解释、下周策略、调整和风险。自适应页还呈现执行摘要、知识依据、限制与待确认对照。
- 来源为 `server/mcp/{facts_v2,segment_schema}.py`、`server/schemas/{training_readiness,recovery_checkin,weekly_review,native_training_load}.py`、`server/services/training_load_service.py`。

### 2.4 Gilo 智能教练

- [已实现] `AgentResponse` 有 `request_id, status, intent, answer, summary, risk_level, tool_calls, warnings, limitations, knowledge_references, trace_id, today_recommendation`。Web 消息的 `training_fact_context` 提供日期范围、截至时间、数据来源、缺口和问题。`presentation.blocks[]` 的 `source_kind=training_record/deterministic/knowledge/coach_judgment/proposal` 区分记录、计算、知识、教练判断及提案，并带 `evidence_ref`、`source_label`。`knowledge_references` 带文档、章节、源标识/标题、知识版本、证据层级、摘录及限制。教练建议也可在正文或 `today_recommendation` 展示。来源分类仅对有结构来源的展示块适用。
- [已实现] Web 上下文 `topic=today/recent/week/plan` 对应解释指定日训练、分析近 7 天、复盘指定周、讨论有效计划，支持可选 `date`。还有通过 `proposal_id` 解释待确认方案，以及回答内最多三条建议追问。`open_adaptive_proposal` 在 Web 和小程序导航到相应复盘页面。
- [已实现] **自适应周复盘提案** `PlanAdjustmentProposal` 包含 `proposal_id, week_start, week_end, status, reason_codes, changes, warnings, limitations, created_at, expires_at`，内部 `user_id` 不序列化。每条 `date, plan_id, base_plan_version, action, before, after, reason, rule_evidence`，前后各用 `content, distance_km, main_type, target_pace_text, structured_workout`。同一提案最多 20 条，每个计划 ID 仅一次，日期要在提案窗口内。操作 `keep/reduce/replace/rest`，针对已有课表。`DRAFT/PENDING_APPROVAL/APPROVED/REJECTED/APPLIED/FAILED` 为契约状态。审批前看前后值，应用校验版本及可写性，过期和冲突作为校验结果处理。旧版周复盘 `PlanAdjustmentDraft` 可勾选条目、编辑建议后应用或拒绝。
- [已实现] **Gilo 计划动作与 MCP 课表写入** 共用 `SingleWorkoutOperation`，只有 `CREATE/UPDATE`。字段 `operation, date, session_index, workout_id, expected_version, title, training_type, distance_km, pace_text, structured_workout, training_purpose, execution_notes, fallback_plan, planned_duration_minutes`。更新须 ID 和预期版本。MCP 该契约每批 1–14 条。Gilo 面板的审批授权上限为 1–7 条，可跨授权日期，直接模式限 1 条。Gilo 作用域含活跃周期、截止日、允许新建/更新及授权到期，授权有效期为 7 天。
- [已实现] 写入提案回执 `proposal_ref, content_hash, state, expires_at, preview, result`。预览含前值、拟写入值和影响摘要。`PENDING → APPROVED → APPLIED`，也有 `REJECTED/EXPIRED/CONFLICT`。Gilo 确认入口为 `/api/coach/plan-actions/{proposal_ref}/confirm`，预览与确认受内容版本及授权校验。常规审批提案有效期 24 小时，Gilo 直接模式预览有效期 15 分钟。单课表契约的 `DELETE` 未在仓库中找到。独立的计划管理批量契约 `PlanChanges` 最多 180 条，支持周期创建/缩放、阶段创建/更新/归档、模板创建/更新/排程、课表创建/更新/移动/取消。`CANCEL_WORKOUT` 是取消操作。
- 来源为 `server/agent/schemas.py`、`server/schemas/coach_presentation.py`、`web/src/types/coachAgent.ts`、`planner_core/adaptive_plan/schemas.py`、`server/schemas/{training_plan_write,plan_changes}.py`、`server/services/{gilo_automation,training_plan_write_service}.py`、`server/api/routes/{coach,weekly_reviews}.py`。

### 2.5 跑者档案

| 内容 | 字段与覆盖 |
|---|---|
| 基础账户 [已实现] | `username, email, nickname, avatar_url, role, status, ui_mode, last_login_at`。年龄和性别在 VDOT 年龄分级输入中使用。统一账户生日、身高等跑者体征表单未在仓库中找到。 |
| PB 与能力 [已实现] | AI 草稿输入接收 `recent_pb_distance, recent_pb_result`。配速档案保存 `name, race_distance, race_result_seconds, vdot, algorithm_version, zones`。能力推断区分赛事候选 `best_stored_race_candidate` 和 `verified_pb`，当前实现后者置空。独立已验证 PB 台账未在仓库中找到。 |
| 训练目标 [已实现] | 周期为 `target_race_name, target_race_date, target_result, goal`。AI 草稿还用 `target_distance, training_goal_type, goal_description`、当前及 4 周平均跑量、每周可训天数、每日可用分钟、可否双跑、固定休息日和长跑偏好。 |
| 教练偏好与长期记忆 [已实现] | `preferred_training_systems, intensity_conservatism, key_workout_habit, rest_day_strategy, disabled_workout_types, double_run_policy, long_run_strategy, injury_risk_policy, additional_notes`。记忆条目 `kind, value, status, source_type, source_ref, valid_until, version, updated_at`，覆盖休息日、关键课日、晨跑/晚跑、训练形式、回答详细度和目标上下文，可启用、确认、拒绝或删除。 |
| Garmin [已实现] | 登录连接、MFA、断开或重认证，显示掩码账号和同步状态。支持自动导入、自动同步、同步间隔 30–1440 分钟、恢复同步开关、手动同步和待处理活动匹配。COROS 账号设置与授权页未在仓库中找到。 |

来源为 `planner_core/database/models.py`、`server/schemas/{ai_plan,ai_coach_preference,pace_calculator,garmin_sync,smart_sync}.py`、`server/api/routes/runner_memory.py`、`server/services/runner_ability_assessment.py`。

### 2.6 训练工具

| 工具 | 输入 → 输出 |
|---|---|
| VDOT、年龄分级、强度参考 [已实现] | `race_distance=1500m/3000m/5000m/10000m/half_marathon/marathon`，`race_result` 用秒或时分秒字符串，年龄与 `male/female/unknown` 可选。输出 `vdot, race_result_seconds, zones, age_reference, age_grading`。分区有代码、名称、快/慢秒每公里、显示配速和说明。年龄分级返回标准秒数、年龄校正秒数、百分比及等级。 |
| 配速档案与规则 [已实现] | 用名称和比赛成绩保存档案，确认后应用到配速规则，返回 `updated_count`。训练类型与配速范围可单独维护。 |
| 配速/距离/完赛时间换算 [已实现] | 小程序以距离 km、总时间 s、配速 s/km、400 米圈速 s 为输入，支持距离＋时间求配速、距离＋配速求时间、时间＋配速求距离、距离＋圈速求配速及时间，返回 `km, time, pace, lap`。独立跨赛事距离等效成绩预测器、逐段比赛配速策略工具未在仓库中找到。 |
| Agent / MCP 数据工具 [已实现] | `get_today_plan` 读今日计划，`get_recent_training` 读近期训练，`get_runner_state` 读状态，`retrieve_training_knowledge` 按问题检索知识，`get_training_detail` 按记录/活动引用读详情分段，`get_recovery_trend` 读最多 28 天恢复事实并返回数据新鲜度。另有按授权启用的 Garmin 同步及训练管理能力。Agent 工具也按意图和权限调度训练、跑者状态、计划、规则、知识等数据。 |

来源为 `server/schemas/pace_calculator.py`、`server/services/pace_calculator_service.py`、`mobile/domain/pace.ts`、`server/mcp/{server,training_management,intelligence}.py`、`server/agent/tools/`。

## 3. 脱敏业务口径示例

以下片段用于渲染，省略部分 API 必填元数据；多个契约并列时以标签标明来源。

**1. 结构化间歇 · `WorkoutSpecification`**

```json
{"name":"5 × 800 米间歇","sport_type":"RUNNING","workout_version":1,"steps":[
  {"kind":"WARMUP","end":{"kind":"DISTANCE","meters":2000},"intensity_zone":"E"},
  {"kind":"REPEAT","iterations":5,"steps":[
    {"kind":"RUN","end":{"kind":"DISTANCE","meters":800},"target":{"kind":"PACE_RANGE","fastest_seconds_per_km":231,"slowest_seconds_per_km":243},"intensity_zone":"I"},
    {"kind":"RECOVERY","end":{"kind":"TIME","seconds":90},"intensity_zone":"REC"}]},
  {"kind":"COOLDOWN","end":{"kind":"DISTANCE","meters":1500},"intensity_zone":"E"}
]}
```

**2. Gilo 打开的计划方案 · `PlanAdjustmentProposal`**

```json
{"proposal_id":"00000000-0000-4000-8000-000000000041","week_start":"2026-12-28","week_end":"2027-01-03","status":"PENDING_APPROVAL","created_at":"2026-12-25T10:00:00+08:00","expires_at":"2026-12-27T10:00:00+08:00","changes":[
  {"date":"2026-12-30","plan_id":41,"base_plan_version":3,"action":"reduce",
   "before":{"content":"轻松跑 10 公里","distance_km":10,"main_type":"easy","target_pace_text":"5:21–6:06/km"},
   "after":{"content":"轻松跑 7 公里","distance_km":7,"main_type":"easy","target_pace_text":"5:21–6:06/km"},
   "reason":"本周后半段主观疲劳上升，先降低该堂训练总量。",
   "rule_evidence":["恢复打卡显示疲劳上升"]}
]}
```

**3. 负荷与恢复 · 三个契约片段**

- `TrainingLoadSummaryRead`：`assessment_date=2026-12-25`，`rolling_7d_distance_km=42`，`baseline_28d_weekly_distance_km=40`，`rolling_7d_srpe_load_au=780`，`baseline_28d_weekly_srpe_load_au=750`，`recent_to_baseline_load_ratio=1.04`，`srpe_coverage_ratio=0.8`。
- `RecoveryCheckinRead` 两天趋势：`2026-12-24` → `2026-12-25`，`hrv_value=55→49`、`hrv_metric=ms`，`resting_heart_rate_bpm=49→52`，`sleep_duration_minutes=446→392`，`sleep_score=84→73`。
- `TrainingReadinessAssessmentRead`：`status=watch`，`data_quality=medium`。状态值用于独立示例渲染。

**4. 跑者档案 · 三个契约片段**

- `AIPlanGenerateRequest` 的用户自填 PB 为 `recent_pb_distance=5000m`、`recent_pb_result=20:00`。
- `TrainingCycleRead` 的目标为 `target_race_name=示例春季半程马拉松`、`target_race_date=2027-04-11`、`target_result=1:34:00`。
- `PaceProfileDetail` 为 `race_distance=5000m`、`race_result_seconds=1200`、`vdot=49.8`、`algorithm_version=approx_vdot_v1`。按仓库公式算出的 `pace_min_seconds_per_km–pace_max_seconds_per_km` 依次为 REC 366–398、E 321–366、M 282–304、T1 268–278、T2 259–268、I 231–243、R 214–224。

## 4. 前端与微信小程序落地约束

- [已实现] Web 为 Vue 3、TypeScript、Vite、Vue Router、Axios、Element Plus 与 ECharts。共享 `tokens.css`、`global.css` 和 `mobile-experience.css`，通过 CSS 变量、响应式样式与 AppLayout 复用页面。侧栏、抽屉、菜单偏好由 Vue 组件和工具维护。Web 布局已有 `backdrop-filter: blur(8px)` 用例。
- [已实现] 移动端为 HBuilderX 5.34 的 uni-app x Vapor 工程，`.uvue` 页面、Vue 响应式代码、`uni.*` 跨平台接口、`--tone-*` 主题变量与自有组件。微信图表有 `gait-bar-chart` 原生 WXML/WXSS 组件和 ECharts/zrender 引擎，另有 `SeriesBars`、`SeriesTrend`、`TrainingTypeDonut`、`NativeLoadPanel` 等封装。`manifest.json` 有微信配置，也有 Android/iOS 配置项。平台配置本身不证明对应客户端已发布。
- [已实现] `PageHeader.uvue` 在 `MP-WEIXIN` 分支读 `uni.getMenuButtonBoundingClientRect()`，结合状态栏、安全区和窗口宽度。胶囊有效时，顶部取安全区/胶囊较大值，最小高度取 `menu.bottom+4`，右避让取 `windowWidth-menu.left+8`。胶囊不可用时采用安全区回退。今日、训练、Gilo、工具及我的配置自定义顶栏，其余按页面配置走系统导航。
- [已实现] 训练页使用纵向 `scroll-view` 和触摸事件处理 Tab 切换。Gilo 对话用纵向 `scroll-view` 及 `scroll-into-view` 定位。共享 `StatePanel`、`RunnerForm`、`ClockWheel` 等处理状态与表单。小程序统一弹窗组件、`backdrop-filter` 性能测试和通用毛玻璃封装未在仓库中找到。无法从静态代码给出真机帧率或机型兼容结论。
- 来源为 `web/package.json`、`web/src/styles/`、`mobile/{package.json,pages.json,manifest.json}`、`mobile/components/common/PageHeader.uvue`、`mobile/components/charts/`、`mobile/wxcomponents/gait-bar-chart/`。
