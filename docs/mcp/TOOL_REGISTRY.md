# MCP 训练事实、计划及同步工具注册

MCP SDK 实测 `2.0.0`，Streamable HTTP / stdio。`tools/list` 提供实际输入、输出 Schema 与注解；`gaitlogic://capabilities` 提供开关生效后的注册表与 scope。身份仅由可信上下文注入。日期为当地训练日（活动用存储日期），同步时间 UTC，指标单位标在字段中。拒绝错误身份、越界日期、过期/不匹配游标。具体副作用见表。

| 工具 | 用途与限制 | Scope / 副作用 |
| --- | --- | --- |
| `get_today_plan` | 兼容旧版今日摘要，不等同完整训练日历 | `mcp:read` / 不写入 |
| `get_recent_training` | 已完成 WorkoutLog，默认 7 天、每页 20，至多 90 天。全窗口摘要与快照游标 | `mcp:read` / 条件下排队活动同步 |
| `get_runner_state` | 既有训练状态，未知不表示恢复安全 | `mcp:read` / 条件下排队活动同步 |
| `retrieve_training_knowledge` | 公共知识引用，不作训练事实查询 | `mcp:read` / 不写入 |
| `get_training_detail` | 选定训练日志或活动及分段，避免合并不同活动 | `mcp:read` / 条件下排队活动同步 |
| `get_recovery_trend` | 至多 28 日恢复事实，不含私人健康文本 | `mcp:read` + `mcp:recovery:read` / 设备同意后才可能排队恢复同步 |
| `get_training_plan` | 当前周期或指定自有周期，最多 31 个日历日；历史周期不可修改 | `mcp:read` / 不写入 |
| `propose_training_plan` | 最多 14 堂、间跨度最多 7 天的 CREATE/UPDATE；只建提案 | `mcp:read` + `mcp:training_plan:write` / 保存提案 |
| `apply_training_plan` | 执行已站内确认、哈希未变的提案 | 同审批权限 / 原子写日历 |
| `get_training_plan_proposal_status` | 读自己的提案及回执 | `mcp:read` + 审批或直接写入 scope |
| `get_training_plan_write_capabilities` | 当前账号模式和客户端可用权限 | `mcp:read` / 不写入 |
| `write_training_plan` | 受控直接写，支持 dry-run；不绕过已审批提案校验 | 额外 `mcp:training_plan:direct_write` + 用户主动开启 / 写本地计划 |

下列新增工具均需要总开关及 `mcp:read`，**不触发同步、不修改数据、不调用生成模型**：

| 工具 | 用途、前置与限制 |
| --- | --- |
| `list_activities` | 扫描已存设备摘要，1–90 天、每页最多 30；支持已存来源、运动类型、距离（米）、时长（秒）、配速（秒/公里）。不是 WorkoutLog 或训练覆盖证明。 |
| `get_activity_segments` | 输入 `external_activity:*`，可由活动列表获得。只返回一项活动的归一化分段及质量，不补造分段。 |
| `get_sync_status` | 已存 Garmin 活动同步状态；不返回其他 scope 的任务详情。 |
| `get_workout_evaluation` | `workout_log:*` 或 `external_activity:*`；多活动需选定，输出确定性指标而非教练评价或阈值判断。 |
| `compare_activities` | 当前版本仅接受已完成的 `workout_log:*`；候选最多 20，仅比较 28 天内已确认同类型、距离/时长相近样本。 |
| `preview_workout_specification` | 校验及计算已有课程协议；可标注仅主课，绝不补充热身或写日历。 |
| `list_training_cycles` | 用户自己的周期，ID 倒序，最多 20。 |
| `get_training_cycle` | 用户自己的明确周期 ID，最多 32 个区块，缺失日期明确为 null。 |
| `get_provider_capabilities` | 当前已注册 Provider 和连接状态；能力声明不等于当前账号或 MCP 具备设备写入授权。 |
| `get_training_load_trend` | 1–90 天的已记录 session-RPE×时长，含覆盖计数；无记录则 null。不是原生设备负荷和准备度。 |
| `get_fitness_assessment` | 最近保存的至多 5 套自有配速档案、用户配置成绩及带算法版本的 VDOT；不宣称比赛核验。 |
| `get_runner_intelligence` | 截至给定日期（默认今天）的 28 日训练证据；读取恢复维度需另有 `mcp:recovery:read`，否则不查询恢复表。 |

| 工具 | 副作用及权限 |
| --- | --- |
| `list_workout_templates` / `get_workout_template` | 个人课程库，最多 30 项，或根据所得 ID 读取版本。仅 `mcp:read`，无副作用。 |
| `get_scheduled_workout` | 用日历返回的 `workout_id` 查看实际关联保护和模板来源。仅 `mcp:read`，无副作用。 |
| `propose_training_management` | 暂存单次模板新建、修改、归档或安排。须有计划审批 scope 和 `mcp:training_management:write`；执行模板提案也需要该 scope。只接受站内审批，不支持直接写入。 |
| `request_training_sync` | 只排队 Garmin 活动同步。最近 28 天内最多 7 个当地日期，不包含恢复；需 `mcp:training_sync:request` 和设备后台同步开启。同一设备连接以同一个请求 ID 回读同一任务，超时不等同失败。 |
| `propose_training_plan_changes` | 仅保存本地组合提案；输入 `request` 包含请求 ID 和操作。现有周期／阶段使用读取工具返回的 ID 与 revision，课程用 workout_id 与整数 revision，模板用 template_id 与整数 revision。新建周期／阶段／模板可用 `@key` 引用。需要计划审批、训练管理和独立 `mcp:training_plan:changeset`。Web 确认后用原 `apply_training_plan` 执行，状态仍由原工具查询。不能激活周期或写入设备。 |

基础为 6 工具，v2.1 完整开关为 29 项，再打开 `MCP_PLAN_CHANGESET_ENABLED` 与既有审批和训练管理开关时为 **30** 项。实际注册以 `tools/list` 为准；**发现不等于授权**。刷新工具定义不增加旧连接的权限，新增 scope 需重新同意。[组合契约与限制](../training/PLAN_PROPOSAL_V2.md) · [v2.2 验收](../evaluation/MCP_V22_ACCEPTANCE_REPORT.md)。

活动目录是实时 keyset 分页（训练日期与 ID 倒序）；翻页不会把新插到前面的行粘回后页，但日期变更不提供快照隔离。旧 `get_recent_training` 保持签名快照语义：如果记录新增、删除或修订改变快照，则 `CURSOR_STALE`，从第一页重查；不能把不同时刻的快照合成一个结果。

Beta 实际发现的 30 项中：20 严格只读、4 条件入队事实读取、3 仅保存提案、2 执行或直接写入、1 显式同步。候选保持旧权限分离；只读 token 可看见启用工具的定义，但不能执行受保护调用。组合执行仍要求站内审批、当前内容哈希及独立 scope。参见[隔离验证](../evaluation/INTEGRATION_ACCEPTANCE_REPORT.md)和[真实客户端清单](../evaluation/MCP_REAL_CLIENT_ACCEPTANCE.md)。
