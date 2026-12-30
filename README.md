<div align="center">

# GaitLogic Planner

面向严肃跑者的训练计划、执行记录、进度复盘与可解释 AI 教练工作台。

<p>
  <a href="docs/更新历史.md"><img alt="版本 v0.18.0" src="https://img.shields.io/badge/version-v0.18.0-1976d2?style=flat-square" /></a>
  <a href="LICENSE"><img alt="许可证 AGPL-3.0" src="https://img.shields.io/badge/license-AGPL--3.0-0d9488?style=flat-square" /></a>
  <img alt="Python 3.11+" src="https://img.shields.io/badge/Python-3.11+-3776AB?style=flat-square&logo=python&logoColor=white" />
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-0.115+-009688?style=flat-square&logo=fastapi&logoColor=white" />
  <img alt="Vue 3" src="https://img.shields.io/badge/Vue-3-42B883?style=flat-square&logo=vue.js&logoColor=white" />
  <img alt="MySQL 8.0+" src="https://img.shields.io/badge/MySQL-8.0+-4479A1?style=flat-square&logo=mysql&logoColor=white" />
</p>

<p>
  <a href="README-EN.md">English</a> ·
  <a href="#核心功能">核心功能</a> ·
  <a href="#快速开始">快速开始</a> ·
  <a href="#文档入口">文档入口</a> ·
  <a href="#系统介绍">系统介绍</a> ·
  <a href="#项目边界与开源治理">项目边界与开源治理</a> ·
  <a href="docs/更新历史.md">更新历史</a>
</p>

</div>

---

## 核心功能

GaitLogic Planner 解决的是严肃跑者常见的数据割裂问题：课表留在 Excel、活动留在手表、复盘和疑问散在聊天记录与笔记里。系统以多用户隔离为基础，围绕一条清晰的训练管理闭环组织全部能力：

```text
安排课表  →  执行与记录  →  查看进展  →  周复盘
   ↑                                        │
   └──────────── 确认后调整下周计划 ─────────┘
```

| 闭环阶段 | 解决的问题 | 关键能力 | 页面入口（`apps/web/`） |
| --- | --- | --- | --- |
| **1. 安排课表** | 课表维护零散、配速区间难统一 | 周期生命周期、训练块与每日课表、VDOT 配速与规则、Excel / AI 草稿导入 | `训练工具箱` · `AI 制定计划` · `数据管理` · `配速计算器` |
| **2. 执行与记录** | 每天不知道练什么、跑完懒得填表 | 今日课表、Session RPE 快捷反馈、完整训练日志、记录补录、可选设备同步 | `今日训练` · `训练日志` · `设备与同步` |
| **3. 查看进展** | 跑量、活动、完成率与负荷难以对照 | 滚动 7/28 天跑量、月历 / 所选周视图、独立活动明细、训练状态、负荷与恢复 | `训练中心`（进度 / 日历 / 活动）· `训练状态` · `负荷与恢复` |
| **4. 周复盘** | 复盘结论难落地、AI 建议缺少依据 | 确定性周统计、可审查下周调整提案、Gilo 可解释问答与知识引用、可选 MCP | `每周复盘与自适应调整` · `Gilo 教练` |

### 1. 安排课表

- **训练周期与训练块**：周期支持 `draft`、`active`、`completed`、`archived` 生命周期，同一账号同一时间最多保留一个 `active` 周期；切换新周期会结束旧当前周期并将未来未完成课表标记为 `superseded`，已完成日志、设备关联与复盘记录完整保留。
- **VDOT / 丹尼尔斯配速体系**：根据近期比赛成绩估算近似 VDOT，维护 `REC / E / M / T1 / T2 / I / R` 七档训练配速档案与个人配速规则。年龄 / 性别分级仅作独立参考说明，不会改写原始 VDOT 或训练配速区间。
- **标准模板与结构化课表导入**：支持下载标准 Excel 模板批量导入周期、训练块与每日计划，导入过程采用「草稿预览 → 冲突与差异核对 → 确认应用」，保护已完成计划不被误覆盖。
- **AI 制定计划（草稿模式）**：根据当前跑量、近期成绩、目标赛事、可训练天数与伤病/限制说明生成结构化课表草稿；支持异步任务、每日额度、冷却时间与缓存复用，并可导出为 Excel、CSV、Markdown、JSON、ICS 或手表参考 CSV。**草稿必须经用户主动确认后才能应用为正式计划。**

