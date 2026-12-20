# Gilo Adaptive Coaching & Personal Training Response · Phase 5

> 本文记录阶段开发及隔离验收时的状态。已纳入 v0.17.0，生产启用状态详见 [v0.17.0 发布说明](../release/v0.17.0.md)。

状态：未发布集成候选。已知生产基线 0.16.8 / d603974，开发基线 Phase 4 / 109b25a。用户主动请求、记忆页和周复盘可显式读取 Shadow 观察。系统不启动额外定时评估任务，不自动应用建议，不将观察发送到正常教练决策、计划生成或审批模型。现有 RUNNER_MEMORY_ENABLED 配置与个人记忆授权控制入口，默认未增加生产配置。无数据库迁移。

## 1. 实现核查与数据来源

| 业务事实 | 复用入口 / 字段 |
| --- | --- |
| 正式目标与阶段 | TrainingCycle、TrainingBlock，get_active_cycle |
| 正式计划与版本 | PlannedWorkout、structured_workout、plan_version |
| 实际完成记录 | WorkoutLog、activity_date、实跑距离、时长、完成状态 |
| 设备链接与质量 | ExternalActivity、WorkoutLogExternalActivity、ExternalActivityLap |
| 实际课型 | training_fact_policy.actual_training_type / classification_evidence |
| 主观努力 | 明确用户会话 RPE，log_rpe_metadata；不以上传设备负荷替代 |
| 恢复反馈 | DailyRecoveryCheckin，日期、主观疲劳、睡眠、压力、HRV 来源及口径 |
| 评估与安全 | 已有 Runner Assessment、Gilo Context、风险策略，保留原流程 |
| 原建议与批准记录 | TrainingAdjustmentDraft、AdaptivePlanVersionRecord、规则证据及前后值 |
| 用户纠正 | RunnerMemory 已授权版本化生命周期，专用 RESPONSE_SUPPRESSION |
| 历史观察 | CoachMessage 的既有私有响应元数据，显式请求的历史快照 |

清洗原则：只读当前用户，检查计划及关联设备的归属、状态、数据质量和时间。设备缺少合法关联时不参与，删除、忽略、无效及冲突活动排除。重复记录指纹、多个日志共享同一设备记录时保守排除。只使用有真实记录日期的实际训练，未知课型或只知道计划课型不构造实际课型规律。缺失值保持 null。

当前阶段为活动周期内截至观察日、日期唯一且连续的同名阶段。阶段名称缺失时仅使用当前块。最多回溯 120 天，最多 500 条日志及计划记录、30 次设备赛事、3000 条分段。超过相应边界时避免将截断记录描述为完整样本。不同周期的已明确关联训练不纳入样本。旧阶段、没有活动周期或阶段不明确时保持不足状态。

## 2. 个体响应观察架构

~~~mermaid
flowchart TD
  R[用户明确请求 / 记忆页 / 周复盘] --> A[身份 + 现有记忆授权]
  A --> B[当前周期及连续阶段]
  B --> F[真实计划 / 训练日志 / 设备活动 / 恢复签到]
  F --> Q[来源、质量、日期、同阶段及匹配条件检查]
  Q --> X[确定性样本与工程门槛计算]
  X --> H[PersonalResponseReport v1.0]
  C[用户纠正与记忆版本] --> H
  V[已批准计划版本及后续结果] --> H
  H --> S[Shadow Mode 卡片 / 私有报告历史]
  S --> U[人工核对、纠正、重新读取]
  U --> C
  N[普通 Gilo / 处方 / 审批] --> P[现有 Context、Assessment、Validator、授权]
~~~

Shadow Read 不参与普通 Request 的工具预算和模型 Prompt。明确请求例如「分析我的训练响应」仅返回确定性报告，实际 Provider 调用为零。医学、处方混合问题与第三方问题继续走原有任务及安全路径。

## 3. 假设契约与生命周期

server/schemas/personal_training_response.py 定义 PersonalResponseReport、PersonalResponseHypothesis、ResponseObservation 和 TrainingFeedbackLink。schema_version=1.0、mode=SHADOW、decision_use_allowed 恒为 false。字段包括假设类型、描述、状态、原始证据引用、支持/反对引用、样本数量、观察日期范围、适用条件、限制、每个样本的实际数值与来源、统计汇总、last_evaluated_at、版本及确定性 evaluation_id。摘要中的 current ability 仍使用 Phase 4 的现有业务能力区分。

假设在用户请求时重算，不写入第二套独立训练事实表。相同来源、条件及计算规则得到相同 evaluation_id。历史显式观察可提供 previous_status、previous_evaluation_id 供展示变化，但当前状态只取自最新源记录重算。

