# AI Plan 评测基线

基线 `master@2cb80bdbaa96` 与当前未提交的根 Web/Mobile 客户端。执行日期 2026-12-29。所有案例使用虚构跑者或仓库自带测试夹具；没有在生产账户或正式课表上运行。外部请求限公开健康、OpenAPI 和发布元数据的读取。真实 Provider 生成和教练人工评审均未执行，本轮不授予计划质量验收。 [架构环境](AI_PLAN_CURRENT_ARCHITECTURE.md)

## 实际执行

| 检查 | 结果 | 证据边界 |
| --- | --- | --- |
| 后端 pytest，16 个文件 | **166 通过、16 跳过、2 失败**。两项失败都是在途前端迁移的发布契约，根 `web/package.json` 为 `0.1.0`，且旧安装路径 `web/src/config/app.ts` 缺失。首次 16 项跳过因未传显式 MySQL 测试 URL，见下一行补测。 | 覆盖输入/Prompt、输出/处方、日历、有限重试、缓存费用、RAG 2.0 与 Mobile API。Provider 用测试替身。结构化测试中的 SQLite 仅用于内存 JSON 往返夹具，服务端业务数据持久化通过下面 MySQL 验证。 |
| 独立 MySQL 8.0.46 的测试 schema | **27 通过**。只连接开发配置的 loopback MySQL 8.0.46，使用测试各自生成并清理的 `gaitlogic_test_ai_*` schema，既有业务 schema 未作为测试库。包括前一轮跳过的 16 个和重叠用例，结果不可直接相加。 | 真实 MySQL 数据库与 API/服务，模型和执行调度由夹具注入。用户隔离、缓存、额度、普通顺序防重、超时标记、应用与拒绝路径、并发重复应用、草稿篡改拒绝及故障事务回滚。没有模拟进程崩溃或竞争 claim，也未验证同一用户并发提交。 |
| 当前根 Web / Mobile 类型检查 | 两个 `npm run typecheck` 均通过。 | 编译类型检查。 |
| 当前根 Web 单测 | **23 通过**，`npm test`。 | 路由存在性、平台传输及基础回归，未操作真实浏览器三步流程。 |
| 当前 Mobile 单测 | 原 `npm test` 两次因 Vite 写临时配置触发 EPERM；用同一 `tests/**/*.spec.ts` 发现规则、Vitest 程序化入口关闭缓存和 HMR 后 **32 通过**。 | 交付脚本的原样运行仍有环境阻塞，替代执行覆盖原测试文件。微信真机、网络中断与刷新恢复未验收。 |
| 已提交 `apps/web` 定向单测 | **18 通过**，`AIPlanGeneratorFeedback.test.ts`、`aiPlanCalendar.test.ts`、`planContext.test.ts`。 | 同步 Web 的向导反馈、短末周、本地上下文表单行为；不等于生产端使用此构建。 |
| 六例合成对照、六距离 RAG 和异常差分 | 按下列实测结果。 | Python 执行真实 schema、validator、检索、Prompt 和重试编排。合成输出由脚本构造，重试的响应由测试替身给出。没有发送真实模型请求。 |