### 2. 执行与记录

- **今日训练默认落地**：登录后直接进入 `今日训练`，集中展示当天课表、目标配速、恢复状态摘要与近期跑量，避免新用户被复杂报表淹没。
- **快速反馈与完整训练日志**：支持直接点击 Session RPE（1–10）进行快速打卡，也可在完整日志中记录实际距离、时长、平均配速、平均心率、主课表现、睡眠、HRV、晨脉、腿感、疼痛与一句复盘。
- **已完成训练记录补录**：与未来课表导入分离，支持 JSON、Excel、CSV、结构化 TXT / Markdown 导入已完成的训练记录；应用前预览匹配计划与字段级差异，不静默覆盖手工填写的主观感受与复盘备注。
- **可选设备同步（Data Sync / Garmin）**：采用手动触发与后台任务队列结合，支持状态轮询、失败重试、去重与同日多段活动关联；默认可按开关关闭，开启后同步活动可自动或手动处理并写入 `WorkoutLog`。

### 3. 查看进展

- **训练中心三视图（进度 / 日历 / 活动）**：聚合滚动 7/28 天跑量图（支持柱状 / 折线切换及缺失日真实断线）、训练类型分布、月历与所选周切换，以及独立活动列表与详情抽屉。
- **严谨的数据口径**：严格区分「本自然周实际跑量」与「滚动 7 天跑量」，独立呈现「训练天数」「独立活动次数」「课表完成次数」与「里程完成率」，并分离计划外活动、正式计划内容与已确认休息日。
- **训练状态与负荷恢复**：`Runner State` 与 `负荷与恢复` 基于确定性规则整合最近 7 天滚动负荷、28 天个人基线、恢复打卡与数据质量说明；支持手动历史快照与趋势对比，数据不足时显式标注「仅供参考」，不输出虚假的伤病概率或疲劳总分。

### 4. 周复盘与可解释教练

- **智能周复盘与自适应调整**：先由服务端计算确定性 Weekly Facts 并经规则引擎判断，再生成可审查的下周调整 Proposal Diff。只有用户显式批准并通过服务端重新校验与事务检查后，才会生成新计划版本，同时保留审计与回滚能力。
- **Gilo 洛教练（单一持续主对话）**：采用只读工具取数与确定性规则边界，避免模型脱离训练事实自由发挥：

```text
训练事实（只读工具） → 确定性规则引擎（决策边界） → 训练知识 RAG（服务端还原引用） → 受控模型解释 → Validator / 安全降级
```

- **可信知识依据与个人记忆**：服务端校验并物化知识引用（标题、来源、版本、证据等级与适用限制），支持点击查看术语解释与结构化指标卡；跨会话记忆默认需用户授权，个体观察处于受控模式，模型无法直接写入正式计划。
- **可选 MCP 接入**：仓库提供默认 6 项只读 MCP 工具用于查询计划、近期训练、跑者状态、知识检索、单次活动详情与独立授权的恢复趋势；另有默认关闭的本地课表写入提案能力，不向运动设备下发课表。

> [!IMPORTANT]
> **AI 与训练安全边界**：所有 AI 生成的课表草稿与周复盘调整提案默认仅保存为草稿，须由用户确认后才能应用为正式计划。系统输出用于训练管理与趋势参考，**不构成医疗诊断、康复建议或专业教练处方**；出现持续疼痛或异常疲劳时，请降低训练强度并寻求专业人员评估。

**当前版本与发布状态**：仓库当前最新已发布版本为 **`v0.18.0`**（见 [更新历史](docs/更新历史.md)）。下文展示的新版 `apps/web/` 工作台与实拍截图对应当前本地主工作区（`待发布 / Unreleased`），尚未部署到生产环境。