| 状态 | 处理 |
| --- | --- |
| CANDIDATE | 少量支持证据或纯描述观察，没有稳定个体结论 |
| SUPPORTED | 达到该类型工程样本门槛、最短周期、支持方向比例及反例约束 |
| UNCERTAIN | 矛盾或不足以支持候选方向 |
| INVALIDATED | 时间序列先前前缀达到支持门槛，后来有至少两个反例且反对数量不低于支持 |
| STALE | 最近观测超过该类型的复核期限 |

如直接修订或删除源数据，当前结果可变为不足、不确定或没有对应观察。若所有样本消失，不生成永久标签。已记录的历史快照仅作为历史查看，不能自动恢复为当前事实。用户可停止使用某一类观察，即使新增数据也不会在后续报告中重新显示；可在已有长期记忆管理中删除该限制。删除或关闭授权遵循现有记忆服务，历史聊天本身仍由已有消息删除流程处理。

## 4. 样本规则（初始工程候选参数）

| 假设类型 | 观测与比较 | 最低样本 / 日期跨度 / 近期性 |
| --- | --- | --- |
| long_run_recovery | 已确认长距离，距离为最近候选的 ±20%；训练前一日和后续一天用户疲劳评分，排除竞争训练、重叠窗口及明显疼痛与疾病反馈 | 4 / 14 日 / 28 日 |
| threshold_completion | 已确认 tempo 训练、明确 T1/T2 有效距离与训练前存在的结构化计划；目标距离接近，完成比 0.9–1.1；独立日期 | 4 / 14 日 / 28 日 |
| consecutive_load_fatigue | 已明确会话 RPE×时长，相对此前最多 28 次（至少 7 次）个人 sRPE 中位数连续两个日期较高，与前后签到比较；不重叠 | 4 / 14 日 / 28 日 |
| weekly_volume_completion | 同连续阶段、两完整非重叠周，已计划课均有合法完成日志；实际跑量较前周上升至少 10%，比较课程完成率 | 4 对 / 21 日 / 28 日 |
| race_pacing | 明确设备赛事标签、距离相同、有效计时圈且时长/距离自洽；计算记录距离的前后半程计时配速，跨圈为线性估计；差值至少 5 s/km 记支持 | 4 / 28 日 / 60 日 |
| workout_type_feedback | 已确认实际课型与明确用户会话 RPE，按课型统计次数、中位 RPE 及距离；保留各实际记录 | 仅描述，不晋升为 SUPPORTED |

方向性假设的候选支持率门槛为 75%，支持状态最多容许 1 个明确反例。样本独立性仍是有限的，尤其个人相对负荷基线可能共享此前记录。上述数字是为了初期复核设定的保守工程值，没有经个体纵向数据校准；10% 并非统一科学安全红线，5 s/km 并非比赛能力阈值。

睡眠、HRV、压力字段保留来源、原测量口径及缺失状态；天气、线路、赛事条件及生活压力未完整匹配，不能声称因果。分析长距离后的主观疲劳变化不能推导精确恢复时长。阈值完成仅比较明确记录的有效距离，不能据此断言乳酸控制或分段稳定。sRPE 是记录代理负荷。赛事半程是设备计时配速估计，正式 PB 与当前跑力继续按 Phase 4 规则分别处理。

## 5. 教练批准反馈闭环

~~~mermaid
flowchart LR
  A[现有教练或周复盘提出草案] --> B[待确认提案 + 规则证据 + 计划快照]
  B --> C{用户批准}
  C -->|批准| D[版本事务和执行回执]
  C -->|取消/未确认| E[没有实际关联]
  D --> F[同计划 ID、版本和日期的实际训练日志]
  F --> G[次日真实恢复签到]
  G --> H[目标距离与实跑差值、状态及规则来源]
  H --> I[Shadow 报告]
  I --> J[后续人工审阅/重算]
~~~

实际应用时，在同一事务内记录 applied_at，历史已应用但缺此时间的记录用现有批准版本 created_at。只关联已应用且存在相应批准版本的提案；新版本、回滚、迁移或日期变化不沿用旧关联。原始建议、规则来源、版本 ID、计划距离目标、实际距离、差值及用户反馈共同展示。没有记录时保留空值；没有明确科学效果预测时不创造预测。普通未确认聊天建议无正式关联，系统没有新增自动调整机制。通用非计划建议的预期效果追踪以及更完整的受控纵向验证仍需后续设计。

## 6. 产品和授权

