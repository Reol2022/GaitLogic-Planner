# AI Plan 质量审查

**结论**。当前机制属于 **A，单次 Prompt 生成整份日课表**，辅以可行性检查、确定性日历、处方算术与持久化。周和阶段由同一响应同时填出，未见独立的规划阶段、模板填课器或滚动规划。RAG 2.0 扩充了模型参考材料，在实际入口可以取回知识卡和引用。现有证据还不能把这个变化归因为可执行性、个体适用性或专项质量的提升。最需要补齐的能力是以可追溯的当前跑力和训练负荷来约束周设计，再校验每堂课是否忠实执行周目标。 [生成路径](../../server/services/ai_plan_service.py#L507) · [合成反例](AI_PLAN_EVALUATION_BASELINE.md)

## 输入与需求优先级

根 Web 和 Mobile 从各自的 `domain/plan-form.ts` 生成同一 API 契约。已提交 Vue Web 默认今天开始、8 周、半马、进阶、每周 5 天，跑量初值 40/35 km，可用记录建议更新并撤销；该表单没有规律训练切换或独立目标说明字段，使用 API 的备赛默认值。当前根 Web/Mobile 为 8 周、半马、进阶、每周 4 天，日期从 context 的 `as_of_date` 填入，跑量初始为空，点选建议或手填。表中为当前两个向导的行为。 [根 Web 表单](../../web/src/domain/plan-form.ts) · [Mobile 表单](../../mobile/src/domain/plan-form.ts) · [根 Web 默认和预填](../../web/src/pages/workspace/ai-plan.vue#L215) · [已提交 Web 表单](../../apps/web/src/views/AIPlanGenerator.vue#L475) · [API 字段](../../server/schemas/ai_plan.py#L14)

| 字段与用途 | 必填、默认与自动来源 | 实际进入生成与冲突 |
| --- | --- | --- |
| 目标类型、距离 | 默认备赛、半马。备赛必须选距离，规律训练清空距离。支持六种距离。 | 日历/检索/Prompt 与输出一致性。默认半马可能被当成用户已选；规律训练 API 本身仍容许显式距离。 |
| 目标赛事日期、赛事名称、目标成绩、目标说明 | 均选填，默认空，无赛历自动填充。 | 日期驱动截尾和可行性；成绩用于同距离差距和目标一致性；目标说明进 Prompt。真实 Plan Context 分支遗漏赛事名称，保存读输出，存在丢失或变名。目标字符串可通过 schema 而无法按时间比较。 |
| 起始日期、周数 | 必填，context 日期和 8 周；1–16 周。 | 服务器从起始日期连续七日分周，最后一周可截止赛事。当前两个向导的 `planEnd` 是整周预估，可在服务端接受的短末周给出表面冲突；已提交 Vue Web 有按赛事匹配周数。 |
| 跑者水平 | 向导必选，默认进阶；API 是最多 64 字符的字符串。 | 自述与训练原则、查询桶有关。没有跑龄、训练年资、近年强度适应字段，无法由跑量单独推断。 |
| 自述 PB 距离、成绩 | 选填、空，向导要求成对；后端可只收其一。成绩日期无字段。 | 进模型自述，和保存档案或设备候选并列；不自动导入为已核实成绩。 |
| 当前周跑量、近四周均量 | 两项必填，0–300；可接受有覆盖的日志建议或手填。 | 事实和自述并存，存在两次录入与差异提示。当前周建议为截至今天的滚动七天，不等于自然周或可持续峰值。历史最大稳定跑量、最长连续训练期无结构化输入。 |
| 每周可训练天数、固定休息日 | 前者必填默认 4；后者默认空，界面既可标签也可文本输入。 | 硬限制，天数是输出上限；评估把排除休息和 0 分钟后的可用天数不足视为冲突。未选日无需填满。 |
| 每日分钟、长跑偏好日 | 可选，默认空；每日范围 0–600。当前掌握总时长，上午/晚上的可用时段、力量时长或日程例外没有字段。 | 日分钟上限及同日合计为硬限制；长跑偏好为软，遇休息日给提示，零分钟冲突无同类长跑专门提示。 |
| 是否双跑、禁用课型 | 默认关闭、空列表。 | 同日数量、关键词与禁用类型强制。当前禁用课型和历史 AI 教练禁用项取并集，无法在本次显式撤销历史禁用项。 |
| 强度风格、哲学、课型偏好 | 默认标准；文本选填；独立 AI 教练档案可保存训练体系、长跑/关键课/保守度等。 | 档案与表单偏好同时交给模型，缺少同类互斥和优先级裁决。强度风格不是可量化的负荷上限。 |
| 限制、自由说明 | 伤病备注、目标说明和其他训练偏好均选填。 | 自由文本可参与原则和严重症状规则，未抽取带来源、置信和用户确认的结构化需求；短期限制、设备缺失和可用时间的相互影响主要交给模型。 |
| 使用上下文、配速指导、结构化处方 | 当前向导固定 true，API 默认分别 true/true/false；已提交 Vue Web 可发送部分开关。 | 前者控制训练事实读取，AI 教练保存偏好仍读；结构化真会强制 1.0；主 Prompt 分支遗漏配速开关，false 与 true 可形成相同 Prompt。 |

`PlanContextRead` 具备事实、硬约束、软偏好、自述、可行性、建议和来源标记，是 Runner Requirements 的起点。明确日期和授权优先于软偏好，设备记录与自述保持并列。当前没有统一解析器将用户确认的事实和偏好裁决为版本化需求，也没有对「已确认偏好 → 自动默认 → 模型推断」形成可执行优先级，模型仍会自行权衡多个不一致数据。无比赛可用规律训练；无设备或无历史可输入手动基础并继续；同距离目标差超过 10% 只给一个挑战提示，低基础与过近赛事通常警告，不应被当成可达性认证。 [上下文与可行性](../../server/services/ai_plan_context_service.py#L89) · [日历](../../server/services/ai_plan_calendar.py#L20) · [Prompt 主分支](../../server/services/ai_plan_prompt.py#L166)

## Runner Context 实际进入模型的内容

| 数据 | 状态 | 输入路径与限制 |
| --- | --- | --- |
| 7/28 天训练事实 | IMPLEMENTED_AND_USED | 56 天完成日志聚合，含滚动首周、28 天计数、近四周训练天数和均量，不发送 7/28 天全量日志。 |
| 90 天训练日志 | AVAILABLE_BUT_UNUSED | 平台有较长活动查询；Plan 只聚合 56 天训练，90 天窗口用于 Garmin 比赛候选。 |
| 历史周跑量、趋势、连续性 | PARTIAL | 八个滚动周和两个四周均值、近期训练天数与上次训练；无长期稳定峰值或断训/重返训练段落。 |
| 关键课、长跑 | PARTIAL | 最近最多 8 条有限识别的真实课型，保留来源，最长为单条活动；未复原整次分段与长跑进展序列。 |
| 实际强度分布 | AVAILABLE_BUT_UNUSED | Runner State 能计算更多指标，Plan 只投影数据质量和风险标记，未向模型送实际强度分布或分区时间。 |
| 表单 PB、配速档案和历史成绩 | PARTIAL | 表单 PB 无比赛日期；最近五个档案发成绩与更新时间，配置 VDOT 只取最新档案。更新时间不是成绩日期。设备比赛候选发观测日和估算 VDOT，规则限 Garmin、最近最多 200 条、近期 90 天；可核实 PB 与 current VDOT 均显式留空。 |
| 当前训练强度及配速区间 | PARTIAL | 配置的 VDOT 与候选能力分别呈现，未投影当期完整区间或输出配速到能力的数值校验。日期或目标时间本身未被服务端转换为当前跑力；模型仍可混用。 |
| Runner State | PARTIAL | 用恢复摘要、风险标记与数据质量。完整状态特征、风险时间线等未进入 Plan Prompt。 |
| Garmin / COROS | Garmin IMPLEMENTED_AND_USED，COROS NOT_IMPLEMENTED | Garmin 用本地已同步活动与恢复记录、最近成功/部分成功及最近任务状态，Plan 不现场请求设备。未见独立 COROS 信号在此上下文被解析；经通用路径导入的记录仍按实际来源处理。 |
| HRV、静息心率、睡眠、主观反馈 | PARTIAL | Runner State 汇总最近客观记录、近期主观项与 freshness/missing，保留 HRV 口径。缺乏连续趋势和来源冲突时的统一裁决。 |
| 当前周期、历史周期 | PARTIAL | 启用周期或最近完成周期一个，传状态和日期，无完整历史阶段、近期版本差异及周复盘。 |
| 已保存 AI 教练偏好、已确认 Runner Memory | 偏好 IMPLEMENTED_AND_USED，记忆 AVAILABLE_BUT_UNUSED | AI 教练偏好用独立配置表；Gilo 能复核记忆，Plan 未调用该链。 |
| 训练意图中的跑龄、稳定峰值、固定时间段 | NOT_IMPLEMENTED | 可写自由说明，无来源化结构与历史推导。 |

已完成日志限定至服务端日期，排重用活动指纹/外部 ID，缺周或缺距离导致均量未知，待关联设备活动不直计；完整“已记录数据”仍不代表同步齐全。专项课按实际标签入选，无标签不从计划课型补齐。注意未来的**训练历史**与**周期计划**的边界，前者由日期过滤，后者只提供周期元数据。已合成验证 180 天前峰值保留在候选峰值，12 天前的观察进入近期候选，未来记录不入列。 [聚合与缺失](../../server/services/ai_plan_context_service.py#L22) · [日志查询](../../server/services/training_load_service.py#L84) · [跑力投影](../../server/services/runner_ability_assessment.py#L16) · [恢复投影](../../server/services/runner_state_service.py#L281) · [Gilo 记忆回读](../../server/agent/training_context_builder.py#L506)

## RAG 2.0 对生成的作用与覆盖

1. RAG 在缓存未命中后、生成 Prompt 之前触发，正常每份草稿一次；重试沿用同一 Prompt 证据包。无周、阶段、课型需求清单或每个决策的独立检索。
2. 查询使用目标类型、受控距离、白名单训练体系和新手词；进阶与有经验不区分，相同距离的两组半马用例得到同样的 Top4。目标成绩、真实当前能力、跑量连续性与阶段没有作为受控检索维度。风险路径本应将类别限定到恢复、伤病预防、负荷管理，实际调用把序列化的 Runner State 风险对象传给要求字符串列表的 `RetrievalContext`。本轮以同形对象复现 ValidationError 降为 `UNAVAILABLE`，字符串控制仍能返回 4 条引用。模型仍可从 Plan Context 读取风险，缺针对风险的证据补充。 [风险契约](../../server/schemas/runner_state.py#L177) · [检索参数类型](../../server/knowledge_retrieval/context_retriever.py#L53) · [差分结果](AI_PLAN_EVALUATION_BASELINE.md)
3. 实际默认构造未注入 dense；本轮输出为 `context-bm25v2-cards`。检索按语料准入、BM25、适用性重排与冲突卡关联，默认 Top4 片段，每片最多 320 字符，附最多 5 卡、证据等级、适用性评估、冲突及限制。证据摘要与来源链可以追溯，商业书等受限来源没有全文入库。Evidence Engine 的主张支持和误区审查不在 AI Plan 生成校验链。Prompt 接受的是证据参考，生成成功后直接挂接检索返回的 refs，未验证实际使用了哪条、是否支持某周某堂课；API 提供 refs，但三个审查前端预览未按独立证据结构展示。报告的 `USED` 表示取得 reference，不是决策归因。
4. 语料/检索异常降为 `UNAVAILABLE`，无返回结果为 `EMPTY`，主 Prompt 省略知识块，生成及验证可继续。在六个虚构案例中，知识块使用户 Prompt 增加 4,501–7,036 字符（字符数，非 token）；有可量化上下文开销，缺少真实生成 A/B，无法判断净收益或浪费程度。

[Plan RAG 调用](../../server/services/ai_plan_service.py#L627) · [查询/降级/打包](../../server/services/ai_plan_knowledge_service.py#L74) · [检索器](../../server/knowledge_retrieval/context_retriever.py) · [证据支持函数](../../server/services/evidence_engine.py#L348) · [Prompt 证据框架](../../server/services/ai_plan_prompt.py#L141) · [持久化引用](../../server/services/ai_plan_service.py#L638) · [草稿读取](../../server/api/routes/ai_plan.py#L101)

| 规划任务 | 语料和本轮检索证据 | 对计划的限制 |
| --- | --- | --- |
| 1500 m / 3000 m | 有生理、间歇和周期知识。Top4 重合三项，1500 m 命中 Billat，3000 m 第四条为阶段设计。 | 专项速度、速度耐力、不同水平和各阶段负荷的决策证据仍不完整。 |
| 5000 m / 10 km | 有阈值、间歇与强度校准。两者 Top4 完全相同，偏阈值。 | 不能从命中推出 5K 与 10K 的阶段和课型已区分。 |
| 半马 / 全马 | 半马命中阈值与减量，全马命中减量、营养、训练体系比较；语料含长跑。 | 单次 Top4 并未覆盖整个周期的长跑和专项发展决策。 |
| 有氧基础、阈值、VO₂max | 有 Daniels 有氧经济性、强度分布、阈值对照、Billat 间歇。 | 需要阶段任务与个体适用性筛选；通用训练体系描述无法直接当指定人群处方。 |
| 专项耐力、长距离 | 有 Canova 专项、长距离渐进、汉森与传统距离对照。 | 检索可能命中其中一方；当前不要求说明为何采用该策略或拒绝冲突项。 |
| 力量与神经肌肉 | 有 STRENGTH 和增强式训练知识。 | Plan 输出课型仅跑步及 Rest，没有独立力量课结构、恢复预算或明确传入该主题。 |
| 恢复周、赛前减量、赛后恢复 | 有恢复、负荷管理和 taper 条目。半马/全马直接命中 taper。 | 恢复周、赛后重返比赛形态缺专门 Plan 检索；最后一周可以在比赛日截尾，之后需另规划。 |

知识库保留证据类型和适用性，教练体系类卡片与研究摘要均可进入参考。生成器没有要求逐决策区分科学证据、历史做法和教练经验。开发集和冻结留出集上的四路消融评估的是检索、知识主张、拒答等能力。仓库也有后续独立 RAG live 评测 JSON，其模型名属于该历史评测，不能代入 Plan 生成运行设置或六类计划质量。 [语料覆盖](../rag/knowledge-coverage-matrix-v2.md) · [冻结留出集结果](../rag/evaluation/results/rag-2.0-ablation-report.md) · [历史 live RAG 结果](../rag/evaluation/results/rag-2.0-live-provider-eval.json)

## 模型接入与 Prompt

| 项目 | 当前实现 |
| --- | --- |
| Provider 与 Profile | `call_ai_model` 直接调用 OpenAI-compatible SDK Chat Completions。Profile 为 `plan_reasoning`，其候选模型取 `AI_PLAN_GENERATION_MODEL` 或 DeepSeek 默认配置，**实际请求的 model** 取管理员 DB 有效设置或配置回退的 `runtime.ai_model`，源码默认是 `deepseek-v4-flash`。两者可以不同。没有真实 Provider API 请求或生产配置核验。 |
| Thinking 与请求 | 取 `coach_agent_thinking_mode == enabled`，非长周期 reasoning effort high，≥8 周且开启时 max；否则传 temperature、top_p。无条件加 DeepSeek 形状的 `thinking` extra body。SDK max retries=0，应用层按 Provider 分类最多共两次，计入格式、截断、空答和可重试异常的同一预算。 |
| Token、超时、Schema | 配置默认 32,768 输出 token，按 Profile 的 1.5 倍重试与上限计算。测试验证 7 周开启为 32,768/49,152，8 周为 49,152/65,536。`AI_PLAN_GENERATION_TIMEOUT_SECONDS` 或运行超时与 270 秒较小值为单次请求限制。先要求 `json_object`，再用本地 Schema 和确定性规则检查；无 Provider 原生 JSON Schema。 |
| 输入预算、缓存及配额 | 20,000 **字符**是保存/哈希输入的阈值；实际 Prompt 还含系统文本和 Knowledge Bundle，未套用 Gilo 的模型窗口、预留输出和裁剪优先级。默认每日三次及 60 秒冷却，管理员可覆盖。24 小时复用用户同指纹的成功任务；已拒绝或应用草稿也会被找到，可能造成同参数重新生成仍返回不可应用草稿。 |
| 组装 | System 训练原则、输出契约及安全 → User 服务端日期和目标 → Plan Context 事实、限制、偏好、自述、可行性 → RAG 引用、卡片及边界。系统 JSON 示例没演示完整结构化处方，正文另列结构要求。模型需要一次处理全部 1–16 周和每堂训练目的、注意项及降级。 |

[模型调用](../../server/services/ai_plan_service.py#L175) · [实际有效设置](../../server/services/admin_ai_settings_service.py#L119) · [Profile](../../server/model_tasks.py#L124) · [配置默认值](../../planner_core/config.py#L363) · [SDK 边界测试](../../tests/test_ai_plan_generation_feedback.py#L186)

Prompt 已要求按当前能力、低基础保守、不承诺目标、不机械追求 80/20，10–15% 增量、两堂关键课和长跑约 30% 是产品默认或软建议。可见的摩擦是已提交例子和结构化约束同时存在，重复输出周统计、总量和分段，且每周的科学决策没有先于日课生成。自由偏好和上述指令会竞争模型注意力。合成反例能证明规则未绑定实际进展，无法判断真实模型是否因规则而变得机械保守。Gilo 已有 `AgentLLMGateway`、model capability、上下文预算及 provider payload；通用 `StructuredTaskProvider` 已支持 typed schema、预算、dialect/异常治理，可优先复用传输和可靠性层，以 Plan 专有 DTO 保留权限与证据隔离。 [System Prompt](../../server/services/ai_plan_prompt.py#L11) · [训练科学策略](../../server/domain/training_science_policy.py#L25) · [Gilo 模型预算](../../server/agent/model_contract.py#L55) · [结构化 Provider](../../server/structured_task_provider.py#L59)

## Validator 规则与漏检面

| 类别与证据 | 条件与处理 | 判定边界 |
| --- | --- | --- |
| 请求 Schema | 跑量/天数/周数与备注长度，枚举限定，休息日、长跑日、分钟和禁用课型规范，备赛有距离。字段不合法直接拒绝。 [Schema](../../server/schemas/ai_plan.py#L14) | 确定性。日期先后交可行性，PB/目标时间格式、PB 成对、赛事有无等在 API 端覆盖不完整。 |
| 生成前可行性 | 严重症状关键词、可训练天数不足、赛前日历冲突为 error；短准备期、赛事在窗口之外、软偏好冲突、时间不足、缺历史/数据不全、跑量变化或自述差异、恢复过期、同步失败、缺成绩或目标差为 warning。 [可行性](../../server/services/ai_plan_context_service.py#L89) | 业务硬约束与产品启发式混合。关键词会误读上下文；单一 10% 成绩差提示不能判断跨距离、缺就绪度或个体适用性。 |
| JSON、必填及兼容 | 可剥 Markdown 代码围栏；顶层对象、非空 weeks、准确周数、workouts 类型、ISO 日期、距离为数值、允许课型、内容、配速字段、非 Rest 的 focus_note、标题、非空风险清单。缺目标/日期元数据按请求补齐。 [解析及输出](../../server/services/ai_plan_service.py#L247) | 格式失败至多整份修复重试；focus_note 非空不保证包含目的/执行/降级。weekday、周块名称/唯一性、阶段内容及比赛课有无未由这些规则保障。 |
| 日期/周/目标 | 每课归属从起点算的正确周，受开始、截止及当期赛事约束；对齐目标日期、距离、目标时间，支持等值时间。周不得无行。 [确定性约束](../../server/services/ai_plan_constraints.py#L16) | 日期和目标可判定；全 Rest 仍通过。未要求赛事当日有相应训练/比赛，也不强行每天有记录；仅保存未启用可以绕开激活阶段的活动周期隔离，属正常产品分支。 |
| 距离、次数、时长 | 每课 0–100 km 有限值，Rest 距离必须 0；有课日不超过上限；同日至多 1/2 条，Rest 不得与训练同日；固定休息、禁用课型、双跑文本提示和每日总分钟守卫；每课时长如提供需在 0–600。装配周总量，非结构化兼容文本可修正显示合计，版本 1.0 的明显合计差拒绝。 [确定性约束](../../server/services/ai_plan_constraints.py#L45) · [合计修正](../../server/services/ai_plan_service.py#L366) | 算术可靠度高，未给按水平、历史及恢复分层的负荷上限。文本关键词有误拒/漏报风险。每日上限依赖声明时长和分段估计交叉校验；未知时长不能冒充精确。 |
| 处方 1.0 与分区 | 要求结构化时每个非 Rest 有 1.0；Rest 无结构。解析 WARMUP/RUN/RECOVERY/REST/COOLDOWN/REPEAT，校验目标参数、步数与重复、距离与时长区间；版本化轻松/稳态不能挂质量主段，T1/T2/I/R 需对应段；可选质量距离、分区时间/距离、训练日/次数声明需与明细一致；服务端从结构渲染正文、配速及汇总。 [处方约束](../../server/services/ai_plan_constraints.py#L63) · [结构模型及估算](../../server/domain/structured_workout.py#L85) | 区间合理形状和模型标签一致性可校验；RPE/心率/配速是否匹配跑者、充分热身/放松、间歇是否具恢复比例和可执行性未作全面强制。结构化只说明声明经过验证，全休息也可得到该状态。 |
| 恢复和强度安排 | T1/T2/I/R/Mixed 视为高强度，连续两天（含跨周）硬拒绝；显式双阈值需同日两堂阈值。强度与约束冲突不触发格式重试。 [生成校验](../../server/services/ai_plan_service.py#L265) · [恢复约束](../../server/services/ai_plan_constraints.py#L102) | 产品安全线。对 Mixed 一律算高、M 不算高，可能误拒轻量复合课或漏掉长而重的 M 课。无训练剂量区分、跨周后半程疲劳或连续负荷进展校验。 |
| 结构化周设计与证据 | System Prompt 请求基础、发展、专项、减量、风险与比例；RAG 引用是可追溯的参考包。 [System Prompt](../../server/services/ai_plan_prompt.py#L11) · [知识注入](../../server/services/ai_plan_prompt.py#L141) | 缺少独立阶段/周指标、首周和周间负荷、跑力区间、长跑偏好及知识适用性的生成硬校验。反例只通过生成层，正式应用另有规则。 |
| 应用与权限 | 先评估 plan_validation，`block_auto_apply` 阻断，`require_user_review` 需明确确认；随后用户/草稿锁、状态、日期、快照、课表原出与持久行对比，必要时正式周期保护。 [规则入口](../../server/services/training_rule_loop_service.py#L101) · [应用事务](../../server/services/ai_plan_service.py#L942) | 层级可分为硬授权、启发式风险提示和确认。编辑入口缺失使有些错误信息只能通过重生处理。应用层使用 live rule/config，部署规则版本和单例现场结果未读取。 |

应用规则引擎从数据库加载当前 enabled 规则，facts 统计自然周总量及环比、显式休息条目、连续训练/高强度、长跑靠近关键课、最后一周与上一周的量比等。草稿生成用从开始日起算的七日周，两层口径可能不同。facts 把无显式 Rest 的周视为缺休息，稀疏计划可能误报；按已有行分组不能识别完全缺行的中间周；25% 环比提示和最后一周量比属于启发式。数据库启用规则的全部 code/阈值和生产触发结果未作为此次线上只读公开验证的一部分。 [应用层事实](../../server/services/training_facts/plan_facts.py#L49) · [规则库读取](../../server/services/training_rule_service.py#L189) · [规则引擎](../../planner_core/training_knowledge/rule_engine.py)

## 草稿到后续训练

- 当前 jobs 的进度依靠轮询。页面刷新能重新查 latest 与草稿列表，但缺少关联客户端请求 ID，结束状态的回到页面、旧 Web 时间窗恢复、跨选项卡恢复无法严格对齐。本轮覆盖串行去重与超时拒绝，并发同请求、重启抢占与重复执行属于仍需回归的边界。 [异步提交](../../server/services/ai_plan_service.py#L816) · [Web 恢复](../../web/src/pages/workspace/ai-plan.vue#L352) · [Mobile 恢复](../../mobile/src/pages/workspace/ai-plan.vue#L269)
- AI 草稿可预览、导出、应用、拒绝，缺少修改标题、局部换课、自然语言修订、版本差异和错误周局部重试。同步 Vue Web 有规则二次预检，统一 Web/Mobile 自己维护近似逻辑并发送显式确认参数，由服务器最终决策。两端当前同用 API，表单/页面未有 canonically shared 实现。 [Web 应用](../../apps/web/src/views/AIPlanGenerator.vue#L762) · [统一 Web 应用](../../web/src/pages/workspace/ai-plan.vue#L476) · [Mobile 应用](../../mobile/src/pages/workspace/ai-plan.vue#L311)
- Weekly Review 可创建调整草稿或近期开课的 Adaptive Proposal，支持复核、拒绝、版本与回滚。Gilo 和计划变更接口有独立的提案确认机制。现有 AI 计划的草稿通常靠整份重新生成处理未应用变更；应用后可用已有周复盘/提案和正式课程编辑改动，但 AI Plan 没有复用这些产物持续推进阶段或滚动展开近期周。 [Weekly Proposal 路由](../../server/api/routes/weekly_reviews.py#L235) · [提案服务](../../server/services/adaptive_plan_proposal_service.py) · [正式课编辑与提案 API](../../server/api/routes/planned_workouts.py#L31)