## 快速开始

环境要求：**Python 3.11+**、**Node.js 18+（建议 20+）**、**MySQL 8.0+**（业务与集成测试仅使用 MySQL，不使用 SQLite 替代）。

### 1. 配置环境变量

```bash
cp .env.example .env
```

编辑 `.env`，至少填写数据库连接与认证密钥；如需启用 AI 课表生成，再配置兼容 OpenAI 接口的模型服务：

```env
MYSQL_HOST=127.0.0.1
MYSQL_PORT=3306
MYSQL_USER=root
MYSQL_PASSWORD=your_password
MYSQL_DATABASE=gaitlogic_planner

JWT_SECRET_KEY=please-change-this-to-a-long-random-secret
ACCESS_TOKEN_EXPIRE_DAYS=7

# 可选：AI 课表生成（OpenAI-compatible）
AI_API_KEY=your_api_key
AI_BASE_URL=https://api.deepseek.com
AI_MODEL=deepseek-v4-flash
AI_TIMEOUT_SECONDS=120
```

### 2. 启动后端 API

```bash
python -m pip install -e .
python scripts/init_db.py
uvicorn server.main:app --reload
```

后端默认监听 `http://127.0.0.1:8000`，交互式 OpenAPI 文档位于 `http://127.0.0.1:8000/docs`。

### 3. 启动新版 Web 工作台（`apps/web/`）

`apps/web/` 是当前新版标准 Web 工作台（默认端口 `5174`，`apps/web/.env.development` 已配置 `VITE_API_BASE_URL=/api`）。请显式将 Vite 开发代理指向本地后端：

```powershell
# PowerShell
cd apps/web
npm install
$env:VITE_DEV_API_PROXY_TARGET = "http://127.0.0.1:8000"
npm run dev
```

```bash
# Bash / zsh
cd apps/web
npm install
VITE_DEV_API_PROXY_TARGET=http://127.0.0.1:8000 npm run dev
```

打开 `http://127.0.0.1:5174`。如果本机已安装 MySQL 8 服务端程序且只想快速体验隔离合成数据，可直接参考 [apps/web/scripts/start-local-preview.ps1](apps/web/scripts/start-local-preview.ps1)（该脚本创建临时隔离库，不会改动现有业务库或 `.env`）。

> [!NOTE]
> `apps/web/vite.config.ts` 在未设置 `VITE_DEV_API_PROXY_TARGET` 时会回退到远端默认地址。本地开发与联调时，请务必显式指定 `http://127.0.0.1:8000`。

### 4. 默认功能开关（以 `.env.example` 为准）

| 配置项 | 默认值 | 说明 |
| --- | --- | --- |
| `SIMPLIFIED_WORKFLOW_ROLLOUT_MODE` | `all` | 简化日常训练闭环入口默认全量开启 |
| `COACH_AGENT_ENABLED` | `false` | Gilo 教练外部模型默认关闭（关闭时走确定性只读回退） |
| `COACH_AGENT_KNOWLEDGE_RETRIEVAL_ENABLED` | `false` | 训练知识 RAG 检索默认关闭，需离线构建索引后启用 |
| `TRAINING_READINESS_ROLLOUT_MODE` | `off` | 负荷与恢复灰度默认关闭（可选 `off` / `allowlist` / `all`） |
| `WORKOUT_IMPORT_ROLLOUT_MODE` | `off` | 训练记录补录导入灰度默认关闭 |
| `GARMIN_SYNC_ROLLOUT_MODE` / `GARMIN_SMART_SYNC_ENABLED` | `off` / `false` | Garmin 同步与智能自动同步默认关闭 |
| `MCP_HTTP_ENABLED` / `MCP_OAUTH_ENABLED` / `MCP_TRAINING_PLAN_WRITE_ENABLED` | `false` | 远端 MCP HTTP、OAuth 授权与课表写入默认关闭 |
| `GILO_POST_RUN_ENABLED` / `GILO_PLAN_ACTIONS_ENABLED` | `false` | 跑后小结与 Web 课表操作默认关闭 |
| `SECURITY_CONTROLS_ENABLED` | `false` | 增强安全准入与限流控制默认关闭（启用前需先执行迁移） |

