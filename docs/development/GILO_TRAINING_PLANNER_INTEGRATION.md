# Gilo × Training Planner 集成审查

## Decision Brief

**建议批准第一阶段：让 Gilo 经服务端规划入口调用现有 AI Plan 异步任务，生成训练中心可打开的共享草稿。** 继续使用现有生成器、草稿表和处方校验。局部编辑和正式计划应用分别验收，正式写入始终由可信界面上的用户确认触发。第一阶段可以先复用训练中心的现有预览、保存与启用入口。

**根因已在当前源码和隔离调用中复现。** 原句被 `今天` 路由为 `TODAY_RECOMMENDATION`。赛事日期同时可解析，但只进入 `RACE` 讨论状态。即使强制路由到现有的 `PLAN_ADJUSTMENT_ANALYSIS`，该分支也只执行事实读取及答复，没有到 AI Plan 提交、生成或持久化的路径。因此需要同时补齐请求范围识别和规划服务入口。现有只读工具与审批保护是应保留的边界。维护者所见回复的具体措辞、上下文、线上版本和模型分支仍未核实。

**决策范围。** 本文承接 [原架构审查](AI_PLAN_CURRENT_ARCHITECTURE.md)、[质量审查](AI_PLAN_QUALITY_AUDIT.md)、[评测基线](AI_PLAN_EVALUATION_BASELINE.md) 和 [AI Plan v2 方案](AI_PLAN_V2_PROPOSAL.md)。原报告取 `2cb80bd`。本次后端取 `master@5d2ce3262ce9`，含异步租约恢复、两阶段生成、结构化处方归一及确定性编译等后续变更。前端分别核对已提交的 `apps/web` 与在途的根 `web`、`mobile`，客户端生产构建归属待确认。

## 1. 真实请求的调用链

维护者提供的回归输入为“帮我制定一下冬训计划，比赛日期2月28日，目标半马1小时10分59秒以内，从今天开始训练。”下文用固定时钟和合成跑者重放该输入。公开评测集应改用语义等价的合成请求。

