# Gilo Agent Execution Efficiency · Phase 3

> 本文记录阶段开发及隔离验收时的状态。已纳入 v0.17.0，生产启用状态详见 [v0.17.0 发布说明](../release/v0.17.0.md)。

状态为未发布候选。生产已知基线 0.16.8 / d603974，开发基线 Phase 2 / 4c1785e。沿用原 Agent Runtime、Intent Policy、Context Builder、Evidence Judge、Validator、Canonical Evidence、会话租约和既有计划审批。无需数据库迁移。

## 基线和优化依据

Sigma 与 Gilo 审计确认通用 Agent 工具串行、缓存签名不足、Provider retry 可能超出 Agent 外层模型次数、Token 统计仅保留最近调用，以及多 Worker 容量和端到端延迟缺少证据。历史 [Performance Baseline v1.0](../audit/PERFORMANCE_BASELINE.md) 的 50 并发出现连接池饱和，且明确未测 Coach Model。Phase 0 隔离回归为 949 通过、93 跳过。本阶段使用冻结评测集、同机、同脚本、无外部数据复测，保留原始基准。旧版真实合成评测 [Gilo v2.1.2](../evaluation/GILO_V212_QUALITY_GATE.md) 的 D 组 26 条任务记录 27 次模型请求、51 个工具、1 次降级、176623/11280 输入输出 Token、P50/P95 3.14/6.48 秒。 [Gilo v3.1 Context](../evaluation/GILO_CONTEXT_V31_REPORT.md) 的八题旧评测 TTFT 为 1.49/1.87 秒、服务端可信最终结果 2.84/3.50 秒。旧版本、思考设置、数据集及统计边界不同，需要保留这些真实历史数字，不能纳入本次成对延迟差。

## 执行路径

```mermaid
flowchart TD
  U[用户主会话 / 既有入口] --> L[会话租约、权限、当前用户]
  L --> I[原 Intent Policy + Phase 2 决策对象]
  I --> P{执行路径}
  P --> F[Fast：闲聊、精确术语、明确业务事实]
  P --> A[Agent：训练分析、恢复、周期咨询]
  P --> W[Workflow：计划讨论、既有专业工作流]
  F --> C[本地术语或可信业务读]
  A --> B[任务感知 Context 与必要工具]
  W --> B
  B --> E[Evidence Judge / 有界补充事实]
  E --> M[模型与工具预算、Provider]
  C --> V[原输出校验及结构化呈现]
  M --> V
  V --> S[相同且有效租约才保存回答]
  W --> Q[既有草案与用户确认服务]
```

| 路径 | 判定与实际执行 |
|---|---|
| Fast | 闲聊及能力查询无需读取跑者或构造全量业务工具注册表。明确日期/区间的事实使用已有确定性查询，空记录为有效结果。完整匹配本地已启用词典单一别名的纯定义问题走本地回答和原 Validator，提供适用范围，不宣称检索文献 |
| Agent | 训练分析、恢复、比赛和多轮训练问题沿用 Phase 2 对象与事实策略。证据不足仍补充、澄清或降级。显式安全敏感表达不进入精确术语快速路径 |
| Workflow | 计划调整分析沿用专业保护路径、计划草案和周复盘工作流，正式写入采用原业务授权。Chat 路由没有新增计划写工具或自动修改正式计划 |

一般知识综合保持必要规则、RAG 检索。未新增分类模型或独立 Agent。词典专业审核限制沿用 Phase 1。

## 预算

| 配置 | 默认值及作用 |
|---|---|
| AGENT_MAX_MODEL_CALLS | 现有 4 次。OpenAI-compatible Gateway 的实际 HTTP 尝试、格式修复及重试共享上限 |
| AGENT_MAX_TOOL_ROUNDS / AGENT_MAX_TOOL_CALLS / AGENT_MAX_SAME_TOOL_CALLS | 保留原外层轮次、调用及单工具限制，Registry 增加物理执行额度 |
| AGENT_MAX_EXECUTION_SECONDS | 150 秒，服务取该值与会话租约时长减 2 秒的较小值。SDK timeout 随剩余时间收紧，逐 delta 检查截止，过期租约不能保存结果 |
| AGENT_MAX_RUN_INPUT_TOKENS | 256000，跨实际 HTTP 请求的保守输入估算预算 |
| AGENT_MAX_RUN_OUTPUT_TOKENS | 65536，按每次最大输出预留（含推理），超限发网络请求前失败 |
| AGENT_PARALLEL_TOOL_WORKERS | 默认 1，可配置 1 至 3。每进程只允许一个并行批次，没有可用槽时转回串行 |