### 5. 首次体验路径与本地验证

打开 `http://127.0.0.1:5174` 后，推荐按以下顺序体验闭环：

1. 注册并登录账号（多用户数据完全隔离），按需浏览新手引导；
2. 进入 `训练工具箱`，通过 `AI 制定计划` 生成草稿、`数据管理` 导入标准 Excel 模板，或手动创建训练周期与课表；
3. 每天在 `今日训练` 查看安排、填写 Session RPE / 完整日志与恢复打卡；
4. 在 `训练中心`（进度 / 日历 / 活动）、`Gilo 教练` 与 `每周复盘与自适应调整` 中查看进展并规划下一周。

常用验证命令：

```bash
# 后端（无隔离 MySQL 时集成测试会自动跳过，不会切换 SQLite）
python -m pytest -q

# 新版 Web
cd apps/web
npm run typecheck
npm test
npm run build
```

## 文档入口

| 分类 | 文档 |
| --- | --- |
| **总览与版本记录** | [完整文档中心](docs/README.md) · [更新历史](docs/更新历史.md) · [开发与工作区规范](docs/development/worktree-policy.md) |
| **部署与数据库** | [部署说明](docs/DEPLOYMENT.md) · [重新部署脚本](docs/REDEPLOY.md) · [数据库设计](md/数据库设计.md) · [Excel 字段映射](md/Excel字段映射.md) · [后端学习指南](md/BACKEND_LEARNING_GUIDE.md) |
| **训练状态与周复盘** | [Runner State 数据模型](docs/training-knowledge/runner-state-model-v1.md) · [Runner State 推断规则](docs/training-knowledge/runner-state-inference-v1.md) · [每周训练事实模型](docs/weekly-review/weekly-facts-domain-v1.md) · [每周训练数据质量](docs/weekly-review/weekly-facts-data-quality-v1.md) · [周复盘工作流](docs/weekly-review/langgraph-weekly-review-v1.md) |
| **Gilo、RAG 与评测** | [Coach Agent 架构](docs/agent/coach-agent-architecture-v1.md) · [Coach 示例与启动](docs/agent/coach-agent-demo-v1.md) · [训练知识引用界面与边界](docs/rag/training-knowledge-reference-ui-v1.md) · [Coach 评测结果](docs/agent/evaluation/results/coach-agent-eval-v1.md) · [学习与架构资料索引](docs/learning/README.md) |
| **设备同步与 MCP** | [Garmin Smart Sync](docs/deployment/garmin-smart-sync.md) · [MCP 本地课表写入](docs/MCP_TRAINING_PLAN_WRITE.md) · [MCP 工具与权限目录](docs/mcp/TOOL_REGISTRY.md) |
| **开源与安全治理** | [LICENSE](LICENSE) · [开源与项目治理规则](OPEN_SOURCE_POLICY.md) · [贡献指南](CONTRIBUTING.md) · [安全策略](SECURITY.md) · [商标使用说明](TRADEMARK.md) |

## 系统介绍

以下截图均通过 Antigravity 浏览器在本地隔离演示环境中对新版 `apps/web/` 实拍，全部账号、课表、日志、恢复打卡与问答记录均为纯虚构演示数据，对应本地主工作区 `待发布 / Unreleased` 状态。

### 今日训练（桌面端）

![GaitLogic Planner 桌面端今日训练工作台，展示 4 项核心指标、当日 M 配速稳态跑课表、恢复摘要与滚动 7 天跑量图](docs/assets/readme/desktop-today.png)

