# AI Plan 当前架构

审查基线为 `master@2cb80bdbaa9666a3797a9206dc150c9442399127`。后端、RAG、`apps/web` 和 `packages/shared` 按该提交及本地实际文件核对。根目录 `web`、`mobile` 是已存在的未提交迁移，以下单独标注。后端 Product、FastAPI、MCP Product 均为 `0.18.0`，MCP Server 为 `0.18.0-facts-v3.4-quality`。已提交根 Web 与 `apps/web` 为 `0.18.0`，移动端已提交包及旧环境常量为 `0.1.0`。迁移中的根 Web 和 Mobile 包均为 `0.1.0`，旧 Mobile 环境文件路径已被迁移。生产公开健康检查返回 `200`、`status=ok`，公开 OpenAPI 返回 `0.18.0` 且列有 AI Plan jobs。公开 manifest 路径返回 HTML 或 404，生产 SHA、客户端构建、模型设置、RAG 索引和 Gilo 运行配置均未得到验证。 [版本治理](worktree-policy.md) · [产品版本](../../pyproject.toml#L7) · [MCP 版本](../../server/mcp/catalog.py#L2) · [生产 OpenAPI](https://gait.reol2020.cn/api/openapi.json)

## 入口和实际分支

| 入口 | 调用方式 | 状态恢复与预览 |
| --- | --- | --- |
| 已提交 Vue Web `apps/web` | 路由 `/ai-plan` → `AIPlanGenerator.vue` → `POST /context/assess` → 同步 `POST /generate` | 完成后按 ID 读详情。超时/5xx 最多查四次历史草稿，按时间窗猜测结果，未绑定 job ID。提供日历、明细、导出、拒绝及应用前规则预检。 |
| 当前根 Web `web/src` | Today / Tools / Onboarding → `/pages/workspace/ai-plan` → 三步表单 → assess → 异步 jobs | 持续轮询当前 job，回页查询 latest 并恢复未结束状态。草稿列表、风险、周统计、课程文本、导出和应用。 |
| 当前 Mobile `mobile/src` | 同路径与向导，独立页面与表单副本 → 同一 jobs API | 任务与草稿均在服务器可重读。页面隐藏停止轮询并清空表单等临时状态，返回重载。已提交旧 Mobile `mobile/pages/workspace/ai-plan.uvue` 同样走 jobs；源码可用 `git show HEAD:mobile/pages/workspace/ai-plan.uvue` 核对。 |

[已提交 Web 路由](../../apps/web/src/router/index.ts#L105) · [Web 同步请求](../../apps/web/src/api/aiPlan.ts#L13) · [Web 轮询草稿回退](../../apps/web/src/views/AIPlanGenerator.vue#L736) · [当前 Web 页面](../../web/src/pages/workspace/ai-plan.vue#L318) · [当前 Mobile 页面](../../mobile/src/pages/workspace/ai-plan.vue#L256) · [前端迁移记录](unified-v71.md)

## 请求到正式训练

```mermaid
flowchart TD
    U["Today / Tools / Onboarding 或 Web /ai-plan"] --> I["AIPlanGenerateRequest · GET context / POST context/assess"]
    I --> A["FastAPI get_current_user · 登录代入 user_id"]
    A --> B["build_plan_context · 已记录事实、自述、约束、偏好、可行性"]
    B --> S["同步 POST generate · 查缓存、额度，提交 running job"]
    B --> J["异步 POST jobs · 缓存或防重复，提交 pending job"]
    J --> W["进程内 daemon 线程 · 独立 Session · 更新 running、重建上下文"]
    S --> R["retrieve_ai_plan_knowledge · 整份草稿检索一次"]
    W --> R
    R --> P["system prompt + 计划契约、PlanContextRead、知识包"]
    P --> M["call_ai_model · 兼容 SDK 一次完整 JSON，可整份重试一次"]
    M --> V["validate_generated_plan · 日历、约束及分段算术"]
    V -->|通过| D["save_draft · success、额度与草稿同事务"]
    V -->|拒绝| E["回滚草稿/额度 · failed job"]
    D --> H["GET drafts/id · 从保存的请求、输出与草稿行投影"]
    H --> C["用户确认 POST apply · 规则、归属、锁、原输出核对"]
    C --> T["同一事务写 Cycle、Block、Workout、Log 及 accepted"]
    T -->|activate=true| X["activate_cycle · 生命周期检查，和应用一起提交"]
    T -->|activate=false| Q["正式周期处于 draft"]
    X --> Y["今日 / 训练日历 · 按当前用户、周期和日期读取"]
```

- **认证与输入**。路由由 `server/main.py` 挂载于 `/api`，AI Plan 路由前缀为 `/ai-plan`。依赖验证登录令牌并查有效账户。context、assess、额度、任务、草稿、导出、应用和拒绝均从依赖取 `current_user.id`。请求 schema 不提供归属字段，读取和工作线程查找都按用户过滤。 [依赖](../../server/api/deps.py#L15) · [路由注册](../../server/main.py#L116) · [请求模型](../../server/schemas/ai_plan.py#L14) · [jobs 与 drafts API](../../server/api/routes/ai_plan.py#L53)
- **上下文与检索**。`build_plan_context` 在 assess、两条生成入口都调用，根据近 56 天完成日志、Runner State、近期恢复、周期、配速档案和候选成绩分层。生成在缓存判定后才检索。同步使用提交时建立的上下文，异步线程重新取当时的设置、偏好和事实，再拼 prompt。检索查询使用受控目标和偏好，私有 Plan Context 发给生成模型。 [上下文](../../server/services/ai_plan_context_service.py#L134) · [同步入口](../../server/services/ai_plan_service.py#L591) · [线程执行](../../server/services/ai_plan_service.py#L730) · [知识查询](../../server/services/ai_plan_knowledge_service.py#L33) · [Prompt 组装](../../server/services/ai_plan_prompt.py#L166)
- **事务与失败**。同步先提交 running job，异步先提交 pending。成功时 job 输出与 token 用量、额度和草稿一起提交。已捕获的异常回滚，再另写 failed。提交额度检查可能先创建当日额度行。线程启动失败有恢复分支，执行的设置/Pydantic/上下文/Prompt 构建在主要 try 之前，失败可留 running 至后续查询。任务读接口与后续提交机会性标记超时任务 failed，没有持久队列、租约、自动领回或断点续跑。应用前的规则评估可以独立提交审计记录，正式写入另开边界。 [额度与缓存](../../server/services/ai_plan_service.py#L85) · [保存草稿](../../server/services/ai_plan_service.py#L550) · [执行与恢复](../../server/services/ai_plan_service.py#L712) · [应用入口](../../server/services/ai_plan_service.py#L942)
- **正式应用与展示**。`_apply_draft_transaction` 锁用户与草稿，核验状态、日期、逐课关键字段和原始输出；按 block name 建周块，同日生成 session index；为 PlannedWorkout 创建未开始日志。默认可仅保存正式未启用周期。保存并启用使用 `complete_current_cycle=False`，已有启用周期或与已完成周期重叠时拒绝，应用事务回滚。以后还可用周期生命周期接口单独启用。今日读取计划及完成情况，日历按当前用户、活动周期或显式筛选展示。 [正式应用](../../server/services/ai_plan_service.py#L957) · [周期启用](../../server/services/training_cycle_lifecycle_service.py) · [今日 API](../../server/api/routes/planned_workouts.py#L163) · [日历 API](../../server/api/routes/training_calendar.py#L12) · [当前 Web 今日](../../web/src/pages/today/index.vue) · [当前 Mobile 训练页](../../mobile/src/pages/training/index.vue)

## 数据与变更边界

| 数据 | 写入与用途 |
| --- | --- |
| `AIPlanJob` / `ai_plan_job` | 用户、状态、模型、输入快照、哈希、输出 JSON、token、错误和结束时间。输入存表单、上下文、偏好与部分模型设置；输出存周数组、结构化处方及检索引用。 |
| `AIPlanQuota` / `ai_plan_quota` | 用户与上海自然日唯一，扣费语义为成功生成计数，失败的 Provider 费用与产品次数是两项指标。 |
| `AIPlanDraft` / `AIPlanDraftWorkout` | 草稿与按 `sort_order` 排序的课程；草稿状态为 draft、accepted、rejected。预览从 job JSON 回补结构化处方、周验证结果、Plan Context 和 RAG references。 |
| `TrainingCycle` / `TrainingBlock` / `PlannedWorkout` / `WorkoutLog` | 真实业务实体。应用时将结构化处方复制到正式课程，草稿拒绝只写草稿状态。正式课程还可通过已有的独立编辑或 Proposal 路径调整。 |

[ORM 模型](../../planner_core/database/models.py#L1762) · [草稿 ORM](../../planner_core/database/models.py#L2011) · [草稿详情投影](../../server/api/routes/ai_plan.py#L101) · [结构化处方投影](../../server/services/ai_plan_service.py#L453)

普通同用户、同请求的 pending/running 防重复为先查询再插入，哈希索引非唯一，任务执行没有独占 claim。成功复用查最近 24 小时有草稿的同指纹成功任务，命中时略过成功额度计数。它没有按草稿状态过滤，仍可能返回已拒绝或已应用草稿。异步任务原始快照与执行时实际输入可以漂移，应用还原的是提交时快照；原始设置哈希也未覆盖完整 Profile、Prompt 或语料版本。查询时超时标记与慢线程未使用同一状态机的原子终态转换。同步接口与异步接口应共同纳入幂等设计。这些并发分支为源码判断，常规串行去重和并发重复应用实测见评测基线。 [缓存过滤](../../server/services/ai_plan_service.py#L138) · [job 提交](../../server/services/ai_plan_service.py#L816) · [ORM 索引](../../planner_core/database/models.py#L1762) · [评测基线](AI_PLAN_EVALUATION_BASELINE.md)

## 证据范围

Gilo 与 AI Plan 共用项目的部分设置、Profile、Provider 异常分类和训练领域代码。Gilo 的 Chat Gateway、工具上下文、已确认跑者记忆与 RAG 有独立的执行路径；从 Gilo 对话或 Weekly Review 生成的局部变更提案，与新建整周期草稿是不同对象和权限流程。生产公开契约可见 `/api/coach/*`、`/api/mobile/*`、`/api/weekly-reviews/*`、`/api/training-knowledge/*`。端点存在只证明 API 契约，未运行已认证对话、RAG 检索和前端部署实测。 [生产 OpenAPI](https://gait.reol2020.cn/api/openapi.json) · [Gilo Gateway](../../server/agent/providers/openai_compatible.py#L255) · [Gilo Context](../../server/agent/training_context_builder.py#L148) · [Weekly Review / Proposal 路由](../../server/api/routes/weekly_reviews.py#L235) · [质量审查](AI_PLAN_QUALITY_AUDIT.md) · [下一版本方案](AI_PLAN_V2_PROPOSAL.md)
