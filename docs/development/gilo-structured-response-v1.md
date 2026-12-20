# Gilo Coach Experience Phase 1 — Structured Response

> 本文记录阶段开发及隔离验收时的状态。已纳入 v0.17.0，生产启用状态详见 [v0.17.0 发布说明](../release/v0.17.0.md)。

状态：开发候选，未发布。基线 `0.16.8 / d603974ec6fefb04af6cbdfeb5e7313cb0410f29`，隔离分支 `codex/gilo-coach-experience`。应用版本沿用已发布的 0.16.8 标识，结构化协议单独标记 1.0。完整六阶段验收与正式版本号留待集成发布评审。

## 1. 现有机制与设计

复用 CoachAgentQueryService、AgentContext、工具结果、Canonical Evidence、KnowledgeReferenceCatalog、ConversationService 的 response_metadata_json、SSE 以及现有周复盘草稿确认流程。结构化内容是当前请求上下文的确定性投影，附加在已校验的文字回答之后。该路径不会额外调用 LLM，也不会写入训练计划。

```mermaid
flowchart LR
 A[已校验 Answer] --> B[Presentation Builder]
 T[当前请求 owner-scoped Tool Results] --> B
 E[Canonical Evidence] --> B
 K[已绑定知识引用] --> B
 G[版本化术语字典] --> B
 B --> P[Presentation 1.0]
 A --> S[原消息 content]
 P --> S2[response_metadata_json]
 S --> F[既有 final SSE / JSON / Timeline]
 S2 --> F
 F --> W[Web / Mobile]
 W -->|追问| M[主会话 · 原 client_turn_id / source ref]
 W -->|打开方案| H[现有自适应周复盘页面重新读取]
 H --> C[既有用户确认与服务端校验]
```

## 2. Additive contract

原有 CoachQueryResponse.answer、CoachMessageRead.content、warnings、limitations、knowledge_references 与历史接口不改变业务含义。新增：

```json
{
  "answer": "本周累计 12 公里。VDOT 可用于理解训练配速。",
  "presentation": {
    "schema_version": "1.0",
    "blocks": [
      {
        "type": "training_volume_chart",
        "id": "volume-days",
        "title": "实际跑量趋势",
        "evidence_ref": "synthetic-canonical-id",
        "source_kind": "deterministic",
        "source_label": "实际训练统计（完训记录）",
        "range_start": "2026-12-14",
        "range_end": "2026-12-19",
        "rows": [
          {"label": "2026-12-14", "metrics": [{"label": "距离", "value": 5, "unit": "km"}]},
          {"label": "2026-12-19", "metrics": [{"label": "距离", "value": 7, "unit": "km"}]}
        ]
      }
    ],
    "term_annotations": [],
    "suggested_questions": [
      {"id": "period-intensity", "question": "分析 2026-12-14 至 2026-12-19 的关键课和强度分布"}
    ],
    "actions": []
  }
}
```

上例全部为合成数据。服务端唯一数据投影入口为 `server/services/coach_presentation.py`，Schema 在 `server/schemas/coach_presentation.py`。前端共同解析器和单位渲染器在 `mobile/utils/coachPresentation.ts`（Web 直接共享）；两端只使用受控模板、文本节点及数值样式，不接受 HTML、JavaScript、SQL 或任意 URL。未知 block 安全忽略；未知 schema 版本或损坏的持久化扩展回退到原始文字。旧消息字段仍可直接读取，无需回填。仅新消息持久化 presentation。

### 组件目录与条件

| 类型 | 数据来源/展示限制 |
|---|---|
| metric_card | 已通过 owner-scoped 工具调用及范围校验的训练记录/总量；没有实际数据则不显示 |
| metric_comparison | 当前及对比区间存在各自证据，等长且不重叠，正文包含对应总量 |
| training_volume_chart | 已完成活动记录按日聚合，范围、唯一 record_ref、完备性及总数一致；不补造缺失日期 |
| training_splits | 复用 workout_intelligence 的 verified additive segments，与选中活动和成功工具调用绑定；raw category rollup 不得渲染为圈数 |
| evidence_card | 当前正式课表的 Canonical Evidence；标明它是计划证据，建议仍以正文为准 |
| knowledge_citation | 已经由 RAG 绑定的正式引用，附现有 source registry 作者、资料版本及适用限制，未知作者如实显示 |
| warning_card | 既有风险提示；客户端沿用风险展现位置，避免重复显示 |
| training_proposal | 显式 owner-scoped adaptive_proposal context_ref、当前已有 pending_approval 草案，显示只读版本和导航动作；不生成新方案或自动执行 |

