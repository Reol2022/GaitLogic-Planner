# AI Plan 输入与知识状态 P0

基线 `master@2cb80bdbaa96`。复用唯一主工作区。开始时已有 407 个 unstaged 与 726 个 untracked 路径，含 Web/Mobile 迁移及此前 P0。Reol Mode 采用 Strict 隔离回归，Forge doctor 确认既有 RAG 任务仍活动，正常 begin 被拒绝。本轮按 Git 基线独立审查现有输入契约与草稿持久化。

## 实际链路与复现

| 入口 | 修复前核查 | 修复后验收 |
| --- | --- | --- |
| 当前 Web / Mobile 向导 | 赛事名称已通过高级设置进入 payload；包括配速被硬编码为 true。由备赛切换到规律训练时只清距离，携带隐藏的旧赛事信息。两端的草稿卡没展示赛事名称或 RAG 降级。 | 高级设置提供配速选择。备赛字段只在备赛时显示并校验；规律训练 payload 清空赛事距离、名称、日期和成绩。assess 与 jobs 使用同一个确认快照。草稿卡显示保存的目标赛事与确切的降级提示。 |
| 已提交 Vue Web | 已有赛事名称输入和包含配速开关，assess 和同步生成拿到表单值。草稿已有赛事名位置，缺少 RAG 降级提示。 | 保留现有表单和同步路径，草稿显示知识缺失与不可用的不同提示；定时计划未知公里数显示为距离未估算。 |
| 后端生成与草稿 | Plan Context 主分支的 Prompt 契约缺目标赛事名称和配速布尔项。模型改名或省略名时按模型输出写草稿。只落盘 references，空引用无法分辨检索为空还是不可用。 | 正式 Prompt 契约与 Plan Context 均带名称和布尔选项。草稿以提交名称为准，未填写时为空。同步与异步从检索器持久化 `USED / EMPTY / UNAVAILABLE` 及引用，生成响应和详情回读提供状态。历史草稿的未知状态保持空值。 |

修复前，后端 6 个反例及当前 Web、Mobile 各 3 个反例失败。分别覆盖 Prompt 属性缺失、赛事名称丢失或改写、关闭配速后仍出现结构化配速、定时课表留空失败，以及两端映射和草稿绑定缺口。

[主提示词](../../server/services/ai_plan_prompt.py) · [保存与读取](../../server/api/routes/ai_plan.py) · [当前 Web](../../web/src/pages/workspace/ai-plan.vue) · [当前 Mobile](../../mobile/src/pages/workspace/ai-plan.vue) · [已提交 Vue Web](../../apps/web/src/views/AIPlanGenerator.vue)

## 配速、单位与兼容性

默认保持包含配速。关闭选项后，生成校验拒绝结构化配速目标、仍出现在专用配速字段中的建议及常见格式的数值配速指示。结构化课表可按距离安排，或使用纯定时分段。当缺少距离依据时，课程和周距离留空，草稿保留可校验的分段时长。设置日预算时，模型声明的纯定时时长与实际分段相符，并继续校验同日合计上限。既有结构化处方形状、正式应用确认和权限边界保持适用。

本轮以 `2.3.0` 标识内部生成契约，以免旧草稿缓存遮住字段修复。已有 `2.1.0`、`2.2.0` 快照仍可领取、生成，已生成历史草稿保持可读。状态与原始引用来自服务端检索。赛事名称进入生成模型的私有任务数据，检索器仍只接收受控目标类型、距离及训练条件。新增状态存于现有 job JSON，无新数据库迁移或发布版本变更。

[输出约束](../../server/services/ai_plan_constraints.py) · [生成与缓存](../../server/services/ai_plan_service.py) · [待发布更新](../更新历史.md)

## 验证

- 后端定向回归最终 175 项通过，隔离 MySQL 套件 49 项通过。额外定向复验 8 项通过，覆盖同步生成、异步任务、三种 RAG 状态、历史草稿状态空值、旧 `2.2.0` 待处理快照和定时草稿应用。检索结果和模型使用替身，训练知识语料本身的既有回归仍按正常测试运行。
- 根 Web 单测 27 项、Mobile 36 项通过，各含 4 个本轮测试。已提交 Vue Web 的 20 项定向测试通过，包含用真实 Vue 组件挂载检查请求透传与两种降级提示。三端类型检查通过。
- 当前 Web H5 和 Mobile 微信小程序均构建到临时输出目录并成功。Mobile 构建验证覆盖模板和打包，未运行微信真机。

## 工作区收尾

三项为 `IMPLEMENTED / VERIFIED / REVIEWED`。发布一致性检查 2 项通过、2 项失败，分别为根 Web 包版本差异和旧 `web/src/config/app.ts` 缺失。Forge L2 examination 执行成功，既有 RAG 任务因 HEAD 漂移、旧文档归属以及版本差异保留 `BLOCKED`。未替换旧任务或写入其凭证。更新历史写入 Unreleased，保留产品和各端版本。

Git 为 `master@2cb80bdbaa96`，零暂存，结束时 415 个 unstaged 与 729 个 untracked 路径。原有 Web/Mobile 迁移以及此前 P0 继续保留，未提交、合并、推送或部署。建议提交信息为 `fix(ai-plan): preserve race and pace choices and show knowledge fallback`。
