# Gilo Context Continuity & Runner Memory · Phase 2

> 本文记录阶段开发及隔离验收时的状态。已纳入 v0.17.0，生产启用状态详见 [v0.17.0 发布说明](../release/v0.17.0.md)。

状态：未发布候选。生产已知基线为 0.16.8 / d603974；开发基线是同一隔离分支 Phase 1 提交 c020ae2。本阶段沿用现有单一永久会话、消息锁、Agent Runtime、确定性业务工具、知识检索、独立摘要与现有记忆授权。完整竞品报告可用性及最新生产运行行为仍有证据缺口，实际实现以源码和隔离验证为准。

## Context Pipeline

\`\`\`mermaid
flowchart TD
  U[主会话当前用户消息] --> L[会话锁、幂等及持久化]
  L --> D[从持久消息恢复 Decision Context]
  D --> R[确定性任务及对象解析]
  R --> C[Context Builder]
  C --> B[用户隔离业务读取与任务感知记忆]
  C --> H[历史摘要及最近消息]
  B --> A[Agent Runtime 和可信工具]
  H --> A
  A --> V[既有回答与事实 Validator]
  V --> P[保存回答及决策快照]
  P --> M[可选用户记忆候选提取]
\`\`\`

- server/domain/decision_context.py 负责有界状态、日期确定及指代。server/services/coach_conversation_service.py 在已有租约和消息事务中保存请求及成功响应快照，从最近消息恢复，至多扫描 60 条；显式恢复旧活动时必须有当前用户成功工具证据。源消息删除、取消或过期后不恢复。
- server/agent/coach_analysis_task.py、training_context_builder.py、today_recommendation.py 与 workout_intelligence.py 复用当前任务、日期和真实分段。组序号仅取确定性识别的 WORK 段；未能可靠识别时澄清。选择新任务时不会自动继承无关对象。
- 既有 Token 预算和裁剪机制仍负责模型输入上限；决策上下文候选字段受长宽限制，模型不接收内部持久化标识。记忆筛选按当前任务、有效状态和结构化类别，并过滤已被纠正的历史偏好表达和相关旧摘要。更广泛的历史事实及自然语言冲突自动识别仍为 PARTIAL。
- server/services/conversation_summary.py 沿用原水位、保存规则及摘要任务。摘要提供背景，正式当前计划与目标、活动和能力指标通过现有业务工具重新读取。尚无任意历史原始消息语义搜索，指代超出有界恢复范围时需要确认。

## Decision Context 数据契约

现有消息 JSON 保存可选 decision_context（schema_version 1.0）；历史消息缺字段时继续使用原有路由。每次明确继续任务时保留 decision_id 和 source_turn_id，增量更新 last_turn_id、revision、updated_at。字段按下表处理。

| 字段 | 约束与来源 |
|---|---|
| task_type | ACTIVITY / DAY_PLAN / PLAN_DISCUSSION / RACE / PERIOD |
| subject_refs | 最多三个合法活动引用；仅成功的 owner-scoped 工具可把引用持久化，明确的单记录引用才允许继续分析 |
| range_start / range_end | 本地日期、已锚定讨论区间，按日期原义读取 |
| user_intent / status | analyze、recommend、discuss、cancel、clarify；ACTIVE、CANCELLED、NEEDS_CLARIFICATION |
| confirmed_constraints / pending_constraints | 受控字段（组数、距离、组序、赛型、日期和维持其他安排标记）；用户明确确认的讨论条件与正式计划区分 |
| constraint_sources / evidence_refs | 用户消息引用与工具来源，保留必要的关联，不赋予权限 |
| current_proposal_ref / plan_version | 已有业务提案引用和版本；须按当前用户及最新状态重新读取，正式确认与执行依旧沿用已有服务 |
| unresolved_questions、updated_at / expires_at | 最多三个澄清问题，带时区时间；初始当日任务两天、其他任务七天，继续时续期；历史相对日期不重新解释 |

条件取消仅取消讨论，根据既有业务流程另行调整正式提案或课表。没有可靠对象或明确日期时，最小澄清。未识别的自由表达可继续经现有模型理解，不能保证存在完整类型化状态。

## Memory Read/Write Pipeline

\`\`\`mermaid
flowchart TD
  E[当前用户已保存消息或现有显式记忆操作] --> F[授权、来源与适用规则]
  F --> X[确定性解析]
  X -->|复杂且已启用| J[可选低成本模型选取精确用户原文]
  J --> Q[原文、类型、值、日期交叉验证]
  X --> Q
  Q --> G[用户锁、revision 与最新消息校验]
  G --> P[待确认的结构化记忆]
  P --> U[用户确认、拒绝、删除]
  U --> S[状态、替代版本和有效期]
  S --> C[任务感知结构化检索]
\`\`\`

复用 RunnerMemory、RunnerMemoryPreference、原 API、现有待确认及替代版本机制。新增长期质量课星期、临时质量课星期、跑步时段与炎热天气格式。临时质量课按日期范围独立建项，与长期星期可同时有效；历史过期项不进入当前上下文。用户纠正优先进入原有显式确认流程；当前对话中的新约束即时生效，正式计划需授权。模型只能提出带精确引用的待确认项，经闭集解析复验。普通闲聊、假设和第三人称内容跳过。抽取失败不会中断当前回复。

新增来源 coach_message:<public_id> 与代数 revision，旧行来源可能为空。异步候选必须仍为最新完成的用户消息、原文可读、账户同意和代数匹配；已确认、更正、拒绝、删除、关闭等操作提升版本代数，旧任务不能覆盖新状态。已有用户锁及事务仍负责竞争写入。提取进程丢失后普通候选尚无持久任务队列，因此是 PARTIAL；授权、确认、读取等业务操作及时持久化。默认 RUNNER_MEMORY_LLM_EXTRACTION_ENABLED=false；仅在已有账号启用且全局允许时，复杂明确表达才调用模型，512 输出 Token、15 秒、0 重试、快模型、无思考。确定性提取可在不启用模型时工作。

## 跑者信息类别、来源及冲突

| 类别 | 优先证据和冲突处理 |
|---|---|
| Runner Profile | 既有基础档案及账户；已配置配速等仅保留权威业务引用 |
| Runner Preference | Declared、经确认的有效记忆、时间/条件范围；最新明确纠正优先于旧摘要 |
| Runner State | 当前正式周期、有效阶段性限制；即时恢复及训练状态仍由现有业务工具读取 |
| Runner Behavior | Observed，设备起跑时间、训练行为；本阶段展示 28 天早晚计数，与自述偏好并存 |
| Runner Experience | 真实历史训练经历和既有证据；假设、助手建议和未确认结果不得成为事实 |
| Runner Ability | Computed，已配置配速及现有权威计算结果；当前已验证能力缺失时显示未知，单次训练不得成为长期基准 |

Formal Confirmed 业务事实保持权威；用户陈述可提出新意图，不能自动覆盖。个人偏好和主观感觉以用户最新明确表达为准；设备观察与确定性计算分别保存来源。Inferred 作为推断，不因摘要、向量检索或模型预测而提升为事实。当前实现无新增向量数据库，也没有通用任意类型的自动合并、条件表达语言、过期任务队列或全历史语义索引。不是所有记忆类型都已形成同等精度的时间与冲突处理。

Web 与移动端从原个人页面入口读取现有记忆、待确认项、来源和观察信息，复用来源 API、授权及确认逻辑；删除走原业务路由。来源消息删除则不再展示原文。无来源历史行显示缺失。

## 迁移与回滚

- planner_core/database/models.py、scripts/upgrade_runner_memory.py 和 sql/schema.sql 同步新增 runner_memory.source_ref（可空）和 runner_memory_preference.revision（默认 0）。原表与索引保留，升级脚本幂等。Decision Context 无新表。
- 仅在明确指定的隔离 MySQL 上验证；生产升级必须经授权并先检查备份、实际表列与兼容窗口，执行项目现行 runner memory upgrade。未运行生产迁移。
- 回滚可独立撤回本阶段提交，新增列可保留且不影响旧代码写入。回滚前核查旧 DTO 对新增 JSON 的兼容情况，必要时针对旧读取适配忽略新字段。旧闭集无法识别新增记忆类型，须保留记录并在读取时过滤旧版本不支持的类型；不直接删除用户内容。异步任务先停止接收并等待有界调用退出。重新发布 Web、移动端与 API 兼容版本。

## 验收与证据

| 验收 | 状态 | 证据 |
|---|---|---|
| 长期周三改周二 | VERIFIED（隔离） | tests/test_gilo_decision_memory_phase2.py，旧版本替代及代数 |
| 本周临时周四不覆盖长期周二 | VERIFIED（隔离） | 同文件，时间范围到期及长期保留 |
| 正式目标与新意图冲突 | VERIFIED（规则）；真实调用 UNVERIFIED | 赛型纠正只更新决策对象，正式流程保留 |
| 历史纠正不被旧摘要恢复 | VERIFIED（闭集过滤）；任意语义文本 PARTIAL | 记忆与摘要回归、日期纠正测试 |
| 虚构跑者不污染 | VERIFIED（合成） | 非本人检索、提取拒绝和上下文测试 |
| 第二组关联同一记录 | VERIFIED（合成）；实际分段语义 UNVERIFIED | 成功工具引用、组序、多个记录时澄清 |
| 多轮调整保留已确认条件 | VERIFIED（合成） | 3×2 km 与其他安排保留，现有正式授权 |
| 声明偏好及实际行为共存 | VERIFIED（合成） | 独立类别、晚间观察和晨跑偏好 |
| 提取失败不影响回复 | VERIFIED（合成） | 完成消息、故障后候选无新增 |
| 两名用户严格隔离 | VERIFIED（隔离） | 来源查询、记忆查询及越权候选拒绝 |
| 摘要及提案跨轮次恢复 | PARTIAL | 持久活动对象、删除后澄清、提案重新读取；完整真实提案操作未验证 |
| 旧任务不能覆盖新纠正 | VERIFIED（隔离） | revision 与原版本冲突回归 |

- Phase 0 基线相同后端集合 949 通过、93 跳过；Phase 1 955 通过、93 跳过；Phase 2 完整集合 965 通过、95 跳过（183.54 秒），最新日期纠正及来源读取专项回归 44 项全部通过。95 项包括未配置独立服务的场景，不能视为通过。
- 临时独立 MySQL 8 实例 19 项通过、1 项跳过（未提供独立 MySQL CLI 目录）。独立进程确认、擦除、版本代数、多用户及消息恢复用例通过；测试数据目录已清理。
- Web 247 项、移动端 74 项逻辑及 40 项组件测试；移动原生系统/真实设备没有完成。
- 真实 DeepSeek 官方 API 公开合成结构化提取验证成功。deepseek-v4-flash 单次 1272 ms、302 输入 Token、34 输出 Token、一次尝试。使用公开合成结构与模拟星期偏好，未发送项目私有提取 Prompt 或真实跑者数据。完整项目 Prompt 的真实 Provider 联调尚未验证。
- 端到端实际响应延迟与 Phase 0 同场景对照未验证；公开合成候选提取的计时只验证独立调用，不证明普通回复更快。抽取在回答持久化后执行，默认不新增模型调用。真实用户、原生设备和生产发布未验证。

## 开源边界

通用生命周期、受控 Decision Context 接口、提取验证框架和合成测试可评估公开。真实跑者记忆、来源原文、跑者画像、训练反馈、内部决策和规则、私有 Prompt、知识资产及配置需保留私有。第三方资料未复制，公开前按授权审核。本阶段没有开源发布、生产部署、主分支合并或推送。
