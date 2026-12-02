# MCP 本地课表写入 V1.1 验收

开发从 `ce7e96e` 分出 `feat/mcp-training-plan-write-v1.1`。小程序位于独立移动工作树，从 `931f8fe` 分出 `feat/mobile-mcp-plan-write-v1.1`（`f2be146`、`27c5541`）。生产运行 `649f101`（应用 `0.16.8`），审批可用且服务级直接写入现已开放；用户账户授权独立控制。小程序未发布，未用真实账号验收直接写入。

## 根因与变更

生产直接写入开关：在明确授权后启用全局开关并重启 API，保留原审批入口、版本、账号策略和 Token。线上两个域名健康，Smart Sync 正常。部署运行目录的 SDK 注册结果为 12 个工具（含 `get_training_plan_write_capabilities`、`write_training_plan`）；公开 OAuth 两份元数据均含 `mcp:training_plan:direct_write`，不带 Token 的公网 `tools/list` 返回 401。使用原审批权限集合的服务端只读能力探针返回 `REQUIRE_APPROVAL` 和 `direct_write_allowed=false`。这不是已重新授权的 ChatGPT 客户端验收。

双课热修：生产只读核对证实，旧 AI 课表按周块写入了连续七个实际计划日期，但周块本身的 `start_date/end_date/week_index/date_range_text` 均为空。V1.1 原策略即使找到当天唯一周块，也仍要求 SQL 起止日期匹配，`NULL` 比较使真实记录被排除。生产形状合成用例在修复前实际触发 `SAME_DAY_BLOCK_INVALID`，修复后走提案、确认、事务写入与按堂次回读。仅处理有完整 AI 草稿日期证据的双课追加；不回填生产周块，也不改历史指导。生产残留指导对应 V1.0 已执行回执，旧 payload 未包含 `focus_note`。

热修 `649f101` 已上线：两个公开域名版本与健康检查通过，Smart Sync 恢复；隔离定向 84 通过、23 跳过；另用 MySQL 8.0.46 跑生产形状与锁定专项 14 通过、2 跳过。线上用同一领域校验器执行仅允许 `SELECT` 的预检，证实第 2 堂可定位原周块且槽位未占用；立即回滚，没有创建提案或修改课表。真实 MCP 只读回读正常。服务端仍注册 11 项，批量是现有 `propose_training_plan` 的扩展，直接写入未注册。当前客户端暴露的描述仍是旧版单堂契约；刷新后仍旧时需检查连接提供方的工具同步，不归因于本次区块校验。

- 原 CREATE 只按日期筛选区块。当存在两个覆盖同日的区块时，即使当天第一堂明确属于一个合法区块，也会触发 `NO_UNIQUE_WRITABLE_BLOCK`。用合成重叠区块复现该分支；未在生产数据库核对具体区块行。V1.1 优先验证同日已有有效课程的唯一归属，归属冲突或日期越界继续拒绝；空日仍要求唯一可写区块。
- 旧写入集合没有 `focus_note`，导致计划文本更新而解释仍过期。V1.1 写入同一事务中的新训练目的、注意事项、降级方案及明确时长；没有新值就清除旧计划指导。`PlannedWorkout` 没有单独的自由备注或时长列；执行侧 `WorkoutLog`、主键、来源和关联不改。
- SDK 原始 `tools/list` 返回了由 Pydantic 生成的 `$defs/$ref`。服务端对两个写入工具展开输入 Schema，与仍由同一 Pydantic 模型验证的业务输入一致。真实 ChatGPT UI 如何呈现枚举及联合类型需正式复验。
- 复用 V1.0 提案表和课表保护规则。批次上限 14、日期跨度最多 7 天。批次逐项预检并绑定哈希，事务内执行回读；直接写入记录授权模式而不写入站内审批字段。失效旧 UPDATE 提案必须重新预览，避免应用未经原审批覆盖的元数据变更。
- 小程序使用现有登录身份走 `/api/training-plan-write/*`，不需要 MCP Token。入口为「我的 → 设置 → AI 训练计划写入」，支持两个会话的对比、查询与刷新、审批/拒绝以及写入权限设置。第 1／2 堂为日内顺序，不表示存储了具体 AM/PM 时刻。
- Web 和移动日历按独立堂次显示计划和日志入口。保留旧日历的兼容字段和月度统计口径；单堂执行指标不作为双课总计显示。

主要改动文件：`server/services/training_plan_write_service.py`、`server/schemas/training_plan_write.py`、`server/mcp/{server,http,catalog,knowledge,training_plan}.py`、`server/api/routes/{mcp_oauth,planned_workouts}.py`、`planner_core/database/models.py`、`scripts/upgrade_plan_write_policy.py`、Web 的课表提案与设置组件/日历、小程序的 `pages/profile/mcp-plan-write.uvue` 与双课日历组件。

## 门禁