- **顶部 4 项互补指标条**：分离展示本自然周实际跑量（`17.2 km`）、近 7 天独立活动数（`5 条`）、近 7 天训练天数与课表完成数（`5 天`）以及近 7 天负荷变化（`+8.9%`）。
- **当日主课表卡**：集中呈现训练内容（`M 配速稳态跑 10 km`）、目标配速、训练类型语义标签、按计划 / 按调整完成入口与 1–10 档 Session RPE 快捷反馈。
- **Gilo 摘要与恢复状态**：右侧卡片聚焦当日可执行提示与「疲劳信号 / 跑者趋势 / 恢复打卡」3 项核心状态，详细规则与数据质量按需下钻查看。
- **滚动跑量与后续安排**：直接复用训练中心的滚动 7/28 天跑量柱状图，并在右下侧列出接下来的课表预告。

### 训练中心 · 日历（桌面端）

![GaitLogic Planner 桌面端训练中心日历视图，展示月度汇总、12 月训练月历与选中日期 2026-12-29 的训练详情面板](docs/assets/readme/desktop-training-calendar.png)

- **三级视图合一**：顶部通过滑动分段控件在「进度 / 日历 / 活动」之间切换，同时保留「每日课表」与「更多统计」快捷入口。
- **月度汇总口径清晰**：同时列出实际跑量 / 计划跑量（`198.3 km / 212.0 km`）、训练天数与独立活动条数（`24 天 / 24 条`）、课表完成天数（`24/26 天`）及里程完成率（`94%`）。
- **状态图例清晰直观**：月历格明确区分「有实际活动」「有正式计划」「已确认休息日」与「今天」高亮，并支持在「月历 / 所选周」与不同训练周期之间切换。
- **右侧选中日期详情**：点击任意日期（如 `2026-12-29`）即可对比计划内容、实际距离、均配、均心率、RPE 与当天活动列表，并一键进入编辑日志。

### Gilo 教练与知识依据（桌面端）

![GaitLogic Planner 桌面端 Gilo 教练页面，展示一轮基于演示训练记录的问答、表格汇总、右侧训练上下文及展开的训练知识依据卡片](docs/assets/readme/desktop-gilo-coach.png)

- **单一持续主对话 + 实时上下文栏**：左侧保持简洁对话流，右侧固定展示今日计划、训练准备度与非自动写入说明，减少在会话和训练数据之间来回切换。
- **事实先行的结构化回复**：将近期已完成训练整理为清晰对比表格，内联标注关键训练术语（如 `M 配速`、`RPE`），并明确给出保守执行建议与非医疗风险提示。
- **可核验的训练知识依据**：回复底部默认折叠展示去重后的「训练知识依据」，展开后可查看标题、来源摘要、知识版本、证据等级（如「二手资料」）及适用限制，全部引用由服务端校验并物化。
- **严格只读边界**：聊天界面不具备直接修改正式课表或数据库的权限，任何计划调整须经过独立授权与确认流程。

### 手机网页端（今日训练）

<p align="center">
  <img src="docs/assets/readme/mobile-today.png" alt="GaitLogic Planner 手机网页端今日训练页面，展示当日课表、Session RPE 快捷反馈、Gilo 摘要与底部导航栏" width="320" />
</p>

- **首屏优先秩序**：在 `390×844` 窄屏视口下自动收敛为单列等宽卡片，优先呈现日期与所属周期、当日课表、Session RPE 快捷打卡（`2×5` 触控布局）以及 Gilo 今日提示。
- **底部浮动导航**：隐藏桌面侧边栏，切换为液态玻璃底部导航栏（`今日 / 训练 / Gilo / 工具 / 我的`），兼顾单手操作与内容呼吸感。
- **统一视觉与交互语言**：顶栏集成设备同步状态、通知中心、深浅色切换与外观材质面板，桌面与手机网页端共享同一套 `apps/web/` 源码与设计令牌。

### 导航与核心入口

- **五项一级导航**：`今日训练`（`/today`）、`训练中心`（`/training-calendar`）、`Gilo 洛教练`（`/coach`）、`训练工具箱`（`/tools`）、`我的与设置`（`/my`）。
- **训练工具箱核心入口**：`AI 制定计划`、`负荷与恢复`、`配速计算器`、`数据管理`，以及 `训练状态`、`配速规则`、`设备与同步`、`每周复盘与自适应调整`、`训练周期管理`。
- **桌面效率增强**：支持 `Ctrl+K` 快捷导航面板、可折叠侧边栏、顶栏设备同步状态入口与全局铃铛通知中心。

