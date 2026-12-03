# MCP v2 训练智能：本地开发候选

基线：生产只读核对为应用 `0.16.8`、提交 `649f101`，既有审批和独立直接写入 scope 均已公布；此前生产运行配置核验 12 个工具。开发从含 V1.1 及线上热修的 `e1bc0d1` 分出 `feat/mcp-v2-training-intelligence`，未用较早 `master` 替掉新实现。

参考 [COROS 官方 MCP](https://github.com/coroslab/COROS-MCP) 的活动、分段和日历对象划分，以及 [MCP Tools 规范](https://modelcontextprotocol.io/specification/2025-11-25/server/tools) 的工具发现和注解。不复制 COROS 的工具数量或宣称拥有其账户、数据接口或设备能力。

## 数据和执行边界

- `activity_query_service` 从用户所有的已入库 ExternalActivity 取有界页面，同时供 REST 和 MCP，默认不包含活动名、原始样本、GPS、FIT 或厂商外部标识。WorkoutLog 汇总仍由原事实策略提供，两者不可相加。
- 活动详情复用现有归一化和归属查询。`server.domain.workout_intelligence` 提供 Gilo、REST、MCP 共用的确定性指标。计划类型、实际结构和生理强度独立；不从时间、距离、平均心率或活动顺序自动确认阈值、训练角色或恢复。
- `WorkoutSpecification` 仍是唯一协议。本轮增加确定性预览字段，不修改旧 JSON、步骤类型或哈希算法。计划变更继续经 V1.1 的提案、站内审批、版本/活动日志保护、事务及回读；既有直接写入仍需独立用户配置及 OAuth scope，不伪造站内审批。
- `training_resource_reads` 复用训练周期、设备注册和 sRPE 服务。恢复继续独立授权；sRPE 不等同于 Garmin/COROS 设备负荷，更不等同于准备度。

## 集成与开关

`MCP_TRAINING_INTELLIGENCE_ENABLED=false` 保持既有工具及 REST 路径行为。开启该开关只新增只读工具与只读 REST 查询，不开放同步请求、设备写入、模板修改或自动迁移。未启用时，已有 6 个基础工具、可选 5 个计划工具及 1 个直接写入工具按原开关工作。

Web 与 Mobile 可复用 `/api/training-intelligence/activities/query` 和 `/api/training-intelligence/workout-evaluation` 的同一认证 REST 契约。Web 批量审批显示改动堂次的计划跑量差值；独立 Mobile 分支保留已有 V1.1 兼容，未增加 v2 页面或做真机验收。Gilo 直接复用移动到 Domain 的算法，未重写 Agent。

仓库分支审计：当前基线已有 Gilo Professional Analysis 与 Context/Gilo 组件；COROS 实现仍在独立 `feat/coros-integration-v1.0`，Mobile 在独立分支，均未合并。生产入口、真实客户端和 Provider 能力不可由分支代码推断。上线须过隔离回归、真实客户端只读发现与回读、另行授权后分开启用；本轮不部署。