- GET /api/runner-memory/responses（可选 as_of，不超过当前日期）返回 Shadow 报告。既有认证用户和记忆 opt-in 控制范围。
- POST /api/runner-memory/responses/{kind}/suppress 仅允许白名单类型，显式用户操作使用已有 owner lock、版本及 revision。重复提交幂等，无模型写权限。
- GET /api/weekly-reviews/summary?include_personal_response=true 可选返回 Shadow 报告，检查所选周期及块。旧客户端缺省不执行该额外读取。移动周复盘可按已读取周的截止日期独立读取报告。
- 主会话可输入「分析我的训练响应」。Phase 1 受控 evidence_card 只由已读源数据生成、展示支持与反对次数、样本范围及限制。普通正文仍可显示，历史响应按原协议读取。
- Web、移动端的洛教练记忆页可主动读取报告、查看原始记录引用和缺失字段、抑制不准确的观察，并显示已批准调整的后续状态。
- 已完成的 Shadow 响应标记 SHADOW_OBSERVATION。随原会话租约、幂等重放及历史持久化保存，排除在普通 Agent 历史、历史回查及摘要生成之外；普通用户可查看原历史消息。无定时任务，无新增向量索引、外部调用或决策自动晋升能力。

## 7. Shadow Mode 验收与限制

| 固定失败案例 | 证据 |
| --- | --- |
| 单次疲劳成为稳定规律 | 单元测试，候选而非支持 |
| 多次同类训练产生候选、满足条件时重复支持 | 单元和实际隔离 MySQL |
| 后续反例降低支持 | 单元测试，UNCERTAIN/INVALIDATED |
| 用户纠正阻止后续使用 | 实际隔离 MySQL，版本化抑制、幂等、他人不受影响 |
| 不同训练阶段混合 | 实际隔离 MySQL 变更阶段；精确复盘范围检查 |
| 缺 HRV/睡眠 | 单元及实际隔离 MySQL 保留 null |
| 数据与确定性统计不一致 | 阈值、恢复、sRPE、周跑量、赛事分段、课型中位 RPE 单元验证 |
| 假设覆盖正式目标 | 实际隔离 MySQL 目标保持原状，决策权限恒 false |
| 未确认修改计划 | 现有真实批准服务回归，未批准无关联无修改 |
| STALE/INVALIDATED 进入决策 | 普通历史过滤，主会话实际持久化与重放测试 |
| 历史最佳与当前能力混淆 | Phase 4 能力评估回归 |
| 用户之间泄漏画像/假设 | 实际 MySQL 两位合成跑者、独立记忆抑制 |

阶段完整相关回归 977 passed / 85 skipped（203.25 秒，选择范围与之前阶段不完全相同）。最终 Phase 5 专项 13 passed（9 项确定性单元场景、4 项实际隔离 MySQL 场景，包含主会话持久化、重放、路由鉴权、显式抑制、正式目标与计划版本）。最终业务与会话相关专项 54 passed。Web 最终全量回归（既有 248 项及新增 1 项交互回归）、类型检查和生产构建通过。移动端 74 项逻辑、41 项组件测试和 TypeScript/SFC 检查通过。真实构建的桌面与移动 Web 使用合成只读 API 验证读取、重复支持样本和计算的疲劳变化中位数，Web/移动组件测试验证显式纠正操作。原生设备仍未验证。Shadow 查询通过应用服务的确定性路径，真实数据库读取已验证，实际 Provider 调用数为零；因此没有为了本阶段另行调用 Provider。其他普通问答及专业方案仍沿用原工作流的 Provider 及预算。

工程实现及隔离数据管道 VERIFIED。长期个体适应有效性、未充分控制混杂因素的独立科学评价、真实用户体验、原生设备、生产与实际比赛成绩提升均 UNVERIFIED；不得据此启用自动训练决策。未来启用前需真实纵向证据、专家人工审阅、预先约定的失效与更新准则，当前没有绕过此边界的启用参数。

## 8. 开源、数据库与安全回滚

通用 observation Schema、时间关联接口、假设状态机及合成测试可单独评估开源。个体训练数据、用户主观健康信息、真实规律与专用评估/训练响应策略、私人知识、记录源和非公开配置保持私有。没有第三方知识文本搬运。

Phase 5 不新增表，复用 RunnerMemory、CoachMessage 元数据、既有提案与计划版本。独立回滚前停止新观察读取及纠正入口，保留现有业务事实、批准时间及私有记录。旧版本不认识 SHADOW_OBSERVATION 时，必须保留会话历史及摘要排除逻辑的兼容补丁再回滚，避免把过期观察发送给旧模型。旧记忆 UI 不能正确解释 RESPONSE_SUPPRESSION 时应使用兼容显示或当前客户端管理。不得为回滚删除已执行计划或真实训练记录。未合并、未推送或部署生产。