### 系统架构与目录结构

```text
apps/web (Vue 3)  /  mobile (uni-app)
              │  REST / SSE (/api/*)
              ▼
      server/ (FastAPI API Layer)
   ┌──────────┼───────────┬────────────┐
   ▼          ▼           ▼            ▼
训练业务服务  确定性规则   Coach Agent   MCP 服务
& 同步队列    & 周复盘     & RAG 校验    (默认只读)
   └──────────┴───────────┴────────────┘
              │
              ▼
   MySQL 8.0+  ·  版本化知识索引 (var/)
```

```text
Gaitlogic-planner/
├── apps/web/          # 新版标准 Web 工作台（Vue 3 + TypeScript + Vite）
├── packages/shared/   # 共享设计令牌、动效与跨端契约
├── server/            # FastAPI 路由、服务、Coach Agent、RAG 与 MCP
├── planner_core/      # SQLAlchemy ORM 模型、配置与枚举
├── knowledge/         # 训练知识语料清单、摘要文档与来源元数据
├── sql/               # MySQL 表结构定义（暂不引入 Alembic）
├── scripts/           # 数据库初始化、知识索引与评测脚本
├── tests/             # pytest 单元测试与 MySQL 集成测试
└── docs/              # 设计文档、验收报告、更新历史与截图资源
```

| 层级 | 技术栈 |
| --- | --- |
| 前端 | Vue 3、TypeScript、Vite、Element Plus、ECharts、Axios |
| 后端 | FastAPI、SQLAlchemy 2.x、MySQL 8.0+、PyMySQL、Pydantic 2.x、pydantic-settings |
| AI / RAG / 工作流 | OpenAI-compatible SDK、LangGraph、BM25 / Dense Exact / Hybrid RRF（可选 Qdrant / Reranker） |
| 导入与工具 | openpyxl、MCP、pytest |
| 部署 | Gunicorn、Uvicorn Worker、Nginx |

## 项目边界与开源治理

| 聚焦范围（In Scope） | 明确不做（Out of Scope） |
| --- | --- |
| 训练周期、训练块、每日课表与训练日志管理 | 社交广场、动态流、私信系统 |
| VDOT 配速计算、配速档案与训练统计复盘 | 广告系统、付费订阅或商城 |
| 标准 Excel 课表导入与已完成训练记录补录 | 完整 GPS 轨迹或逐秒位置数据存储 |
| 负荷与恢复趋势、Runner State 与受控设备同步 | 医疗诊断、伤病概率预测或康复处方 |
| AI 课表草稿、自适应周复盘提案与可解释 Gilo 教练 | 让 AI 未经用户确认直接修改正式训练计划 |

- **版本说明**：产品 / 后端 / `apps/web/` 版本当前为 **`0.18.0`**（见 `pyproject.toml`、`server/main.py`、`apps/web/package.json`、`server/mcp/catalog.py`）；统一移动端工程（`web/`、`mobile/`）包版本当前为 **`0.1.0`**。
- **开源许可证**：本项目采用 **`AGPL-3.0-only`** 许可证，完整条款以根目录 [LICENSE](LICENSE) 为准。使用、修改与分发须遵守对应条款；若通过网络向用户提供修改版服务，需按许可证要求向相应用户提供对应源代码。
- **社区与治理**：[开源与项目治理规则](OPEN_SOURCE_POLICY.md) · [贡献指南](CONTRIBUTING.md) · [安全策略](SECURITY.md) · [商标使用说明](TRADEMARK.md)

提交 Issue 或 Pull Request 时，请勿附带真实用户数据、密钥、Token、数据库备份或未脱敏日志。发现安全漏洞请遵循 [SECURITY.md](SECURITY.md) 通过私密渠道报告。
