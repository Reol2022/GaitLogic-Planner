# 个人课程库

训练模板和日历课表是两种对象。模板有独立 ID、档案版本、名称、训练类型、`FULL_WORKOUT` / `MAIN_SET_ONLY`、用途、标签、结构与归档状态。仅主课不允许包含热身/放松，不从文本或默认规则补齐训练段。距离为米、时间为秒、配速为秒/公里；重复组每次展开所有子步骤，不需要末组恢复时，把最后一次跑步放到组外。

1. 通过 `list_workout_templates` 找 ID，用 `get_workout_template` 读内容与版本。
2. `propose_training_management` 以 `change` 提交一个操作：`CREATE_TEMPLATE`、`UPDATE_TEMPLATE`、`ARCHIVE_TEMPLATE`、`SCHEDULE_TEMPLATE`。已有模板操作必须提供 `template_id` 与 `expected_revision`；安排须另给日期、堂次。
3. 登录 Web 训练日历核对并确认；随后执行既有 `apply_training_plan`。同一请求 ID 绑定内容，重放返回原回执。
4. 用 `get_scheduled_workout` 对照结构和 `template_source`。日历写入与来源记录在同一事务中，变更或归档模板不会改掉已安排训练。

本地配置：`MCP_TRAINING_MANAGEMENT_ENABLED` 提供读取；`MCP_TRAINING_PLAN_WRITE_ENABLED` 与 `MCP_TRAINING_MANAGEMENT_WRITE_ENABLED` 同开才提供提案。写入还要求计划审批和训练管理两个 OAuth scope。旧客户端可继续处理普通课表提案，但不允许用没有模板明细的预览批准模板提案。没有设备下发。

在测试库用 `python -m scripts.upgrade_workout_library` 安装新增表（模板、安排溯源、显式同步授权绑定）。运行前需已有用户、结构化日历、设备任务及 OAuth grant 表；升级不改旧课表。先迁移再启用对应开关。配置回滚先关闭新功能并保留新增表，已安排课程作为普通结构化课表保留。若确需删除新表，应先备份并单独审查，不能把删除溯源和模板当作无损回滚。