## 9. 六阶段集成交付矩阵

生产已知基线 0.16.8 / d603974，集成分支 codex/gilo-coach-experience。Phase 0 仅核查基线与证据，未更改生产。版本号在实际发布范围确定时更新，当前仍是未发布候选。

| 阶段 | 开发提交与证据 | 交付状态 |
| --- | --- | --- |
| 0 审计基线 | d603974，949 通过 / 93 跳过，完整 Sigma 内部架构和当前生产实时证据不可用 | PARTIAL |
| 1 结构化交互 | c020ae2，[响应契约](gilo-structured-response-v1.md) | 工程 VERIFIED，真实用户和全部 Provider UNVERIFIED |
| 2 上下文与记忆 | 4c1785e，[Context 与 Memory](gilo-context-memory-phase2.md) | 工程 VERIFIED，部分真实运行 UNVERIFIED |
| 3 执行效率 | e908f2a，[执行路径及性能](gilo-execution-efficiency-phase3.md) | 离线 VERIFIED，真实端到端目标 UNVERIFIED |
| 4 训练智能 | 109b25a，[教练决策与处方](gilo-coaching-intelligence-phase4.md) | 结构/授权 VERIFIED，当前跑力及科学合理性 PARTIAL |
| 5 个体训练响应 | 本文对应独立提交，Shadow 报告与复盘/确认回执闭环 | 工程 VERIFIED，长期科学有效性 UNVERIFIED |

### 当前真实 Gilo 架构与正常请求生命周期

~~~mermaid
flowchart TD
  WEB[Web / 移动端单一主会话] --> TURN[用户认证、消息占位、租约、幂等、取消]
  TURN --> TASK[Intent Policy + Decision Context]
  TASK --> FAST[轻量事实/术语路径]
  TASK --> AGENT[上下文构建与 Agent Runtime]
  TASK --> FLOW[专业训练业务工作流]
  TASK --> SHADOW[明确 Shadow 观察请求]
  AGENT --> MEMORY[已确认用户记忆与业务画像]
  AGENT --> TOOLS[现有只读工具、预算与依赖调度]
  AGENT --> KNOW[真实 RAG 知识及准入]
  TOOLS --> DB[MySQL 计划、训练、恢复、周期]
  FLOW --> DB
  SHADOW --> DB
  FAST --> VALID[Canonical Evidence / Validator]
  MEMORY --> VALID
  TOOLS --> VALID
  KNOW --> VALID
  FLOW --> VALID
  VALID --> RESPONSE[版本化响应及 ADVISORY / 草稿]
  SHADOW --> OBS[Shadow 报告，非决策上下文]
  RESPONSE --> HISTORY[持久化 / SSE / 受控组件]
  OBS --> HISTORY
  RESPONSE --> APPROVAL{用户独立确认正式变更}
  APPROVAL --> DB
~~~

普通请求生命周期、预算、SSE 兼容、Context 与 Memory 读写、受控组件和术语库分别见 Phase 1–3 文档；教练决策与计划验算、现有业务确认及回滚见 Phase 4 文档。各阶段各自可追溯，未引入新的 Agent 框架或业务事实存储。

### 性能前后对照（已有实测）

Phase 3 使用冻结 32 合成案例、五轮样本（160 次，同脚本同机）；合计 P50/P95 从 99.330/108.747 ms 降至 13.046/17.537 ms，固定用例双方 160/160，模型请求及工具回执数量相同。这是离线本地执行耗时，不外推真实端到端首 Token 或响应时延。曾验证公开合成 DeepSeek V4 Flash 两轮工具协议及 Phase 4 结构化处方实际调用，无法代表全生产私有 Prompt 的表现。Phase 5 按需读取，常规请求不额外加载个体观察；本轮没有新的完整实际 Provider 端到端成对基准。

### 上线前待验证与检查

- 核对候选与最终发布基线、当前未合并的其他分支及实际版本号，评估 Phase 1–4 的 schema 与配置迁移。
- 使用隔离环境验证当前真实 Provider 的全任务端到端流程、Token、首 Token、重试与时延，保留原基准。
- 专家评审多水平跑者的结构化训练计划，完成正式 PB 来源、知识准入与训练科学证据复核。
- 对受控真实用户进行长期 Shadow 比较，评估样本覆盖、反例、纠正、阶段切换及方案实际结果。
- 验证原生移动端、生产多 Worker 容量及实际部署回滚；单独取得生产验证与发布授权。
- 审核真实数据、私有训练策略及知识版权边界。通用数据契约和合成测试可评估开源，私有资产及用户数据保留私有。