[发布契约测试](../../tests/test_release_version_consistency.py#L35) · [异步用例](../../tests/test_ai_plan_async_jobs.py#L159) · [MySQL 元数据、事务与快照](../../tests/test_ai_plan_personalization_mysql.py) · [额度与缓存](../../tests/test_ai_plan_quota.py) · [结构化示例](../../tests/test_structured_workout_plan.py) · [Web 向导测试](../../apps/web/src/views/AIPlanGeneratorFeedback.test.ts) · [Mobile 测试选择器](../../mobile/vitest.config.mts)

后端首轮复跑命令（在仓库根目录）：

```powershell
.venv/Scripts/python.exe -m pytest -p no:cacheprovider -q -rs --tb=short `
  tests/test_ai_plan_prompt.py tests/test_ai_plan_output_validation.py `
  tests/test_ai_plan_personalization.py tests/test_ai_plan_generation_feedback.py `
  tests/test_ai_plan_async_jobs.py tests/test_ai_plan_personalization_mysql.py `
  tests/test_ai_plan_export.py tests/test_structured_workout_plan.py `
  tests/test_rag2_integrations.py tests/test_rag2_source_governance.py `
  tests/test_rag2_knowledge_cards.py tests/test_rag2_context_hybrid_retrieval.py `
  tests/test_rag2_evidence_engine.py tests/test_rag2_evaluation_ablation.py `
  tests/test_mobile_api.py tests/test_release_version_consistency.py
```

MySQL 补测显式配置 `GAITLOGIC_AI_PLAN_TEST_DATABASE_URL` 到隔离 loopback（MySQL fixture 要求端口 3307 与数据库名 `gaitlogic_test_ai_plan*`），以同一 loopback 实例的 `MYSQL_*` 连接变量跑 async jobs、personalization MySQL、quota 三个模块。各 fixture 创建各自随机命名测试 schema。Mobile 替代命令在 `mobile` 目录执行：

```powershell
node --input-type=module -e "import { startVitest } from 'vitest/node'; await startVitest('test', [], { config: false, cache: false, run: true, include: ['tests/**/*.spec.ts'] }, { server: { hmr: false } });"
```

## 六组虚构跑者与运行结果

统一起点 2027-01-04（周一）。备赛案例比赛为请求末日；马拉松比赛放在第 20 周，观察 16 周窗口的边界。当前跑量和近期四周均量使用表中同一数字；有量案例在可行性函数注入 16 条记录的摘要、两段四周同量和缺恢复状态，新手空训练事实。默认强度、禁止双跑、要求结构化处方。此处的数值是测试条件。

| 案例 | 约束与可行性实测 | 人工构造样本通过情况 | 实际 RAG 结果（Top1；字符开销） |
| --- | --- | --- | --- |
| 首次半马，新手，无可信 PB 或设备 | 0 km、3 天、12 周。缺训练数据 / 恢复有限 / 缺成绩。 | 每周仅一条等量 E 课，仍为 `STRUCTURED_CHECKED`。 | 乳酸阈值有效性；+5,894 |
| 3000 m，14:02 → 12:40 | 22.5 km/周作约 90 km/月的合成近似，4 天、8 周。仅恢复有限；目标时间差 9.74% 未达 10% 提示规则。 | 同形稀疏课表仍通过；专项发展和比赛安排未验。 | 耐力决定因素；+5,640 |
| 半马 1:45 → 1:30 | 42 km、5 天、12 周。恢复有限 / 挑战目标；差 14.29%。 | 同形稀疏课表通过；目标可达性和专项跨度未验。 | 乳酸阈值有效性；+4,501 |
| 半马 1:12:32 → 1:10 | 90 km、6 天、12 周。恢复有限；3.49% 不触发固定提示。 | 同形稀疏课表通过；相比上一例验证层未体现不同训练习惯与目标。 | 同上且 Top4 完全相同；+4,501 |
| 全马 PB 2:54，长期专项 | 72 km、6 天、16 周，目标成绩留空。恢复有限 / 比赛在计划之外。 | 同形稀疏课表通过；缺专项衔接由人工复核发现，后续阶段未生成。 | Bosquet 减量综述摘要；+4,720 |
| 仅能训练 4 天，固定休息与分钟约束 | 规律训练，32 km、4 天、8 周；一三五休息，二/四/六/日为 35/40/70/45 分钟，偏好周六长跑。恢复有限 / 缺成绩。 | 只有距离且声明分钟、无配速时间依据的模板被拒；有独立配速区间的 4 日模板通过。取消长跑标签仍通过，带时间上限超出测试被拒。 | 强度分布对照；+7,036 |

六例都得到 `USED`、4 条引用和 5 张卡，字符增量是固定合成上下文下，从无知识到有知识的 Prompt 长度差。业务预期分别是完赛导向、3000m 专项、明确目标跨度、竞技负荷衔接、马拉松阶段规划、四天实际排课。样本有意将这些期待与数值合规分开。上述五组稀疏样本每个请求周仅有 1 次 3 km 跑，阶段名相同，未填赛事专项内容，故它们属于**有意的低质量校验探针**。最后一组以周二 4 km/24 分钟、周四 5 km/30 分钟、周六 LSD 10 km/60 分钟、周日 6 km/36 分钟构成 25 km 的合成课表，单段 RUN、E 区标签、355–365 秒/公里作为算术输入。示例是测试数据。 [确定性验证](../../server/services/ai_plan_constraints.py#L45) · [周统计](../../server/services/ai_plan_service.py#L410)

六个实际距离查询均走 `context-bm25v2-cards`：1500m 与 3000m 的 Top4 重合三条；5000m 与 10000m 完全相同；半马有阈值、减量和巡航间歇证据，全马有减量、营养和体系对照。设缺失 manifest 返回 `UNAVAILABLE`，有/无不可用 bundle 的 Prompt 内容相等，可继续沿现有生成协议。传入与服务调用相同形状的序列化 risk flag 对象也降为 `UNAVAILABLE`；同义字符串控制返回 `USED` 和 4 引用。此差分复现风险上下文引发检索失效。 [查询逻辑](../../server/services/ai_plan_knowledge_service.py#L74) · [检索上下文类型](../../server/knowledge_retrieval/context_retriever.py#L53) · [Plan 发送风险标记](../../server/services/ai_plan_service.py#L767)

## 边界与反例

| 注入 | 观察 | 验证层 |
| --- | --- | --- |
| 无历史、无设备、无 PB | 缺失警告，未拒绝请求；训练事实不被默认标记为设备实测。 | 可行性、上下文 |
| 比赛早于开始 / 比赛在开始后第 4 天 | 前者 `RACE_BEFORE_PLAN` error；后者 `SHORT_PREPARATION` warning。 | 可行性、日历 |
| 42 km 自述与 17 km 记录摘要冲突 | `MANUAL_VOLUME_DIFFERS`，保留来源，仍可生成。 | 可行性 |
| 历史强成绩、近期较慢与未来比赛同时出现 | 180 天前条目保留为峰值候选；12 天前条目进近期候选，未来被过滤；`verified_current_vdot` 保持为空，配置 VDOT 仅标为用户配置。 | 跑力投影 |
| 新手每周跳升 3 → 45 → 90 km 且 E 课用 220–225 秒/km | **通过生成校验**，`STRUCTURED_CHECKED`。没有将此反例应用为正式计划。 | 生成层，非应用规则 |
| 每周一条 Rest、0 km | **通过生成校验**，`STRUCTURED_CHECKED`。 | 生成层 |
| 放到固定休息日 / 日时长超上限 / 缺课的结构 | 各自 `CONSTRAINT_VIOLATION`。 | 生成层 |
| 仅改赛事名称及是否配速 | 主分支 Prompt 字符串完全相等。 | Prompt 组装 |
| 三种草稿状态的同条件成功任务 | 用假 Session 返回已命中查询的 job，三种草稿 `draft`、`accepted`、`rejected` 均被缓存函数返回。 | 缓存投影差分，数据库普通命中另有 MySQL 用例。 |
| 模型连续两次返回 length / 两次空 schema / 第一次乱 JSON 后合法 | 分别 `OUTPUT_TRUNCATED`、`OUTPUT_SCHEMA_INVALID`、成功；各两次替身调用。独立已有测试覆盖真实约束违规不重试和两次用量汇总。 | Fake Provider + 真实编排 |

上表反例无需数据库即可重跑。构造 `AIPlanGenerateRequest`，每周一条合法日期、固定 `phase_name`、真实对应的 `planned_distance_km` 合计、非空 `focus_note`、`risk_notes`、顶层 `prescription_version="1.0"`。在非 Rest 行上写 `structured_workout={"name":"Synthetic","steps":[{"kind":"RUN","end":{"kind":"DISTANCE","meters":3000},"intensity_zone":"E"}]}`，无分钟约束时不填声明时长；周间跳升探针只改变每周米数与合计，并加 `PACE_RANGE` 的 220/225；全 Rest 探针去掉结构并填 0。以 JSON 串调用 `validate_generated_plan` 并读取 `prescription_validation.status`。RAG 直接调用 `retrieve_ai_plan_knowledge`，有/无知识都用同一 `PlanContextRead`，比较 `build_ai_plan_user_prompt` 字符长度。Provider 失败替身可复用现有 `test_ai_plan_generation_feedback.py` 中的 mock。 [合约夹具](../../tests/test_ai_plan_personalization.py#L16) · [失败与重试测试](../../tests/test_ai_plan_generation_feedback.py#L81) · [跑力候选规则](../../server/services/runner_ability_assessment.py#L47)

## 尚需评测

真实 Provider 的六组生成、真实 usage/费用/延迟与 RAG A/B 尚未做。教练评审阶段安排、剂量变化、训练配速与当前能力、实用性、训练哲学一致性也未做。已发布的 RAG 留出集指标属于知识检索和证据任务；不能替代这些结果。未验生产端部署 SHA、RAG 实际配置、同步源鲜度、真实客户端预览与确认、进程重启后的任务完整恢复。后续要在冻结输入和同配置下记录原始输出摘要、失败分布及独立审核评分。 [RAG 对照](../rag/evaluation/results/rag-2.0-ablation-report.md) · [下一版本验收](AI_PLAN_V2_PROPOSAL.md)

## RES 工作区收尾

使用同机 Forge Stack `0.3.0`（仓库 `main@0a334e8`，`git describe` 为 `v0.3.0-2-g0a334e8`）与 Reol Model v0.2，按 Explore / Large 审查。Doctor 确认单一主工作区，活动 RAG 任务 `task-20261223072656-0a5e0411` 存在，HEAD 与旧任务基线漂移，并报告 Web 版本不一致、旧校验和审查过期。正常 `begin` 被同一活动任务阻断，以 Git HEAD/初始工作区状态作为本轮文档基线。

安装版本的 L2 `examine` 读取 docs 模块成功，因保留旧任务，仅抑制工具的 examination 报告落盘。交付门禁仍为 `BLOCKED`，状态检查确认旧任务未拥有本轮文件，旧验证和审查凭证为 `STALE`，旧任务要求的开发记录及 changelog 在其归属范围内缺失。本轮只交四份审查文档，作为独立开发记录。未修改面向用户的功能，不新增 Unreleased 条目、不升版本。生产与本地的后端声明版本一致，部署 SHA 未确认。

Git 主分支 `master`、HEAD `2cb80bdbaa96`，零 staged。初始有 396 个 unstaged 文件与 719 个 untracked 文件，结束为 396 个 unstaged 与 723 个 untracked。仅增加四个审查文档；无新分支或额外 Worktree。审查文档 `IMPLEMENTED / REVIEWED`，可重复的定向验证结果见上文，生产计划质量未验收。下一阶段方案 `AWAITING_APPROVAL`，旧 Forge 活动任务仍 `BLOCKED`。本轮无 commit、merge、push、release 或旧任务 close 操作。建议独立文档提交信息为 `docs(ai-plan): audit architecture and define v2 baseline`。
