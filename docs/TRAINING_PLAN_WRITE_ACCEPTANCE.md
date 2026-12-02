# MCP 单日课表写入验收

范围：单日、单操作 CREATE／UPDATE；不存在生产数据、模型生成或设备写入。功能开关默认关闭。

生产跟踪：`3ad7522` 发布时的增量迁移与只读兼容检查通过。2026-12-02 开启生产单日课表功能，服务端注册 10 个工具；真实 ChatGPT 客户端随后确认发现工具并成功读取计划。占位日志修复 `818161c` 已上线，两个公开入口均验证运行提交及健康状态，Smart Sync 服务正常，OAuth 元数据继续公布 `mcp:training_plan:write`。本次未执行数据库迁移或真实课表写入；未变更 Runner Memory 开关。

| 门禁 | 本地结论 | 证据 |
| --- | --- | --- |
| MYSQL_MIGRATION | GO | MySQL 8.0.46 环回空库；回滚 → 升级两次 → 保留旧记录 → 拒绝有数据的降级 → 清空合成数据后降级／重升。 |
| LOCAL_SINGLE_WORKOUT_WRITE | GO | 合成法特莱克创建、保留主键更新、数据库回读、`/api/today` 及日历回读；实际 13.00 km，四组完整，主课和组休配速分别保存。 |
| HISTORICAL_LOG_PROTECTION | GO | 审批后给课表增加带 12 km 实绩的日志，执行返回 `LOG_ASSOCIATED`，日志和计划版本未变；旧客户端仅修改文本也可触发快照冲突。 |
| USER_APPROVAL | GO | 未确认不能执行；MCP Token 不能调 Web 确认；错误哈希不能确认；在 Web 登录态确认才可继续。 |
| MCP_TOOL_REGISTRATION | GO | 实际 Streamable HTTP `tools/list` 发现四个新工具；关闭时保持原工具目录。 |
| WRITE_AUTHORIZATION | GO（本地） | 写 scope 显式选入且必须另行同意；只读 Token 收到 403 和 scope challenge；其他用户看不到或执行不了提案。未使用真实 ChatGPT 凭据。 |
| IDEMPOTENCY | GO | MySQL 双线程执行同一提案，回执完全一致且只有一条记录；另测重复提案请求。 |
| END_TO_END | GO（本地） | 真实 MCP HTTP → Web 认证确认 API → MySQL → MCP 状态和实际日历／今日 REST API；未使用生产账号。 |
| WEB_DISPLAY | GO（组件及 API） | 确认对话框、取消不发送、成功状态和课表预览通过 Vitest；全量 239 通过、typecheck/build 通过。 |
| MOBILE_DISPLAY | GO（单课组件） | 独立 Mobile 源码 80 项逻辑和 52 项组件检查通过；另用移动日历组件渲染验收法特莱克投影，验证标题、4 组、组休配速。未做真机及在线联调，不包含 Mobile 审批或同日多课交互。 |
| PRODUCTION_RELEASE | 服务端发布 GO；真实客户端写入待验收 | 已核验线上版本、迁移、只读兼容、新工具注册与 OAuth 元数据。真实客户端新增 scope 授权与正式写入尚未验收；全量仍有历史 MCP 分页失败。 |

Windows／Python 3.11 后端全量：**1,472 通过、212 跳过、1 失败**。失败为旧 [MCP 分页断言](evaluation/MCP_LEGACY_PAGINATION_TRIAGE.md)：`test_legacy_page_one_gets_real_cursor_and_full_window_summary`，未修改或跳过该断言。隔离 MySQL 和 SQLite 定向验收（含结构化测试）：**9 通过、1 跳过**；跳过是 SQLite 参数上的 MySQL 专属迁移用例。

占位日志修复定向重测：`tests/test_mcp_training_plan_write.py` 与 `tests/test_release_version_consistency.py` 共 **20 通过、11 跳过**。本次未配置隔离 MySQL，新增的同步事务竞争场景未实测；不能用 SQLite 验证替代 InnoDB 锁行为。

配置、迁移及操作说明见 [MCP 本地课表写入](MCP_TRAINING_PLAN_WRITE.md)。
