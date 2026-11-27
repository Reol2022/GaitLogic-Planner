# Gilo v2：专业训练分析

## 基线与根因

基于本地 master `96f32d4`，在独立功能分支开发。此次复盘使用用户描述的失败场景加公开合成输入，没有调取私人聊天或设备数据。

- `required_facts_policy.py` 原本已有单日短路径，但仍读取周期/数据质量；一般分析路径还预加载正式课表。
- `evidence_judge_service.py` 的通用个人分析默认纳入计划执行、恢复和周期，即使问的是实际表现。
- `training_context_builder.py` 只有单条且全部明细完整时才自动查询详情；多活动时没有专门保留分开的分析结论。
- `coach_agent_query_service.py` 会因任何工具失败弃用已校验的回答；原降级模板不呈现已有运动指标。

## 调用链

Coach Chat → 现有 intent router（增加 task 子类型）→ Required Facts Policy → 用户隔离的已存事实 → 确定性活动分析 → 按需知识检索 → 原有模型网关 → Validator/有界重试 → 原有聊天契约。简单跑量问题按服务端聚合直接回答，不调用模型；歧义时先澄清。没有第二套 Agent、数据库迁移、计划写入、长期记忆或新 MCP 工具。

新任务只向模型提供服务端预加载的有限事实，拒绝额外模型工具请求。原有独立计划与 HITL 机制不变。正常成功但部分工具失败时保留已通过 Validator 的分析，并标出部分事实未能读取。模型失败时仅呈现可核对事实，不伪造专业解释。

参见[上下文策略](CONTEXT_POLICY.md)、[指标口径](ANALYSIS_METRICS.md)和[验收报告](../evaluation/GILO_V2_REPORT.md)。