| 门禁 | 结论 | 证据或边界 |
| --- | --- | --- |
| DIRECT_WRITE_AUTHORIZATION | GO（本地） | 全局默认关闭；旧写入 Token 403；只读身份不可改策略；开启需账户持有人显式确认及独立 OAuth scope。 |
| DIRECT_WRITE_EXECUTION | GO（隔离） | MCP HTTP `tools/list`、`tools/call`，从预览不落库到直接批量写入、回读和幂等回执。 |
| AUTHORIZATION_REVOCATION | GO（隔离） | 用户切到 `DISABLED` 后，同一 Token 后续直接写入及旧提案创建均被拒绝；序列化使用同一账户锁。 |
| MULTI_SESSION_CREATE | GO（隔离） | 重叠区块保持第一堂归属；第二堂单独 CREATE；两个日志分别关联；`/api/today`、日历和 MCP 日期查询顺序一致。 |
| BATCH_PLAN_WRITE | GO（隔离） | 混合 CREATE/UPDATE、跨日且同日双课、重复请求回执一致。 |
| BATCH_TRANSACTION_ROLLBACK | GO（隔离） | 在两堂课已 flush、提交前模拟失败，整个批次的两堂课均不落库。 |
| METADATA_CONSISTENCY | GO（隔离） | 旧计划 125 分钟消失，新训练目的随版本和计划文本一同持久化。 |
| STRUCTURED_WORKOUT_WRITE | GO（隔离） | 3×2000 米仅 2 次恢复、15×400 米仅 14 次恢复，步序和秒/公里均通过模型往返及训练计划回读。计时恢复不凭空推算总距。 |
| MCP_SCHEMA_COMPATIBILITY | GO（服务端） | 实际 HTTP 工具清单内训练类型为 enum，结构定义展开且没有 `$ref`；真实 ChatGPT 客户端另验。 |
| WEB_APPROVAL | GO（组件与 REST） | 单课兼容、双课预览、Web JWT 确认/拒绝、构建成功。 |
| MINI_PROGRAM_APPROVAL | GO（开发构建及组件）；真机 BLOCKED | HBuilderX 5.34 微信开发构建成功（29 页），组件验证双课对比、确认、拒绝和清理页面状态；未上真机或连接 V1.1 生产 API。 |
| MINI_PROGRAM_PERMISSION_SETTINGS | GO（开发构建及组件）；真机 BLOCKED | 直接写入须明确确认；可撤销；未在真机发送真实账号请求。 |
| MYSQL_PERSISTENCE | GO（隔离 MySQL 8.0.46） | 环回独立空库；建表、重复迁移、空表回滚再升级、拒绝删除含授权策略的表，以及 JSON、写入回读与并发。 |
| HISTORICAL_LOG_PROTECTION | GO（隔离） | 空占位保持原样；实际数据、设备关联、晚到同步事实和 revision 冲突继续阻止覆盖。 |
| PRODUCTION_READBACK | GO（部署检查）；真实业务回读 BLOCKED | 两域名版本、健康、未认证策略接口 401、Web 资源、Smart Sync 验证通过；未使用真实用户权限执行提案或回读。 |
| REAL_CHATGPT_CLIENT_ACCEPTANCE | BLOCKED | 尚未在真实客户端验证 V1.1 批量审批，直接写入权限和工具未上线启用。 |

生产切换前完成 MySQL 压缩备份和完整性读取检查；新增策略表，重复迁移通过。保留原有兼容补丁、配置及回退版本。按实际运行配置检查工具注册 11 项，批量 `maxItems=14`、无未展开 `$ref`，未注册 `write_training_plan`；公开 OAuth 元数据仍公布审批 scope，不包含直接写入 scope。这是运行时工具注册检查，不是已授权 ChatGPT 会话的 `tools/list` 验收。

## 验证与发布顺序

隔离定向回归（含 SQLite、MySQL 8.0.46、MCP HTTP、OAuth 路由、结构化课表与版本文档）：**67 通过、5 跳过**。已实测两个不同请求并发抢占同一堂次，只允许其中一个创建；已实测同步先提交实际日志后，等待中的 MCP 执行重新读取并拒绝。

后端全量（未设置其他隔离数据库）：**1,489 通过、226 跳过、1 失败**，失败为旧分页断言。Web 240 项测试、类型检查及构建通过。小程序源码检查、73 项逻辑和 38 项组件通过；微信开发编译不是上传或真机验收。

1. 隔离回归命令见 [操作与迁移说明](MCP_TRAINING_PLAN_WRITE.md)。旧分页问题使用 `master` 的同名断言独立复现，不列作 V1.1 新回归。
2. 获得发布授权后，备份 MySQL、执行前向迁移、部署后端及 Web。直接写入开关保持关闭，先验收旧 Token、审批和客户端兼容，再批准开启新功能。回退旧应用前必须关闭整个 MCP 写入开关，以免忽略 V1.1 的用户策略。
3. 用户主动开启直接模式、现有 ChatGPT 连接重新授权并刷新工具列表。先做只读和 `dry_run` 验证，再经用户确认选定日期与训练计划进行真实写入，回读所有课表；小程序另在授权账号真机上走相同的站内审批链路。不得以本报告替代真实设备验收。