| 步骤 | 当前行为与源码 |
| --- | --- |
| 普通聊天发送 | 三套客户端的聊天发送走 conversation stream 或 messages，配合 turn status；同期存在的 automation 面板/页调用另一组 `/plan-actions/*`，不在普通聊天的发送链上。 [已提交 Web](../../apps/web/src/views/CoachAgentView.vue) · [根 Web](../../web/src/pages/coach/index.vue) · [Mobile](../../mobile/src/pages/coach/index.vue) · [对话 HTTP/SSE](../../server/api/routes/coach.py#L206) |
| 持久化 & 讨论状态 | `_reserve_turn` 校验会话归属、保留用户与助手消息、生成租约，并以服务端历史及 `resolve_decision` 构建 `StoredCoachQueryRequest`。首轮解析出 `RACE` revision 1，pending 只有半马距离与比赛日，无目标时间、开始日或 job/draft 引用。该首轮状态没有覆盖分类结果。 [对话保留](../../server/services/coach_conversation_service.py#L834) · [赛事状态](../../server/domain/decision_context.py#L177) · [查询路由](../../server/services/coach_agent_query_service.py#L216) |
| 意图与策略 | `CoachTaskClassifier` 的分析、读取和日推荐均以规则和部分历史判定。原句的 `今天` 命中第 97 行，先于计划调整分析分支。该分支要求分析动作、计划范围和个人语境，语义是讨论调整。原句的 `resolve_analysis_task` 与 `coaching_task` 均为空。现有 enum 和查询 allowlist 无全周期创建/修改草稿意图。普通知识咨询可落到 `GENERAL_TRAINING_QUESTION`。 [分类器](../../server/agent/coach_task_classifier.py#L53) · [意图枚举](../../server/agent/enums.py#L6) · [分析任务](../../server/agent/coach_analysis_task.py#L93) · [策略](../../server/agent/coaching_task_policy.py#L20) |
| 工具、模型、回复 | `CoachAgentQueryService` 接管配额和 Gateway；`GaitLogicCoachAgent` 预载事实、按 intent 暴露工具、校验回答，必要时降级。模型返回的是文本、风险/证据、当日建议等聊天结构。factory 的 planning 工具提供当日课、当前周期、短期正式课表读取。Registry 校验 schema、允许意图、预算，拒绝非只读或需确认的工具执行。Prompt 也只允许读取和讨论。 [查询实现](../../server/services/coach_agent_query_service.py#L298) · [Orchestrator](../../server/agent/orchestrator.py#L853) · [工具工厂](../../server/agent/tools/factory.py#L46) · [Registry](../../server/agent/registry.py#L155) · [Prompt](../../server/agent/prompts.py#L150) |
| 草稿和审批分支 | `/api/ai-plan/jobs` 由训练中心单独调用。普通聊天没有引用 admission、worker 或 `save_draft`。对话可附已有 `TrainingAdjustmentDraft` 的卡片，前提是本人、待确认且匹配引用。独立 Gilo 动作解析器要求日期和单课操作，原句返回 `GILO_COMMAND_NEEDS_EXACT_TARGET`；打开 Gilo plan-actions 开关也不会把聊天接到规划服务。 [AI Plan 路由](../../server/api/routes/ai_plan.py#L65) · [既有提案卡片](../../server/services/coach_presentation.py#L293) · [Gilo 动作入口](../../server/api/routes/coach.py#L65) · [独立解析器](../../server/services/gilo_automation.py#L52) |

固定 `Asia/Shanghai` 2026-12-30 / 2027-02-27，现有赛事解析都得到 2027-02-28；固定 2027-03-01 得到 2028-02-28。三组均路由为日推荐，日期跨年计算在此例能工作。2026-12-30 的正常分支注入合成 Gateway 后返回 `SUCCEEDED`，一次模型调用、五项服务端事实读取、零计划操作。强制改路由的反事实分支进入 `PLAN_ADJUSTMENT_ANALYSIS`，只暴露读取工具；其中 plan window 返回 `INVALID_ARGUMENTS`，合成回答缺工具失败说明后降级。该读工具的输入上限为起止相差 42 天，无法作为此冬训窗口的读取契约。两个分支的 `submit_ai_plan_job`、`generate_ai_plan`、`save_draft` 监视计数均为 0。错误提示或更强的 Prompt 可以改变措辞，业务草稿仍需要独立的服务调用。 [赛事日期解析](../../server/agent/training_date_range.py#L73) · [窗口 Schema](../../server/agent/tools/schemas.py#L220) · [窗口工具](../../server/agent/tools/planning_tools.py#L215)

## 2. 可复用组件及实际边界

| 组件 | 可复用内容与需要补齐的边界 |
| --- | --- |
| AI Plan API / Job / Draft | `AIPlanGenerateRequest`、context/assess、同步 generate、异步 jobs/latest/detail、草稿详情及应用/拒绝。job/draft 按用户查询；账户锁串行 admission，同指纹在运行任务复用；24h 缓存限成功且待确认草稿，原报告中的已应用/已拒绝缓存问题在当前基线已收紧。worker 占租、启动/周期扫描恢复、有限重领、提交前校验 token/期限；快照复用提交时事实/偏好。提供进度、失败后安全重试，当前无计划 job 取消接口或按会话找 job 的持久关联。 [契约](../../server/schemas/ai_plan.py#L15) · [缓存](../../server/services/ai_plan_service.py#L176) · [占租与恢复](../../server/services/ai_plan_service.py#L1888) · [提交](../../server/services/ai_plan_service.py#L2110) |
| Gilo 会话与长任务 | owner + conversation + client_turn_id、同 turn 重放、同会话在途冲突、租约隔离、状态读回、取消、失效收敛，SSE 断连时服务器可继续。刷新可找回该轮，失败可重新发同 turn；服务重启没有聊天 Provider 任务续跑保障。用户另发同内容会产生新 turn。取消聊天只隔离迟到答复，目前没有关联 Planner job 或对其取消。 [SSE](../../server/services/coach_sse.py) · [取消](../../server/services/coach_conversation_service.py#L183) · [保留与防重](../../server/services/coach_conversation_service.py#L834) · [租约失效](../../server/services/coach_conversation_service.py#L1114) |
| Model Gateway / Context | Gilo 的 `AgentLLMGateway`、capability、model profiles、上下文预算/摘要用于对话；AI Plan 通过独立 `call_ai_model`、管理员有效设置和 plan profile 处理较大结构化输出。共享 Profile、Provider 异常治理与 `StructuredTaskProvider` 的 typed schema、预算和传输能力可逐步对齐。规划约束继续用领域 DTO，聊天摘要只作语义线索。 [聊天 Gateway](../../server/agent/gateway.py) · [模型契约](../../server/agent/model_contract.py) · [Profiles](../../server/model_tasks.py) · [规划调用](../../server/services/ai_plan_service.py#L214) · [结构化 Provider](../../server/structured_task_provider.py#L59) |
| Runner Planning Context | `build_plan_context` 汇总近期实际跑量、训练频率/长跑、当前周期、数据缺口及恢复；复用实际训练事实、跑力/VDOT、配速档案及 AI Coach Preference。Gilo 可通过工具与按 owner 加载的上下文取得部分相同数据。可选启用的 Runner Memory 只读已确认且仍有效的相关条目，按有效期和最新纠正过滤；生成前固定相关来源版本。 [Planner Context](../../server/services/ai_plan_context_service.py#L134) · [Gilo Context](../../server/agent/training_context_builder.py#L172) · [Memory 读取](../../server/services/runner_memory.py#L193) |
| RAG 2.0 / Training Science | 现有 Planner 已用 `corpus-v2` 构建受控通用词、hybrid retrieval、证据卡、适用性、冲突与限制；Gilo 使用知识工具及受控主题。可扩展受控任务、阶段和水平过滤，回传印证了哪些设计决定。现有查询主要按距离、目标、训练体系及新手补词；上下文含少量恢复风险标志，检索出引用不能证明阶段建议质量。 [Planner RAG](../../server/services/ai_plan_knowledge_service.py#L33) · [Gilo 知识工具](../../server/agent/tools/knowledge_tools.py) · [证据引擎](../../server/services/evidence_engine.py) · [训练策略](../../server/domain/training_science_policy.py) |
| 生成、校验、草稿应用 | 可复用周期大纲→分周批次→合并及全局校验、处方意图编译、JSON/日期/负荷结构校验、风险提示和 apply 时规则复评。现有应用锁账户及草稿，已接受/拒绝不能再次应用，重放会被拒绝；核对 job output 与草稿，启用时保护活动及日期重叠的已完成周期。它创建新周期，可仅保存；无草稿 Patch、持久草稿 revision 或绑定这版预览的审批票据。 [并行生成](../../server/services/ai_plan_service.py#L1285) · [全局约束](../../server/services/ai_plan_constraints.py) · [应用事务](../../server/services/ai_plan_service.py#L2228) |
| MCP / Gilo plan-actions / Adaptive | MCP 小批单课提案最多 14 项、7 日，审批绑定 content hash、24h 过期、owner、正式课版本、计划窗口与日志保护；批准与 apply 可分离，结果可回读。现有可选 ChangeSet 支持周期、阶段、训练课、模板及 MOVE/CANCEL，缺省 110 项/98 日，包含版本与原子处理，不能激活周期。Gilo 现有独立 actions 可预览、批准执行或在单独授权内直接执行部分简单操作；本集成无需继承 direct 权限。Weekly Review 的 Adaptive HITL 验证快照/版本，可借鉴其保护，保留该业务对象。 [MCP 单课](../../server/mcp/training_plan.py#L19) · [ChangeSet](../../server/services/plan_changes_service.py#L423) · [提案审批和执行](../../server/services/training_plan_write_service.py#L523) · [Adaptive 审批](../../server/services/adaptive_plan_approval_service.py#L179) |

REST 以依赖注入的 `get_current_user` 决定归属；MCP 通过单独 OAuth grants/scopes、功能开关和本地策略决策；Gilo 受 Coach 开关、配额及敏感输入治理，Runner Memory 另有开关/用户选择；Gilo automation 和 MCP 的 write/direct/management/changeset 也分别有开关。发布前要回归关闭、开启、授权撤销、已有用户和没有数据的用户。现有私有工作区源码不等同于公开连接器的工具目录。 [REST 鉴权](../../server/api/deps.py#L25) · [开关](../../planner_core/config.py#L69) · [Gilo 校验](../../server/services/coach_agent_query_service.py#L188) · [MCP 注册](../../server/mcp/server.py#L222) · [OAuth consent](../../server/api/routes/mcp_oauth.py#L60)

## 3. 统一领域服务与需求解析

```text
Web / Mobile 表单 ──────────────────────────┐
Gilo 对话 → 意图 → 需求解析 / 必要澄清 ────┼→ Training Planner
MCP 可选结构化入口（独立授权）─────────────┘    → 事实 / 约束快照 → 受控知识检索
                                                → 策略 / 阶段 / 周预算 → 日课处方
                                                → 确定性校验 → 共享草稿 / 可读进度
          局部修改 → Patch → 重新校验 → 草稿新版本
          可信界面确认 → 应用服务 / 提案审批 → 正式计划 → 日历回读
```

先在现有 AI Plan service 上提供明确的领域接口：`resolve / assess / submit / status / get_draft`，后续加 `cancel / revise / preview_apply / approve`。Web/Mobile 表单输入直接进入同一结构化契约。LLM 只能提取候选需填写字段、比较策略选择或建议受限 Patch。服务端负责识别明确的创建请求与咨询、日期范围、执行权限、持久化、校验及可写范围。短期内复用 DB job、现有后台执行器及恢复扫描，保持单一草稿存储。无需额外 Agent、消息队列、数据库或图编排。

| 字段组 | 建议解析和归并 |
| --- | --- |
| 目标与日期 | `goal_type, distance, race_date, target_seconds, comparator, start_date, timezone, date_anchor`。用户的明确指定优先；服务端用可信账户/客户端时区及收到请求的瞬间锁定本地日，缺失使用产品时区并展示；重试复用原锚点。无年份的月日取第一个与起点一致的未来赛事，展示补全年份；显式过期日期、起止矛盾、闰日或多场同候选无法消歧时只问一次。固定时钟下，本例规范值为 2026-12-30 起、2027-02-28 比赛、半马、目标 4,259 秒以内，共 61 个自然日，9 个从起点算的计划周（末周 5 天）。约 3:22/km 只表示目标，阈值强度取当前能力证据。 |
| 能力与训练基础 | 区分官方/同步/用户自报成绩与训练事实，记录时间窗口、来源及新鲜度。读近期周量、完成频率、最长跑、质量课剂量和历史可持续周量；能力优先使用有效配速档案及可比近期比赛/测试。缺能力可用相对强度并标明局限；对激进目标且缺参考能力、关键可用时间限制未知等会实质改变策略的情况追问。 |
| 日程与偏好 | 工作日/周末分钟上限、可训练天数、固定休息、长跑日、禁用或偏好课型、训练哲学、是否允许两练、稳健/均衡/竞技。区分 must/prefer，用户未明确时复用有效档案或记忆，再使用可见默认（如缺省不双跑）；历史频率只作为可用时间的参考。其他自然语言约束提取受限类型，未映射的硬约束留待用户澄清，不静默丢弃。 |
| 字段证据与更正 | 对每字段保存 `value/source/as_of/confidence/required` 和必要的引用，来源至少有 `OBSERVED`、`USER_EXPLICIT`、`CONFIRMED_MEMORY`、`DEFAULT`、`MODEL_INFERRED`。本轮新指令可覆盖偏好而不改写训练事实或账号长期偏好；冲突的硬限制需确认。模型推断默认候选；既有正式周期与本轮新赛期分别展示，改赛期不自动改正式周期。 |

对“帮我制定”类完整且明确的行动请求可直接排队生成草稿并回显假设。问“冬训怎么安排”“帮我看看现有冬训合理吗”保留咨询分支；“改一下”需要明确归属、草稿或正式目标和作用范围。同会话绑定当前草稿/版本，多个候选时给选择，不拿最近一条聊天中的数字当资源 ID。时间模型的回归含 UTC 跨午夜、年末跨年、赛事当天、短备赛、超出现有 16 周能力、周一自然周与计划相对周的显示及 DST；长周期先给选定窗口或确认规划范围。

RAG 外部检索只接收枚举生成的通用查询和经批准的非识别上下文，隔离伤病备注、目标描述、用户标识、原始对话和训练数据。默认用本地允许的粗粒度标签处理上下文匹配。应用到生成策略时附决策→卡片 ID/版本→适用条件/争议→采用/偏离理由，检索不可用仍标记缺失并采用既有保守降级；未审核、撤回、无再分发授权素材不得进入运行时验证检索，`corpus-v1` 冻结。 [安全查询已有实现](../../server/services/ai_plan_knowledge_service.py#L33) · [RAG 准入](../../server/knowledge_retrieval/admission.py)

## 4. Tool、状态与写入边界

| 对外动作 | 建议权限与语义 |
| --- | --- |
| `get_planning_requirements / get_plan_job / get_plan_draft` | 只读 owner 资源，最新版本或指定版本；没有授权与不存在使用一致的不可访问结果。需要模型读取时仅给符合意图的最小投影，Registry 保留现有读工具规则。 |
| `submit_plan_draft / revise_plan_draft / cancel_plan_job` | 鉴权后的服务端工作流命令，允许保存/修改本人私人草稿、取消本人任务。首阶段不放入模型可自由调用的 Registry；若以后对 MCP 开放，另设 draft scope、开关、限额与 allowlist，默认关闭。DTO 禁止 `user_id`、审批字段和任意资源 URL；只接受服务端解析后的允许操作、资源版本和客户端操作标识。 |
| `preview_apply / propose_plan_changes` | 构造带版本、期限和差异的确认材料；可复用现有单课提案或 ChangeSet 编译与业务保护。创建整周期批准流程复用 draft apply 的持久化及校验经验，单独绑定预览版本。模型可以建议差异，提案由服务端创建。 |
| `approve_and_apply` | 只由认证用户在可信界面提交，对话中的“确认”、Prompt、卡片 JSON、MCP draft scope、automation direct grant 均不给此入口授权。已有 MCP `apply_training_plan` 依其合同只接受已在可信界面审批的同一提案；新增规划工具不开放正式写入能力。 |

生成受理后把 `conversation_id + client_turn_id + planning_request_id` 对应 job 持久关联，消息只保留 owner 检索用引用和摘要。考虑会话消息提交与现有 `submit_ai_plan_job` 内部 commit 是两事务：同请求操作键须随 job 在受理事务落库，聊天回写可重复补偿。刷新按原 job ID 查，支持同 owner 在训练中心和 Gilo 回读。同 turn 重发回历史响应；不同 turn 的相同规范需求在短窗口内复用 in-flight 或待确认草稿，显式重生/输入或已引用版本变化才开启新任务。指纹含规范输入、时间锚、相关约束/事实版本及生成配置，排除随时间波动的无关字段。缓存命中不重计生成额度；明确区分聊天额度和计划生成额度，日志统计 Provider 调用成本。

沿用现有 job lease，并为 Planner 明确定义 `PENDING → RUNNING → SUCCEEDED / FAILED / CANCELLED`（具体 enum 与旧客户端映射在实施设计确定）。取消与成功均锁同一 job 并校验 lease/状态；取消赢则晚到结果不能保存草稿或消耗成功额度，成功赢则返回已完成并提供草稿及其拒绝入口。能中止的 Provider 请求尽力中止；取消后外部已发生的费用仍可能结算。已安排、断线、后台重领分别测试。恢复从同一快照和已接受阶段继续，先实现安全重跑，再按实测决定是否保存大纲/批次检查点。

正式应用选择“仅保存新周期”“保存并启用”或“变更现有计划”。预览令牌或 proposal 绑定 owner、草稿 revision、内容摘要、应用模式、目标资源/正式版本、规则版本及期限；应用以服务端签发/保存的预览为准。事务内锁账户、草稿/提案与受影响的正式行，重读归属、日期、状态、日志/设备事实及版本；发生冲突返回刷新差异，不能沿用旧批准。保存正式对象和幂等回执同事务，回复超时先回读，重复点击返回同一结果；当前 AI Plan 重复应用只拒绝，此处回执是增量。保护已完成周期、历史日期、已记录/同步或被保护的训练；有活动周期时保留现状并提供仅保存路径，替换和结束周期沿现有明确操作及授权处理。成功后用正式日历范围回读核对资源 ID、日期、课次及 revision，关联设备下发仍由现有另一步授权负责。 [现有 Calendar API](../../server/api/routes/training_calendar.py#L12)

## 5. 对话式 Patch 与回归矩阵

先定义受控 Patch（`base_draft_revision, scope, operation, workout_key, field_changes`），用草稿内稳定键区分日期与课次，禁止开放 JSON Pointer 写所有字段。锚定计划周并展示具体起止日期。重算周量、分区、配速与结构指标，重查邻日/相邻周、硬约束以及阶段目标。无关课与周期字段应保持语义相等；服务端给出前后差异与连带告警。当前应用会拿原 job 输出与已存课表对比，不能直接覆写现有草稿行；实施阶段为改版保存已校验快照、父版本和版本校验（优先复用现有草稿模型及其关联，持久字段按实际需要评审）。正式课按单课或 ChangeSet 能力决定可表达范围，提案版控独立。

| 回归案例 | 预期决策及验收 |
| --- | --- |
| 冬训半马原句 | 识别全周期创建，自动填可信基础，按上节日期展示；资料足够时受理 job，生成可点击的草稿，正式课表在审批前零变动。日期解析、状态、日历回读都用明确目标。 |
| 周五休息，周日长跑 | 固定周五为 hard，周日按语义作为用户明确安排；展示受影响课次及冲突（如周日比赛或缺时段）。可用于首次要求或草稿局部重排；历史和正式计划需保护。 |
| 短间歇改长距离阈值 | 绑定某堂间歇或请选目标；重编训练处方与剂量，按当前跑力验证，并显示周总量及前后恢复影响。 |
| 按历史重估第二周 | 刷新可比历史证据，保留原计划上下文；比较第二周前后剂量、首周衔接及后续阶段影响。无必要则保留其他周，必要的连带调整单独列为候选。 |
| 只改下一周 | 解析当地下一自然周并显示绝对日期，与计划周范围求交；锁住窗口外课次并校验两端的跨周影响。 |
| 只改某天质量课 | 使用日期与 session index/稳定键，双练无明确编号时澄清。变更前后相等断言覆盖其余课、阶段及周期日期。 |
| 修改赛事日期或目标 | 创建改版预览。小幅目标变化先重估可行性及受影响课；赛期跨阶段、减量或终点变化时重新规划受影响后缀，必要时重做整体大纲并显示范围。 |
| 取消生成中的计划 | 排队、批次进行时、重领和落库竞争各测试一次；以 Planner job 终态为准，页面停止等待与取消后台明确区分。 |
| 重复相同请求 | 覆盖传输重放、同对话新 turn、两端并发同请求、缓存命中、取消后重试与显式重生；断言 job/draft/额度及正式计划计数。 |
| 直接覆盖正式计划 | 无正式变动。展示范围、现有版本、保护项与可确认提案或另存选择；过期、授权撤销或目标被并发修改时拒绝旧预览并回读。 |

## 6. Web、Mobile、MCP 的呈现兼容性

已提交 Web 的 `CoachStructuredResponse` 与迁移中根 Web/Mobile 的同名组件已有结构化事实、警示、证据、追问和提案动作，`presentation` v1 action 面向 `adaptive_proposal` 详情。它们已有聊天流进度与 turn 状态；各自训练中心的 AI Plan 表单有独立预览及生成入口，根 Web/Mobile 走 jobs。没有统一的 Planner 消息卡片。服务端对历史坏/未知 presentation 可回退到正文，新增 Planner 消息应为可渐进读的独立版本化扩展，旧版本仍获得短正文与训练中心入口。跨端共用 Schema 和 shared 协议适配，核对当前构建目标是否实际接同一 shared 实现。 [结构 Schema](../../server/schemas/coach_presentation.py#L63) · [已提交 Web 卡片](../../apps/web/src/components/coach/CoachStructuredResponse.vue) · [根 Web 卡片](../../web/src/components/coach/CoachStructuredResponse.vue) · [Mobile 卡片](../../mobile/src/components/coach/CoachStructuredResponse.vue) · [共享协议](../../packages/shared/src/protocol/gilo/coachPresentation.ts) · [根 Web AI Plan](../../web/src/pages/workspace/ai-plan.vue) · [Mobile AI Plan](../../mobile/src/pages/workspace/ai-plan.vue)

| 卡片 / 消息 | 展示与动作 |
| --- | --- |
| 需求确认 | 日期/时区、目标、训练基础及缺口、固定安排，标识默认和推断；编辑条件、回答仅需澄清的问题。 |
| 生成进度 | 同 job 下按受理、上下文、策略、批次、校验显示真实阶段及已完成量；提供重新连接、取消与失败重试；避免暗示准确预计结束时间。 |
| 周期与阶段 | 周期概览、阶段目标、比赛/减量范围；周量趋势同用完整与不完整周标识，距离未知以范围或缺失显示。 |
| 每周课表 | 默认首周可折叠预览，按需拉周详情，显示目的、配速依据、双练和风险；移动端不依赖图表即可读明细。可打开训练中心使用既有表单及日历。 |
| 风险及知识 | 按硬冲突、待确认风险、建议、已选偏好展示；证据带适用性和限制，检索降级有状态。 |
| 局部修改及确认 | 列目标和前后差异、连带风险，显示基线已变/已过期；用户按钮创建确认凭据，应用后导航到已回读日历。 |

Gilo 提供自然语言入口，训练中心保留结构化输入、详情及编辑，共享同一 draft/version/job。MCP 第一阶段维持现有 schema、scope、Plan/Schedule 查询、提案和审批合同。后续只在接入方支持且获批时增设结构化 draft 工具，避免客户端把“已创建草稿”显示成“已应用”。对两套 Web 和移动小程序分开检查构建、鉴权、断线回连及多端可见性。

## 7. 训练质量、评测及成本

### 保守性判断

AI Plan Prompt 已区分低基础、当前跑力和竞技目标，并写明不机械追固定分布，10%–15% 周量增长和长跑占比是软参考。部分阶段实际更刚性：outline prompt 写每周最多两个高强度日，日课及最终约束层禁止相邻两日高强度，`Mixed` 等粗类型分类可能错估剂量；应用规则另以当前版本的计划 facts 检查周量、恢复和减量。现有最终校验也有训练质量漏检面，结构通过仍可能出现全休、缺失比赛课、阶段衔接弱或高估当前可承受剂量等情况，应用层规则会按当时事实另行评估。现有证据说明策略/校验有可能对竞技跑者过于统一，原案例的“只给建议”主要由入口与能力缺口解释。真实 Provider 输出是否总体保守，需要同条件对照。 [系统与 outline Prompt](../../server/services/ai_plan_prompt.py#L25) · [周大纲限制](../../server/services/ai_plan_prompt.py#L454) · [最终约束](../../server/services/ai_plan_constraints.py#L110) · [应用计划事实](../../server/services/training_facts/plan_facts.py)

- **硬性业务约束**保留日期归属、用户确认的休息/时间/双练条件、处方结构一致性、保护记录、审批及权限。现有产品硬安全线先保留，单列原因与历史误拦截；任何调门槛都需要审批及前后反例。
- **风险提示**按当前能力、近期训练与恢复、质量课剂量、连续刺激和数据置信区分；接近目标时给出风险、降级方案、再评估条件。目标配速不直接转成训练阈值。
- **经验建议**把 10%–15%、80/20、质量课数、长跑占比当有适用范围的启发式，按时间/距离/课次三个口径区分。允许竞技版以更贴合的专项组合替换刺激，结合该跑者已承受的课型、节奏及恢复，避免机械增量。
- **个人偏好**保留稳健/均衡/竞技的策略差异、可训练日、训练哲学及双练授权；允许双练不等于有证据执行双阈值。检索适用性失败时不能用引用数量提升置信度。

### 建议质量评测

1. **确定性门禁。** 固定时区/时钟、合成用户、新旧客户端，对核心原句的等价合成输入及上表 9 个变化做路由、缺字段、草稿持久化、前后 diff 和日历回读断言。增设咨询/赛后复盘/第三方话题/提示注入反例。权限、跨用户、冲突、取消、过期重放、确认前零正式写入要求 100% 通过。
2. **路线对照。** 复用 [原合成基线](AI_PLAN_EVALUATION_BASELINE.md) 的六组跑者，增加快半马竞技、半马初次完赛、低数据、高周量但近期恢复不良、同水平有/无双练及短赛期。相同快照比较 Web 表单 vs Gilo、单调用 vs 大纲批次、无 RAG vs RAG 2.0；模型/索引/提示版本、样本与重复次数冻结。先检查结构、首周与历史偏差、比赛日、周间负荷和硬约束，再盲评周期逻辑、专项性、处方可执行性、目标与当前能力区分、伤风险、恢复与实际证据支持。建议使用逐维 0–2，硬线任何失败先阻断，关键维度双评无 0 才过门；分歧复核，保留代表性反例，禁止用单一证据分数代替来源与适用性。
3. **真实质量门禁。** 合成模型、故障注入及 DB 验证通过后，使用获准 Provider 的合成数据重复测量，再审阅误路由、无谓追问、错误阶段、过度保守/激进与引用错用。以评测分组报告，未取得教练评审及真机验收前不宣称实际训练质量达标。

### 成本、延迟、失败恢复

- 明确信息走本地确定性提取，只为复杂自然语言做一次短结构化调用；能通过现有事实补齐则省去澄清及二次调用；预览/确认/回读不需要模型。已存在的八周以上等长计划通常可能用大纲和批次，实际条件以开关及 batch size 为准；输出预算由 profile 和有效设置决定。并行路线的调用量按 `1 + ceil(周数 / 每批周数) + 修复重试 + 可能全量回退` 统计，另计要求解析和检索。并行降低墙钟时间，也会带来速率压力、重复上下文与失败扇出。
- 落地时量测受理 p95、阶段进度的首事件、成功/失败总墙钟 p50/p95、按阶段输入/缓存/输出 token、重试比例、重复提交的 Provider 数、每次成功成本和取消后的孤儿费用。费额用实际 profile/模型价目乘对应 token；当前没有真实计费/延迟数据。候选门槛为本地/模拟受理 p95 ≤2 秒，首个阶段状态 ≤5 秒，真实生成先按周数建基线再设 SLO，至少受现有 worker lease 与总 deadline 约束。
- 限制每用户/全局并发、输出预算与总调用预算，格式或单批失败尽量局部修复，越界硬失败直接反馈；维护按 request/job 串联的安全阶段计数与分类错误，记录每次 Provider 尝试（当前合并结果的 usage 不宜作为所有失败尝试的成本账）。在途失败保留成功结果的权威 ID，租约过期后可重领但不能让旧 worker 迟到提交。数据库或回读超时先核对最终状态，避免二次写入。

## 8. 实施阶段与验收

| 阶段 | 范围与完成条件 |
| --- | --- |
| 1. 草稿闭环 | 规划意图、需求解析、共享 submit/status/view、持久引用、RAG 安全投影和开关。原案例在合成时钟、完整或缺失事实两组通过，咨询回归通过，跨端同草稿可读，作业可从页面刷新恢复；正式变更仅走既有应用 UI。 |
| 2. 修改与取消 | 支持精确作用域和不可变草稿版本，完成上表局部改动，验证作用域外等价；补取消、幂等、同请求并发/replay、租约与晚到结果 MySQL 回归。Web/Mobile 确认/预览/断线重连覆盖旧消息。 |
| 3. 受控正式应用 | 版本化预览、可信确认、正式写入回执及日历回读；覆盖审批前/后、双设备冲突、日志保护、事务失败回滚及无历史覆盖。复用 MCP/Adaptive 业务保护，MCP 新入口需独立 scope、开关、兼容合同及授权验收。 |
| 4. 质量与逐步启用 | 真实 Provider 合成评测、跑者水平对照和教练盲评，审查可解释风险及模型调用指标；两套 Web 目标和实际移动构建路径明确，灰度、回退及生产验收分别审批。 |

开源可包含通用接口与 Schema、工具权限机制、草稿/审批版本机制、通用校验、合法再分发知识与脱敏合成评测工具；真实训练/健康数据、Runner Memory、实际计划及对话、模型和设备凭据、未授权资料、含私密输入的模型日志与评测日志均留受控环境。公共合成案例替换原句和可关联的时间/成绩组合。观测只输出经允许的阶段、耗时、分组和安全错误码。

## 9. 隔离验证及交付状态

使用当前本机 Forge Stack `0.3.0`（`main@0a334e8`，`v0.3.0-2-g0a334e8`）、Reol Model v0.2 / RES，路径 Explore / Large。 `doctor` 识别唯一主工作区、旧 RAG 任务仍活跃、旧基线 HEAD 漂移、根 Web 版本不一致、旧验证/审查凭证失效。正常 `begin` 被该任务阻塞；保留其任务状态，以当前 Git HEAD 和工作区初始变更为本次审查基线。Forge 的任务阻塞与独立文档交付分别记账。

| 验证 | 实际结果与范围 |
| --- | --- |
| Gilo、Planner、RAG 定向 pytest | **125 通过**。Gilo 分类/查询/registry/factory/规划读取工具/会话/automation，以及 AI Plan 输出验证、质量基线、Prompt 和 RAG 集成。现有部分会话和 automation 单元测试使用独立 SQLite 测试夹具。 |
| 原句 HTTP + MySQL 8.0.46 | 隔离 loopback 临时测试 schema，实际 FastAPI messages 路由、会话服务、分类、QueryService、Registry 和 MySQL，身份、Gateway 和工具事实为合成替身。初次/同 turn 重放/新 turn 同内容/跨用户返回 **200 / 200 / 200 / 404**。同 turn 返回同一 request ID，新 turn 导致第二次 Gateway 调用。最终 **4 条聊天消息，0 job、0 draft、0 cycle、0 workout**；未调用 Planner 写入。此实验走 messages，SSE 共用 send_message 的关系由源码和已有会话断连测试核对。 |
| 现有 AI Plan jobs / personalization MySQL | **60 通过**。在隔离 loopback MySQL 8.0.46 随机测试 schema 跑 `test_ai_plan_async_jobs.py` 和 `test_ai_plan_personalization_mysql.py`，覆盖并发提交及占租、过期接手、旧执行者隔离、快照、校验与应用保护；模型使用合成替身。 |
| MCP 单课与 ChangeSet 现有测试 | 原样 **28 通过、30 跳过、1 失败**。专用 MCP MySQL fixture 要求 loopback 33307，本环境该端口无监听。失败用例的 MCP 写入与 MCP 回读均已断言成功，失败在 Today 读取。fixture 将计划写入时钟固定至 2026-12-02，读取侧用机器日期 2026-12-30，已超过该 fixture 的周期终点 2026-12-27。只给读取侧对齐时钟的隔离反事实复跑 **1 通过**。保留原样失败结果；正式写入阶段的验收应统一生命周期和日历时钟，并用 MCP 专用 MySQL 并发验证。 [用例](../../tests/test_mcp_training_plan_write.py#L182) · [Today 查询](../../server/services/planned_workout_service.py#L149) · [活动周期时钟](../../server/services/training_cycle_lifecycle_service.py#L123) |
| 前端与文档 | 已提交 `apps/web`、根 Web、Mobile 的 `npm run typecheck` 均通过；本文 77 个相对链接及行号锚点通过本地检查。真机、浏览器运行及生产构建未验收。 |

历史线上事件的逐步转录、部署 SHA/开关、实际用户时区与训练上下文、真实 Provider 输出、设备及生产链路仍缺验证。隔离复现确认当前代码为何不能生成草稿，生产回复措辞的成因应由经授权的脱敏 trace 或运行记录补证。

**版本与记录。** Product/FastAPI/MCP Product 和已提交 `apps/web` 为 `0.18.0`，MCP Server `0.18.0-facts-v3.4-quality`，迁移中根 Web 与 Mobile 包为 `0.1.0`。旧 Mobile 环境路径已迁移，Forge 配置仍引用旧路径。本轮为内部审查，无用户可见改动，不升版，不新增 Unreleased 产品记录。开发记录为本文。

**交付状态。** 报告 `IMPLEMENTED / REVIEWED`，隔离证据按本节及调用链限于已执行项目 `VERIFIED`。业务实施 `AWAITING_APPROVAL`；生产事件完整溯源、MCP 专用 MySQL 验证及 Forge 旧任务登记障碍 `BLOCKED`。主工作区 `E:\我的项目\Gaitlogic-planner` 从零 staged、400 unstaged、734 个展开的未跟踪文件到零 staged、400 unstaged、735 个未跟踪文件，新增本文一项。既有前端及文档 WIP 继续保留。无新分支/Worktree，未提交、合并、推送、发布或关闭旧任务；建议独立文档提交信息 `docs(gilo): audit shared training planner integration`。