原 Context Budget、Model Profile 输出上限、SDK connect/read timeout、重试次数和退避仍生效。预留 Token 属于预算，厂商 usage 属于观察。未知厂商计数保持未知。OpenAI-compatible Gateway 累计本轮各次响应的 prompt/completion/reasoning/cache hit/cache miss，记录实际请求次数以及模型请求耗时。

DeepSeek 官方文档确认 Chat Completions 的 thinking 开关、low/high/max effort 和原生工具思考链回传。原协议保留。显式安全敏感问题根据已有启用的 Gilo 思考配置使用分析预算。普通闲聊沿用非思考。通用 Provider dialect 不发送未经验证的 DeepSeek 专属参数。现有稳定前缀继续复用，缓存命中依实际观察。参考 [Thinking Mode](https://api-docs.deepseek.com/guides/thinking_mode) 和 [Context Caching](https://api-docs.deepseek.com/guides/kv_cache/)。

## 工具依赖、缓存和证据

- server/agent/preload_scheduler.py 只接受明确声明 independent_read 且在独立事实白名单中的工具，复核原 allowed_intents、read_only、requires_confirmation。连续、不同名的独立预载组成批次。默认串行同样批量合并结果，减少反复 Context 序列化。
- 白名单包括 Runner State、历史状态、近期训练、数据质量、通用训练规则。正式计划、今日评估、对象明细、依赖历史对比、RAG、Skill 和需确认工具保持串行。模型选择的工具轮依旧按原过滤及顺序执行。被 Skill 覆盖的原子调用仅生成对应 ID 的拒绝回执，绝不执行该工具。
- 并行入口要求独立 MySQL Engine。每个 worker 在自己的 Session 中读取同一个已鉴权用户的上下文副本。按请求顺序合并通过业务 Schema 的结果，失败使用原错误和数据缺口逻辑。只传递无内容 Trace handle，不传递请求租约回调、共享运行状态或数据库 Session。
- Registry 在查缓存前复核工具权限与参数，cache key 由 request id、owner id、intent、时间及规范化参数组成。默认参数与显式等价值可以复用，其他日期与对象仍可重新确定性查询。模型自由选择同名已成功工具仍受原 Validator 保护，明确不同区间的对比由现有确定性任务策略发起。成功的零记录可复用，失败和明确同步更新后的失效结果不缓存。可变数据复制避免污染，不跨请求共享业务数据。使用同一请求的数据快照，未添加全局数据版本索引。
- CoachAgentToolDependencies 在同一 Session 对同一用户和有效日期区间复用数据质量读。独立 Session 的快照不共享。静态工具 Pydantic JSON Schema 以模型类缓存，每次使用复制，缓存不含用户信息。
- Provider 只折叠完全相同的成功回执，保留不同结果、失败、警告、原生 Call ID 和科学引用。必要领域全部 SUFFICIENT 即停止自动补充，证据不足仍使用原受限 Evidence Judge/Reflect、澄清及降级。原 Validator 与必需警告保留。

## 可靠性

原 MySQL 会话租约、占位、行锁、幂等、旧任务保护、状态轮询和取消继续复用。新增绝对过期租约即使尚未被下一轮接管也无法保存迟到结果。网络超时和流式检查为合作式边界，阻塞的同步 SQL/SDK 不能承诺硬中断。外层绝对截止防止继续生成和过期持久化。尚无跨 Worker 全局 Provider 并发配额及真实负载证据，已有进程内限额与数据库租约作用域需区分。

并行默认 1。历史连接池压力已测出，独立事务在同步更新期间可能观察不同快照，且跨 Session 无法共享质量读缓存。独立 MySQL 语义一致性通过后，仍需真实负载和新鲜度测量才适合采用多 worker。

专业 AI plan、审批、独立周复盘服务保留各自先前工作流预算。普通 Agent 预算覆盖其作用域内 Gateway 和 Registry，所有独立服务及异步摘要统一上限仍未验证。

## 性能及验收

同一冻结 evaluation/coach_agent/cases_v1.jsonl 32 个公开虚构用例，各预热一轮后重复 5 轮，共 160 次。SHA-256 为 37d65ab77c233c42c694c92673a95db145d38ac87ed24c7a292426507be35bd6。Phase 0 d603974 与候选使用同一脚本、相同 Python 环境顺序执行。无外部 Provider 和用户数据库。

| 固定分组 | 基线 P50/P95 ms | 最终候选 P50/P95 ms | 双方通过 | 模型调用 / 工具回执（双方） |
|---|---:|---:|---:|---:|
| GENERAL_TRAINING_QUESTION | 100.935 / 105.348 | 9.886 / 11.074 | 45/45 | 45 / 45 |
| EXPLAIN_RUNNER_STATE | 88.352 / 121.337 | 12.251 / 13.332 | 45/45 | 45 / 135 |
| TODAY_RECOMMENDATION | 99.371 / 106.334 | 14.986 / 18.116 | 70/70 | 70 / 350 |
| 合计 | 99.330 / 108.747 | 13.046 / 17.537 | 160/160 | 160 / 530 |

离线 Agent P50 下降约 86.9%（初次候选 P50 10.873ms，最终复测 P50 13.046ms），主要来自静态 Schema 复用等本地工作。双方未出现不支持的事实、规则违反或禁止工具调用。固定集模型与工具回执次数相同。独立术语回归证明精确 VDOT 释义零模型、零工具。重复缓存回归证明同范围物理读取一次，其他范围仍允许读取。真实 Provider 和浏览器端到端下降 30%/15% 目标仍 UNVERIFIED，不能从离线时延外推。

重现：在各版本仓库根设 PYTHONPATH 为相应 checkout，执行候选 scripts/benchmark_gilo_execution.py --repeats 5，使用原用例及原评测 Runner。汇总只包含耗时、状态、数量、失败用例 ID 和用例集哈希。

真实 Provider 合成协议测试：deepseek-v4-flash 两次实际调用，共 1838 ms，累计 prompt 1372、completion 151、reasoning 109、cache hit 512 Token。真实第二次返回可信合成数字 8，reasoning_content 回传和 Call ID 配对成功。只发送公开虚构示例及合成工具 Schema。完整项目私有 Prompt 的真实 Gilo 同场景回归仍未验证。

| 验收项 | 状态和证据 |
|---|---|
| 固定事实与安全评测 | VERIFIED，160/160 |
| 实际 Provider 重试共享次数及累计预算 | VERIFIED（合成 transport），真实公开 DeepSeek 双轮通过 |
| 精确事实、纯术语、无资料与安全敏感路由 | VERIFIED（隔离），真实用户知识综合 UNVERIFIED |
| 独立并行、顺序合并、失败降级 | VERIFIED（真实隔离 MySQL + 合成故障），默认串行 |
| 权限、用户隔离、规范化签名、不同日期范围 | VERIFIED（隔离） |
| 租约绝对过期、迟到及多进程会话 | VERIFIED（独立 MySQL 与会话回归），线上容量 UNVERIFIED |
| 累计 Token/Provider latency | IMPLEMENTED，合成及真实公开验证，全生产链路仍 UNVERIFIED |
| 首 Token 与真实端到端前后对照 | PARTIAL，原生 Provider 事件可用，离线 P50/P95 已测 |

初次针对性回归发现 SDK timeout 对象无法被测试辅助 JSON 序列化。把该传输元数据排除出 wire body 序列化，保留原 reasoning_content 泄漏断言并新增 timeout 界限测试。最终完整回归 977 通过、96 跳过（150.82 秒）。独立 MySQL 20 通过、1 跳过（缺独立 CLI 目录，94.12 秒），含真实独立 SQL Session、两位虚构跑者统计一致、只读防护及原跨进程会话/记忆测试。最终预算专项 414 通过（14.96 秒）。补充明确同步失效结果后，缓存、训练工具和 Provider 专项 87 项全部通过（5.72 秒）。候选完整私有 Gilo Prompt、真实用户及生产验证均未执行。

## 开源与回滚

通用预算接口、只读依赖调度、静态 Schema/请求缓存、匿名 Trace 和合成评测工具可考虑开源。具体训练路由、私有知识、系统 Prompt、真实数据、运行日志和 Provider 配置保留私有。没有引入第三方知识资产、数据库表或新框架。可独立撤回本 Git 提交并使用 Phase 2 构建。新环境项可移除，旧版本忽略。未合并主分支、推送或部署。
