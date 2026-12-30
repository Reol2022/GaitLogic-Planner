# Gilo 训练规划第一阶段

按 [集成审查](GILO_TRAINING_PLANNER_INTEGRATION.md) 实施草稿闭环。基线为 `master@5d2ce3262ce9`，复用主工作区。使用 Reol Model / RES 的 Strict 验证范围，Forge Stack 0.3.0 的正常 `begin` 仍被进行中的 RAG 任务阻塞，保留该任务的状态。工作期间工作区另有 AI Plan 预览、校验与其他在途修改，交付时应按实际改动块区分。

## 实现与边界

- 鉴权后的 Gilo 对话认领回合后，明确的第一人称整周期创建请求在咨询问答前送入草稿 workflow。规则型解析识别常见中文创建命令、起止日期、距离与目标成绩、周数、周跑量、训练天数、固定休息和长跑偏好，按现有产品时区 `Asia/Shanghai` 计算跨年。已记录周跑量优先从 Plan Context 提取；确认的固定休息偏好可从本人 Runner Memory 读取。缺关键字段时发起针对性澄清，确认的连续对话可补充；复杂时段与课型限制由训练中心结构化表单处理。 [入口](../../server/services/coach_conversation_service.py) · [需求解析和受理](../../server/services/gilo_training_planner.py)
- 独立开关 `GILO_TRAINING_PLANNER_ENABLED` 默认关闭，且依赖 `COACH_AGENT_ENABLED`。服务端传入已鉴权的 owner 与消息 ID。复用 AI Plan 的配额、规范输入去重、已有缓存、后台任务、检索及校验。新任务在现有 input JSON 保存回合关联，任务来源不参与计划指纹；完成的回合回复和对话历史保留该任务 ID。数据库结构无变化。 [异步受理](../../server/services/ai_plan_service.py) · [对话消息](../../server/schemas/coach_conversation.py)
- 已提交 Web 客户端、在途根 Web 与 Mobile 都从同一 job ID 打开训练中心，后者继续使用现有 job 和 draft 详情查询。尚在生成时可查进度，成功后打开同一草稿。模型的工具注册表和直接 Coach Query 权限继续保持只读，Gilo 无正式计划应用调用。应用使用训练中心现有确认和保护。 [Web 入口](../../apps/web/src/views/CoachAgentView.vue) · [共享草稿](../../server/api/routes/ai_plan.py) · [Mobile 训练中心](../../mobile/src/pages/workspace/ai-plan.vue)

## 隔离验证

- 原冬训请求按产品时区固定 2026-12-30，循环至 2027-02-28，目标半马 `1:10:59`、9 个计划周。回归在本机隔离 MySQL 8.0.46 随机测试 schema 通过真实 FastAPI SSE、会话持久化、AI Plan 后台 worker、结构化校验、草稿详情和日历 API。身份和训练记录为合成测试数据，模型输出及 RAG 返回注入测试替身，未发外部模型请求。
- 校验同 turn 重放及新 turn 相同需求共用一个任务与一份草稿。训练中心列表和详情可读取同一草稿（19 条课次），对话历史引用一致，其他账号读取任务、草稿或对话返回 404。确认前比较原正式日历 API 和数据库中的周期、训练块、计划课、日志与写入提案，结果完全一致。 [回归](../../tests/test_gilo_training_planner.py)
- 组合后端回归 101 通过，包含 Planner jobs、Gilo 会话与分类、automation、RAG 集成。末次规划路由收紧后，第一阶段专用回归复跑 8 通过。两个定向 Web 组件套件共 19 通过，验证对话按钮打开对应 job、训练中心展示该草稿且没有重复发起生成。三套前端类型检查通过。
- 真实 Provider 生成质量、浏览器/小程序真机与生产运行尚待验收。Planner 任务取消、对话式 Patch 与新增审批合同属于后续阶段；当前 Gilo 的回合取消不负责取消已经受理的 Planner job。

## 交付

阶段状态为 `IMPLEMENTED / VERIFIED / REVIEWED`。开发记录为本文，公开功能变更已归入 [待发布记录](../更新历史.md)。本阶段未升版，产品与服务端为 0.18.0。根 Web 0.1.0 与 Forge 产品基准的既有差异仍需在发布前对齐。收尾时唯一工作区无暂存，合计 420 个未暂存改动和 746 个未跟踪文件，包含其他在途任务。无新分支或 Worktree，未提交、合并、推送或部署。建议提交信息 `feat(gilo): create shared AI plan drafts from conversation`，提交范围需排除其他在途修改。