可能因为上下文压缩、未确认分段、指标缺失、范围冲突或证据不一致而拒绝某些组件。当前数值冲突利用既有 Agent validator 及对总跑量的确定性数字检查，尚未实现任意自然语言 claim 与数值行的全语义蕴含验证。

### 追问

规则按本次任务、实际范围、正文是否已解释以及活动 ref 筛选 0–3 条，绝对日期优先，不请求额外模型。点击向永久主会话发送正常 user message：

```json
{
  "client_turn_id": "synthetic-turn-001",
  "message": "分析 2026-12-14 至 2026-12-19 的关键课和强度分布",
  "follow_up": {"message_id": "source-message-id", "question_id": "period-intensity"}
}
```

数据库验证 source message 属于当前用户、为已完成且未删除的 assistant，question ID 和问题必须完全匹配并保留在 user 消息元数据。主会话锁、幂等、取消、旧租约保护沿用原实现。同一 client_turn_id 不得改写新记录的 context_ref 或 follow_up。历史旧请求未保存上下文引用时维持原有回放行为。

### 术语

`server/coach_glossary.json` 内部 38 项原创简明释义及稳定 source_id，含中英文名称、别名、类别、适用条件、误解、版本和状态。确定性匹配处理最长优先、重复术语、ASCII 边界及 code/link 保护；单字母配速需要“配速”或“跑”等明确语境。Web 和 Mobile 在安全文本节点上提供交互；不把匹配视为真实本轮 RAG 引用。通用释义不包含任何用户指标。该版本通过工程字段及词典匹配审查，运动科学专家逐条审阅状态 UNVERIFIED，真实文献引用仍以本轮 RAG 为准。

### SSE 与恢复

保持 existing stage、keepalive、error、cancelled、final。新增 answer（仅在服务端已完成校验并提交消息后发送），只包含 conversation_id、message_id 与 content；随后 final 携带 presentation 完整快照。旧客户端忽略新增事件。新客户端按当前会话把 answer 写入原占位，重复事件覆盖，不追加新消息；final/刷新/断线状态核对均由已存储的消息提供。移动端使用原 JSON 和 status poll，冷启动可读取 timeline active_turn_id；不伪装上游 token 流。结构化内容的网络事件与正文顺序可验证，但服务端需先构造并提交完整快照，不能宣称实现了生成中逐 token 正文或跨独立组件的异步生成。

## 3. 数据、权限与回滚

无数据库 DDL 或数据迁移。使用既有 JSON 字段、现有 owner scope 与训练调整草稿流程。新增提案 context_ref.kind=adaptive_proposal 仅展示当前用户明确引用的已存在草案，按钮打开现有 /adaptive-weekly-review 与移动每周复盘页面，审批依旧由业务端检查版本、状态、范围、快照、用户及确认。历史快照不是执行许可。Phase 1 不修改计划产生策略。MCP 响应和工具契约未修改。

回滚可撤回本阶段 Git 提交并重新构建前后端；原回复文本、用户标识、序号和已有元数据均保留。旧服务可能无法反序列化已存储的未知 presentation 元数据并使用严格 DTO 回放；生产回滚前必须验证旧版本 _result_from_message 对额外字段的兼容，必要时仅对旧服务读取时忽略 presentation/follow_up 等附加字段，不删除业务记录。本阶段尚未部署。

开源可评估通用 schema、白名单渲染、术语匹配、合成测试。私有词典内容及审核记录、跑者数据、具体证据、核心训练决策、真实系统提示和配置仍属私有。第三方作品没有复制，来源列表沿用已有知识库，原创释义需专家复核后方可称审核完成。

## 4. 本阶段验收记录

