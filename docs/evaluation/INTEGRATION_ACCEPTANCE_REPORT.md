# GaitLogic Integration & Beta v1.0 验收

## Git 与范围

- 分支：`integration/beta-v1`（独立工作树）。基线 `6c2d405`。发布候选只脱敏了本报告中的本机路径，未改变已验收代码。
- 实现提交：`5d50993` 移植已审查 Mobile 并采用隔离设置；`a74cd6a` 将旧客户端不支持的新版提案降为纯状态显示并加回归。本报告随独立文档提交。
- 来源：`27c5541` 的 124 个已提交 `mobile/` 路径，详见[原始 blob 清单](../deployment/BETA_MOBILE_SOURCE_MANIFEST.md)。相较被移植的 tree，只覆盖五个文件：路由清单、manifest、默认环境、提案页面、提案组件测试。
- 相对 `6c2d405`，业务代码只新增 Mobile 子树。其余为两份 README、更新历史、MCP 注册表、集成/数据库/发布/回滚文档、跨端矩阵、仅结构 SQL、人工验收及离线记录器、合成库演练工具。用 `git diff --name-status 6c2d405..HEAD` 获取完整路径变化。
- `master=ce7e96e`、MCP 源分支 `6c2d405`、Mobile 源分支 `27c5541`、Mobile UI 分支 `0d71481` 未变化。Gilo/Gateway/Context 已在祖先链；不重复合并，不吸收 98 项私有或未提交 UI。应用版本未变。

## 统一测试

以下从实际集成工作树执行，不沿用此前临时 Mobile 配对结果。

| 验证项 | 结果 |
| --- | --- |
| 后端全量 | 最终不并行跑构建的全量复跑：**1508 通过 / 248 跳过 / 0 失败**（215.76 秒）。首轮为 1507 通过 / 248 跳过 / 1 失败，统一评测只收齐 230/275 项；独立复跑同一测试通过、MCP 离线套件 45/45。保留首轮记录，未确认其根因。 |
| 隔离 MySQL + MCP + OAuth | 18 通过 / 1 跳过 / 0 失败；SQLite 按设计跳过 MySQL DDL。覆盖组合提案、Web 审批、12 周 85 堂、同日多课、原子回滚、幂等回执、权限隔离与撤销、旧分页、同步入队。 |
| MCP 实际发现 | 6（基础）、29（不启用组合）、30（全开测试配置）。Schema、描述、注解与能力注册表一致。20 严格只读、4 可能入队的事实查询、3 只创建提案、2 执行或写入、1 显式同步。使用[注册表](../mcp/TOOL_REGISTRY.md)查看逐项权限。 |
| Web | 242 项通过；类型检查及构建通过。既有分包体积警告保留。 |
| Mobile | 73 项逻辑、40 项组件通过，静态类型／SFC 检查通过。旧可审批课表功能保留；v4 和课程库提案只显示状态，前端不发送批准或拒绝，后端预览与权限保护未改。 |
| 微信开发编译 | HBuilderX 5.34.2026102909 compile-only 成功，29 页、217 个开发产物文件。留空厂商 AppID、默认隔离开发配置；未运行模拟器、没上传。 |
| Android 开发编译 | HBuilderX 5.34.2026102909 Vapor 字节码成功，151 个开发产物文件，既有 9 条 `role` / `aria-label` 兼容警告。不是 APK，未安装或打开真机。 |
| 合成数据库迁移与恢复 | 本机隔离 MySQL 8.0.46，从 `649f101` ORM 重建 70 表；升级至候选 73 表及阶段归档列。两次执行 SQL 成功，9 条合成记录的关键字段未变。旧 ORM 读通过；并发默认主会话唯一约束有效。模拟 DDL 部分提交后，在第二个隔离库恢复迁移前 dump，旧读和两次再次迁移均通过。 |

全量的 248 项跳过中，176 项需要专用库、显式 opt-in 或对应 DDL，71 项默认数据库不可达，1 项无法创建符号链接。受影响的 MCP / OAuth / 提案 / Garmin 入队及迁移在本轮独立隔离测试重跑；不代表其余跳过项已全量验收。已在本机合成库试跑[结构核查 SQL](../deployment/production-schema-readonly.sql)，未执行任何生产元数据查询。生产数据库结构、凭据、审批记录、真实运动数据和 dump 不在 Git。

## 发布门禁

| Gate | 状态 | 边界 |
| --- | --- | --- |
| Git Integration Gate | PASS | 只完成独立本地集成，来源和版本固定；未获授权回合其他分支。 |
| Database Migration Gate | BLOCKED | 隔离迁移、失败恢复及旧读已通过；实际生产结构仍需[另行只读授权](../deployment/PRODUCTION_SCHEMA_READONLY.md)。 |
| Engineering Gate | PASS | 最终后端全量、Web、Mobile 逻辑与组件、微信及 Android 开发编译通过；真实客户端门禁另列。 |
| MCP Contract Gate | PASS | 登记/Schema 和环回 TCP OAuth 通过。新 scope 默认关闭，不把工具枚举当授权。 |
| ChatGPT Client Gate | BLOCKED | 没有本轮获准的隔离 HTTPS 和测试连接；[手工清单](MCP_REAL_CLIENT_ACCEPTANCE.md)。 |
| Planning Execution Gate | PASS | 本地合成 MySQL 已证明审批、冲突保护、原子事务及回读。 |
| Garmin Integration Gate | BLOCKED | 合成测试覆盖排队和撤销，真实 Provider 请求与活动落库均未验收。 |
| Mobile Integration Gate | BLOCKED | 编译通过，但组合审批、八维证据、服务端停止及任务恢复、长期记忆、真实设备均未验收。[跨端矩阵](../deployment/FEATURE_PARITY_MATRIX.md) |
| Gilo Quality Gate | BLOCKED | 104 份旧盲审材料未修改，盲审 HTML 校验一致，无新增人工评分或真实模型调用；Gilo 仍只读。 |
| Privacy & Security Gate | BLOCKED | 本地 scope、撤销与隔离验证通过，尚未验收实际反向代理、白名单、日志脱敏与部署配置。 |
| Staging Deployment Gate | BLOCKED | 不在本次授权范围。[准备](../deployment/BETA_DEPLOYMENT.md)及[回滚](../deployment/BETA_ROLLBACK.md)已记录。 |
| Production Release Gate | BLOCKED | 未推送、未部署、未修改生产数据库、Nginx 或生产权限。 |

默认值在集成树复核：计划审批写入、直接写入、训练管理写入、组合计划、显式同步及 Runner Memory 均为关闭。下一步先申请部署隔离 HTTPS 与测试白名单的独立授权；生产 Schema 核查、真实设备帐号、真实 ChatGPT 和模型预算应分别批准。现阶段不启用 Staging。
