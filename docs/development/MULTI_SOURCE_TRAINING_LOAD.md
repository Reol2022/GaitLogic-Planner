# 多来源训练负荷 v2.0 验收报告

## 范围与版本

- 后端、Web：`feat/multi-source-training-load`，基于本地 master `96f32d4`。未依赖 COROS 预览（`627f952`）或未合并的 Gilo v2 专业分析（`a498b74`）。
- Mobile：`feat/mobile-ui-redesign`（`0d71481` 及其既有工作区改动），单独实现同一 REST 契约的展示，未合并移动端分支。
- 没有生产变更。没有读取 Garmin 凭据、真实响应、训练记录、恢复数据或生产数据库。

## Garmin 能力与证据

仓库锁定、测试环境实际安装 `garminconnect==0.2.36`。当前 Garmin Provider 用传统 Garmin Connect / Garth 密码、MFA、会话适配器，不是 [Garmin Connect Personal API](https://developer.garmin.com/gc-developer-program/personal/personal-faq/)，也不是 [Garmin Connect Developer Program](https://developerportal.garmin.com/developer-programs/connect-developer-api) 多用户集成。Personal API 的授权与商用边界不能套用到当前 Provider；也不能把新版 [第三方 SDK 方法](https://github.com/cyberjunky/python-garminconnect/releases) 视为已安装。

| 指标 | 安装版本／代码证据 | 真账号验收与支持状态 |
| --- | --- | --- |
| 单次活动负荷 | 列表/详情兼容 `activityTrainingLoad`、旧 `trainingLoad`；映射合成测试 | 未请求真实账号。可展示已存在或经现有授权同步实际返回的非空值 |
| 有氧、无氧训练效果 | `aerobicTrainingEffect`、`anaerobicTrainingEffect`；列表与 `summaryDTO`；0–5 分 | 同上；两个指标独立缺失 |
| 急性、慢性、急慢性比 | 安装版本有 `get_training_status(cdate)`，没有新版 `get_weekly_training_status` / `get_training_load_activities` | 返回结构、设备/时间口径、历史可获取性未验证，未启用 |
| 最佳区间、低/高有氧、无氧负荷重点 | 未确认已安装 SDK 下的可靠字段及范围语义 | 未启用，不构造值或阈值 |
| 历史训练状态 | 安装版本有逐日期的 `get_training_status(cdate)` | 不代表有可用历史返回；未启用，不批量逐日探测 |
| 训练准备度、恢复时间 | 有 `get_training_readiness(cdate)`；活动模型原有 `garmin_recovery_time_seconds` | 未验证真实数据、账号支持和字段语义；本次不在训练负荷 API/图表暴露这类恢复信息 |

Garmin 对原生训练负荷提供的是基于 EPOC 的设备指标（[Garmin 指标说明](https://support.garmin.com/en-GB/navionics/faq/SEkNpdGyhR917js0qQL3Q6/)）。活动负荷用设备分展示，不转换为 sRPE AU。

## 模型、同步与读链路

- **GaitLogic sRPE**：继续使用已有整堂训练估计口径（分钟 × 确认的整堂训练 RPE）；缺少整堂评分不补零，现有累计、风险规则及 HITL 不变。
- **Garmin 活动负荷**：复用 `external_activity` 已有三个 nullable 字段以及 `field_sources_json`。列表缺失不清除详情值；有效的 0 正常保存；每个已观察字段保存自己的同步时间，历史无时间不冒充新同步。已有手动、增量及有界历史任务复用原认证、互斥、退避和原始活动幂等流程。本阶段无需新增 DDL；旧活动需在现有许可内重新同步才可能获得新映射字段，未跑历史回填。
- **查询**：`GET /api/training-load/native?source=garmin_epoc&days=28`。服务端身份、功能开关、1–90 天窗口、最多 500 个设备活动，截断显式返回。训练日期、稳定活动引用和指标时间保留，不返回第三方账户 ID 或原始响应。同一活动走既有 Provider 幂等，不合并同日不同活动，也不把其他品牌副本加到 Garmin 图里。跨品牌总负荷、跨设备恢复状态均不计算。
- **客户端**：Web 和 Mobile 可切换 sRPE / Garmin，在 Garmin 视图用独立的纵轴按活动展示 28/90 天分数；训练效果以明细展示。两者都只读已保存数据，不触发额外 Garmin 请求。
- **Runner State / Gilo / MCP**：近 28 天最多 5 项作为可选的补充事实。当前规则风险、恢复评估、原有 OAuth 和 HITL 不变。仍使用已有 MCP 工具，字段缺失时不推断恢复、受伤概率或设备最佳区间。

## 快照与 COROS 下一步

`NativeDailyLoadSnapshot` 单独描述设备、日期和独立原生指标；目前仅是预留契约，没有快照表、运行中的任务或生产迁移。待授权后，对选定测试设备各执行一次低频只读 `get_training_status`、`get_training_readiness`，对比实际设备值、日期、量纲以及空数据；只有许可和响应契约确认后，才编写带隔离数据库预演的迁移。快照建议以内部用户、连接、设备、来源和设备日期作幂等作用域，使用现有同步租约、配额、退避及独立水位，保留来源且不根据活动分反推急/慢性负荷。

COROS 预留 `coros_native`，当前查询返回 `NOT_ENABLED`。待核实真实接口、授权、量纲和设备侧日期范围后独立接入；不得以 Garmin 活动字段或 sRPE 填补 COROS 原生负荷。无真实账号验证与真实 MySQL 结果时，不能标记为完整生产就绪。

## 实际验收

Windows 开发工作区；合成数据，查询隔离测试使用内存 SQLite；未用 Mock 代替跳过的 MySQL 验收。

| 项目 | 结果 |
| --- | --- |
| `python -m pytest -p no:cacheprovider -q`（native load、Runner State API、Agent Rule Tools、Garmin Auth/RPE/同步、MCP facts/HTTP） | 114 通过，0 失败；13 项隔离 MySQL 因连接不可用跳过 |
| `npm --prefix web test` / `run typecheck` / `run build` | 231 通过；类型检查与构建成功 |
| `npm --prefix mobile run verify` / `run test:components` | 77 项逻辑、46 项组件通过 |
| HBuilderX 5.34 `launch mp-weixin` / `launch app-android`（`--compile true`） | 均报告编译成功；未做真机视觉验收 |
| 真实 Garmin 低频只读接口验证、急慢性快照、真实 COROS | 未执行；未宣称可用 |