| 验收项 | 状态 | 可复现证据 |
|---|---|---|
| 普通问答、已存储文本、未知组件与版本 | VERIFIED（隔离） | tests/test_coach_presentation.py；CoachStructuredResponse.test.ts |
| 合成训练分段、周跑量图、来源 ID 及日期/单位 | VERIFIED（合成） | tests/test_coach_presentation.py；实际业务统计由原工具读出 |
| 追问主会话、来源对象、跨用户拒绝、幂等 | VERIFIED（合成 + 独立 MySQL） | tests/test_coach_presentation_mysql.py |
| Web 正文先行/重复事件、刷新、断线确认 | VERIFIED（合成浏览器和组件） | tools/gilo_phase1_smoke.cjs、CoachAgentView.test.ts |
| 科学来源卡与 38 项术语 | IMPLEMENTED；工程回归 VERIFIED；专业逐条审阅 UNVERIFIED | server/coach_glossary.json、原知识来源目录、组件测试 |
| 自适应草稿只读卡/现有审批跳转 | IMPLEMENTED；现有业务授权复用；针对真实草案的全链路交互 UNVERIFIED | 显式 adaptive_proposal 引用、owner scoped 读取、前后跑量快照、现有审批路由 |
| Mobile 语义一致性 | VERIFIED（SFC/TypeScript、jsdom 和共享协议）；原生 Android/微信设备 UNVERIFIED | npm run verify、npm run test:components |
| 真实 DeepSeek Provider | VERIFIED（公开、合成 JSON 指令 + 候选投影）；候选完整私有 Gilo Prompt BLOCKED | 已验证官方 API；自动审批拒绝候选私有 Prompt 请求，公开合成指令无需发送项目私有提示 |
| 生产上线/真实跑者验证 | UNVERIFIED | 未部署、未使用真实账号或训练记录 |

- 基线 P 的隔离回归 949 通过，93 跳过。延续同一套件候选 955 通过、93 跳过（236.05 秒），其中离线条件下依赖独立数据库或外部服务的项仍须单列；随后独立 MySQL 随机库执行 13 项全部通过并清理。额外加载本机隔离 MySQL 的自适应审批、检查点与 AI 计划反馈回归共 42 项通过。最后补充草案快照防护后，相关后端集合 53 项通过。
- Web TypeScript 检查、生产构建均成功，49 个组件/API 测试文件中的 247 项通过。保留第三方打包体积警告与既有组件 stub 警告。
- 移动端非原生 SFC/TypeScript 检查、74 项逻辑测试、40 项 jsdom 组件测试通过。
- 已构建 Web 在桌面 1440×900 和移动 Web 390×844 浏览器均验证可点击术语、真实渲染合成跑量、隐藏未知块、追问来源、重复 answer 事件幂等、刷新恢复。截图在仓库外，只含合成训练数据。原生客户端没有执行设备验收。

### 性能前后对照

| 测量 | 基线 | 候选 | 解释 |
|---|---:|---:|---|
| 200 次本地序列化 p50 | 0.005 ms | 0.354 ms | 后者包含结构化投影，不是请求端到端时间 |
| 200 次本地序列化 p95 | 0.007 ms | 0.511 ms | 预热后同一合成周数据；不额外调用模型 |
| 单次 DeepSeek 官方 API | 5234.99 ms | 3732.96 ms | 基线使用原系统指令；候选改用公开合成 JSON 指令，提示长度不同，不可用于证明速度提升 |
| 输入/输出 Token（单次） | 1748 / 441 | 355 / 199 | 指令差异导致数字不可横向评价 |
| 候选真实模型回复后的首次术语投影 | — | 12.72 ms（3 个术语，无数据图） | 包含首次加载字典开销 |
| 每轮新增模型调用 | 0 | 0 | 投影、推荐追问、术语均为确定性规则 |

尚缺同一真实 Gilo Prompt、相同网络和模型下的多次端到端测量，以及真实用户数据质量和原生设备验收。不可从两次不同提示的 Provider latency 宣称性能提升。

## 5. 后续集成检查

1. 候选完整私有 Prompt 的真实 Provider 验证，获得单独授权后执行合成用例。
2. 运动科学专业审核词典与各条来源关联；未获许可的知识摘录不公开。
3. 以真实但经授权、脱敏的训练场景做分段、周比较、真实草稿操作，以及无源数据的失败案例，验证前端不会误导用户。
4. Android/微信原生构建、触控、恢复、弱网及无障碍。
5. 在后续阶段通过结构化教练决策契约补齐建议动作的语义一致性校验。
6. 在上线评审时明确 schema 兼容窗口、回滚兼容和生产授权；本次无上线、无合并主分支、无推送。

本阶段工程提交可以独立回滚。验收状态按表逐项保留，不以合成结果替代生产或真实用户验证。
