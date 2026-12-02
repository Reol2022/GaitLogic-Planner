# MCP 本地课表写入：单日 MVP

本功能只操作 GaitLogic 的本地 `PlannedWorkout`，不向 Garmin/COROS 下发，也不自行创建训练周期。默认关闭。现有六个工具和旧 `get_today_plan` 响应不变。

## 用户操作

1. 通过 `get_training_plan(start_date, end_date)` 读取有效活动周期，最多 31 天。日期状态包括 `NO_ACTIVE_PLAN`、`UNSCHEDULED`、`REST`、`SCHEDULED`。
2. `propose_training_plan` 传入 `operations`（恰好一项）及稳定的 `client_request_id`。字段为 `operation`、`date`、`session_index`（从 1 开始）、`title`、`training_type` 以及可选 `distance_km`、`pace_text`、`structured_workout`；UPDATE 还需要查询结果的 `workout_id` 和 `revision`（发为 `expected_version`）。多项、删除等操作返回 `UNSUPPORTED_OPERATION`，不做部分变更。
3. 在 GaitLogic Web **训练日历 → MCP 课表提案**核对日期、步骤及前后变化，点击确认。提案 24 小时过期；此步不写日历。
4. MCP 调用 `apply_training_plan(proposal_ref, content_hash)`。只有 `state=APPLIED` 且 `result.verified=true` 代表已持久化并回读。查看 `get_training_plan_proposal_status` 或在日历点击「刷新状态」可重新查询。

数据复用原本的计划文本、距离和目标配速。结构化字段使用设备无关的 schema v1（米、秒、秒/公里）；重复组每项默认每组均执行，包括末组。若末组不恢复，请提交明确拆分的结构，不替用户增删训练步骤。全距离型课表可确定性计算总距；含计时或手动结束的步骤不会臆造距离。UPDATE 不改变课表主键、日期或堂次；省略结构时保留已有结构（休息除外），显式 null 可移除，需重新预览确认。

## 安全、部署与验证

- 仅允许修改今天或未来、在已开始且未结束的有效周期内的课表。CREATE 需要恰好一个覆盖日期的训练块；已占用的堂次不能覆盖。同日已有第 1 堂时，可对空闲的第 2 堂单独提案。UPDATE 拒绝锁定、失效、已开始或已完成、有关联设备活动、或已有实际数据与手工记录的课表。旧流程生成的空白 `not_started` 日志不影响修改；日志 ID、内容与关联保持原样。
- 查询课表和写入使用同一套保护判定。创建提案、网页确认、执行各自重新核验；MySQL 写入事务锁定计划、日志和相关事实查询，避免读取过时的占位状态。同步已经写入实际数据时返回 `LOG_ASSOCIATED`；不得删除或清空日志来重试。
- 站内确认只接受原有 Web 登录令牌；MCP OAuth 令牌既不能冒充 Web 用户确认，也不能指定 `user_id`。所有提案、课表、周期分别按可信账号查询。
- 提案绑定内容哈希、目标周期和块、课表快照与 revision；执行前重新锁定检查。MySQL 行锁、用户级幂等键及课表槽位唯一约束防重。计划变更、失效标记、执行回执同事务提交；业务冲突保持原记录，仍可查询冲突回执。
- 上线前先备份，运行 `python -m scripts.upgrade_structured_workout`，验证旧记录。回退应用时可先关闭开关、保留新增列；脚本 `downgrade(connection)` 仅适用于空新增数据，检测到结构或提案时拒绝破坏性降级。不要在未停写时执行 DDL 回滚。
- 确认 OAuth 已启用后，设置 `MCP_TRAINING_PLAN_WRITE_ENABLED=true`，重启后远程 `tools/list` 才注册四个新工具；开发 stdio 默认不开放。读取计划沿用 `mcp:read`；新增提案、执行与状态需要额外的 `mcp:training_plan:write`。旧连接需重新授权并单独勾选权限；刷新工具列表不能升级权限。
- 兼容日历保留旧每日摘要字段，并附加 `sessions`；Web 日期详情可展示多条，旧 Mobile 仍按原每日字段展示。本次不改变旧版按日统计规则，不交付完整同日多课交互或 Mobile 审批 UI。
- 本地验收命令：`python -m pytest -q tests/test_structured_workout_plan.py tests/test_mcp_training_plan_write.py`。MySQL 测试额外要求环回端口 33307、独立空库 `gaitlogic_test_plan_write_<suffix>` 和 `GAITLOGIC_PLAN_WRITE_TEST_DATABASE_URL`，严禁指向真实数据库。上线前至少核对真实客户端的新增权限授权流程及移动真机显示。
