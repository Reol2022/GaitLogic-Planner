# 中英文 README 重写与新版 Web 界面实拍记录

- **日期**：2026-12-30
- **工作区**：`E:\我的项目\Gaitlogic-planner`（分支 `master`，基线 HEAD `8671e2d`）
- **状态**：`IMPLEMENTED` / `VERIFIED` / `REVIEWED` / `AWAITING_APPROVAL`（未提交、未推送、未升版、未部署）

## 范围与决策

1. **文档重写**：参考 Excalidraw 的简洁导航与 Immich 的实拍介绍方式，重写 [README.md](../../README.md) 与 [README-EN.md](../../README-EN.md)，保持中英文结构一致、标题无 emoji 以保证 GitHub / Gitee 锚点兼容。
2. **锚点同步**：更新 [docs/README.md](../README.md) 中指向 `README.md` 的 `#系统介绍` 与 `#快速开始` 锚点。
3. **保留历史资产与既有改动**：移除两份 README 对旧 `docs/images/`、`docs/assets/coach-agent/`、`docs/assets/runner-state/`、`docs/assets/training-readiness/` 及 `v014-*` 的引用，但未删除任何历史图片文件；完整保留工作区内原有的其他未提交修改（`apps/web/src/views/AIPlanGenerator*`、`mobile/`、`web/`、`legacy/` 等）。
4. **不修改业务代码与知识语料**：本任务仅更新文档与 `docs/assets/readme/` 截图，未改动前后端业务代码或 `knowledge/`。

## 核对的仓库事实

| 维度 | 实际值 | 来源 |
| --- | --- | --- |
| 产品 / 后端 / `apps/web/` 版本 | `0.18.0` | `pyproject.toml`、`server/main.py`、`apps/web/package.json`、`server/mcp/catalog.py` |
| 统一移动端包版本 | `0.1.0` | `web/package.json`、`mobile/package.json` |
| 开源许可证 | `AGPL-3.0-only` | 根目录 `LICENSE`、`OPEN_SOURCE_POLICY.md` §4 |
| 已发布版本 / 本地状态 | 最新已发布 `v0.18.0`；`apps/web/` 新版工作台为 `待发布 / Unreleased` | `docs/更新历史.md` |
| 新版 Web 开发启动 | `apps/web/`（端口 `5174`），需显式设置 `VITE_DEV_API_PROXY_TARGET=http://127.0.0.1:8000` | `apps/web/vite.config.ts`、`apps/web/.env.development` |
| 默认功能开关 | `SIMPLIFIED_WORKFLOW_ROLLOUT_MODE=all`；`COACH_AGENT_ENABLED=false`、`COACH_AGENT_KNOWLEDGE_RETRIEVAL_ENABLED=false`、`TRAINING_READINESS_ROLLOUT_MODE=off`、`WORKOUT_IMPORT_ROLLOUT_MODE=off`、`GARMIN_SYNC_ROLLOUT_MODE=off`、`GARMIN_SMART_SYNC_ENABLED=false`、`MCP_*=false`、`GILO_POST_RUN_ENABLED=false`、`GILO_PLAN_ACTIONS_ENABLED=false` | `.env.example` |

## 实拍截图清单（`docs/assets/readme/`）

所有截图均由 Antigravity 浏览器子代理在本地隔离演示环境（临时 MySQL 8 + FastAPI `http://127.0.0.1:8000` + `apps/web/` `http://127.0.0.1:5174`）实拍，使用 100% 虚构演示账号与训练数据（`demo_runner` / 昵称「林远」，周期「2027 春季半马备赛」），未连接生产数据库、真实 Garmin 账号或外部 LLM。

| 文件 | 采集视口 | 实际 PNG 尺寸 | 文件大小 | 内容摘要 |
| --- | --- | --- | --- | --- |
| `desktop-today.png` | `1440×1000` | `1024×711` | `193,961 B` | 今日训练工作台：4 项核心指标、当日 M 配速稳态跑 10 km、Session RPE、Gilo 摘要、恢复与训练状态、滚动 7 天跑量图（48.5 km）、接下来安排 |
| `desktop-training-calendar.png` | `1440×1000` | `1024×711` | `160,212 B` | 训练中心 → 日历：月度汇总（198.3 km / 24 天 / 24/26 天 / 94%）、12 月月历及选中日期 `2026-12-29`（5×1000m 间歇跑）详情面板 |
| `desktop-gilo-coach.png` | `1440×1000` | `1024×711` | `174,266 B` | Gilo 教练：完整一轮问答（用户提问 + 回复 + 数据表 + 右侧实时训练上下文）及展开的训练知识依据卡片（真实语料文档 `daniels-marathon-pace`，标记「二手资料」） |
| `mobile-today.png` | `390×844` | `390×844` | `94,192 B` | 手机网页端今日训练：等宽当日课表卡、Session RPE 快捷反馈、Gilo 摘要与底部浮动导航栏（今日 / 训练 / Gilo / 工具 / 我的） |

*说明*：Antigravity 浏览器子代理输出桌面 `1440×1000` 视口截图的最大边长为 `1024px`，因此三张桌面 PNG 按 `1.44` 比例输出为 `1024×711`；手机 `390×844` 视口输出为原生 `390×844`。

## 验证结果

1. **快速开始本地联调**：临时 MySQL 8 + FastAPI (`http://127.0.0.1:8000/api/health` -> `{"status":"ok"}`) + `apps/web/` (`VITE_DEV_API_PROXY_TARGET=http://127.0.0.1:8000`, `http://127.0.0.1:5174/` HTTP 200, 代理 `http://127.0.0.1:5174/api/health` -> `{"status":"ok"}`) 验证通过。
2. **静态链接 / 锚点 / 图片校验**：脚本检查 `README.md`、`README-EN.md`、`docs/README.md`，所有相对链接存在、所有 `#anchor` 与标题 slug 匹配、无旧截图引用、4 张新图在两份 README 中均已引用且 `alt` 非空。
3. **浏览器渲染预览（`1440×1000`）**：
   - `/preview/zh` 与 `/preview/en` 均 HTTP 200、无横向溢出；
   - 6 枚外部徽章均 HTTP 200 并正常显示；
   - 4 张本地截图在两页均 HTTP 200 并可见，`mobile-today.png` 渲染宽度 `322px`（`<= 360px`）；
   - 中文 5 项与英文 5 项顶部导航锚点均存在对应 `#id` 且点击可正常滚动定位；
   - 扩充后的 `核心功能` / `Core Features`（闭环图 + 4 阶段表 + 4 组子模块）、`快速开始`（最小 `.env` + 双 shell 命令 + 开关表 + 体验路径）、分类 `文档入口` 表、4 张截图逐项要点、架构图与技术栈表、范围对照表均渲染正常，无损坏标签或转义残留。

## 已知限制

- 本次实拍时演示后端按 `.env.example` 关闭了 `MCP_TRAINING_PLAN_WRITE_ENABLED`，浏览器网络面板记录了后台请求 `GET /api/training-plan-write/proposals` 返回 `404`（页面 UI 无报错弹窗或异常提示）。
- `README-EN.md` 中展示的界面截图当前仍为中文 UI，已在英文 README 中明确说明（`The UI is currently Chinese-first`）。
- 尚未在真实 GitHub / Gitee 远端页面渲染确认，提交并推送后建议复核远端展示效果。
- 手机截图展示的是首屏（今日课表、Session RPE、Gilo 摘要、底部导航），恢复卡片位于首屏下方折叠线外。
