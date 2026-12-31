<div align="center">

# GaitLogic Planner

**让每一次训练，都成为下一份计划的依据。**

面向认真备赛跑者的开源训练管理平台，支持自托管。

[**线上演示**](https://gait.reol2020.cn) · [快速开始](#快速开始) · [界面预览](#系统介绍) · [技术架构](#技术架构) · [文档中心](docs/README.md) · [English](README-EN.md)

[![v0.18.0](https://img.shields.io/badge/version-v0.18.0-1855b0?style=flat-square)](docs/更新历史.md) [![AGPL-3.0-only](https://img.shields.io/badge/license-AGPL--3.0--only-087f75?style=flat-square)](LICENSE) ![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776ab?style=flat-square) ![Vue 3](https://img.shields.io/badge/Vue-3-278263?style=flat-square) · [更新历史](docs/更新历史.md)

</div>

## 为什么选择 GaitLogic

课表在 Excel 里，跑步记录在手表上，跑完后的感受留在笔记里。到了周日，怎么判断下周的训练还合不合适？

- **对照计划与实际。** 在同一天查看计划、活动分段和主观强度，区分计划外跑步和已完成的课表。
- **追溯建议依据。** Gilo 结合个人训练记录回答问题，启用知识检索后可查看引用来源和适用限制。
- **自己决定如何调整。** 逐项查看下周课表的变化，修订、拒绝或批准提案。
- **掌握数据访问权。** 可在自己的服务器运行，按需接入设备、模型服务和外部助手。

## 核心功能

| 模块 | 可以做什么 | 本地使用条件 |
| --- | --- | --- |
| 训练计划 | 编排周期、训练块、每日课表，导入 [Excel 模板](templates/plan-import-template.xlsx) | 基础功能 |
| 训练记录 | 查看今日训练，填写主观强度（RPE）和完整日志 | 基础功能，历史记录批量补录需开启 |
| 进度与配速 | 对照日历、近 7/28 天跑量，计算 VDOT 和训练配速 | 基础功能，负荷与恢复另行开启 |
| AI 课表 | 生成、预览和确认应用草稿 | 需模型配置，对话排课另有开关 |
| Gilo 教练 | 查询训练事实、解释数据、查看引用 | 默认提供规则答复，模型与 RAG 分别启用 |
| 每周复盘 | 汇总完成情况，审阅下周调整 | 周统计可独立使用，智能生成依赖模型 |
| Garmin 与 MCP | 同步活动，授权外部助手访问训练数据 | 设备同步、远程 MCP 与计划写入默认关闭 |

## 智能训练

**问 Gilo**　“这周比上周少跑了多少？哪些课没按计划完成？” Gilo 可以调取课表与活动，区分漏记和未完成的训练。资料不足时，会说明哪些结论还无法确认。

**制定课表**　提供目标赛事、近期跑量与可训练日，先查看 AI 草稿和日历冲突，确认后再应用。

**调整下一周**　例如，周二的 8 km 拟改为 6 km，周四的 10 km 拟改为 8 km，其余安排不变。周复盘会展示差异，批准后服务端再次核对权限与数据时效。此例只演示操作。

> AI 课表和周复盘提案都需要用户确认。训练建议仅供参考，不能替代医疗诊断或专业指导。

## 快速开始

- **直接体验**　打开[线上演示](https://gait.reol2020.cn)，从「今日训练」进入「训练中心」查看计划与活动。请使用虚构数据，勿提交真实健康信息或设备凭据。
- **本地体验**　Windows 用户可按[隔离预览指南](docs/local-setup.md#preview)启动带合成数据的临时环境。
- **运行自己的实例**　按下方步骤启动本地开发环境。生产部署见[部署指南](docs/DEPLOYMENT.md)。

### 1. 准备环境

安装 Python 3.11+、Node.js 22 LTS（含 npm）和 MySQL 8。以下命令在仓库根目录运行，已有源码可跳过前两行。

```bash
git clone https://github.com/Reol2022/GaitLogic-Planner.git
cd GaitLogic-Planner
python -m venv .venv
```

激活虚拟环境。PowerShell 使用 `.\.venv\Scripts\Activate.ps1`，Bash / zsh 使用 `source .venv/bin/activate`。

```bash
python -m pip install -e .
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

首次安装时将 [`.env.example`](.env.example) 复制为 `.env`，保留已有配置。填写 `MYSQL_HOST`、`MYSQL_PORT`、`MYSQL_USER`、`MYSQL_PASSWORD`、`MYSQL_DATABASE`，将上一步生成的随机值填入 `JWT_SECRET_KEY`。基础训练功能无需模型密钥。

### 2. 启动后端

启动 MySQL 服务，选择独立开发库。初始化脚本会建库、建表并执行升级，账号需有相应权限。

```bash
python scripts/init_db.py
python -m uvicorn server.main:app --reload
```

检查 [API 健康状态](http://127.0.0.1:8000/api/health)，预期返回 `{"status":"ok"}`。

### 3. 启动 Web 工作台

在第二个终端运行。开发代理默认将 `/api` 转发至 `http://127.0.0.1:8000`，启动前请检查已有的 `VITE_DEV_API_PROXY_TARGET` 覆盖项。

```bash
npm --prefix apps/web ci
npm --prefix apps/web run dev -- --host 127.0.0.1
```

打开 [本地工作台](http://127.0.0.1:5174)，注册并登录。在「训练工具箱」创建训练周期和当天课表，在「今日训练」记录一次反馈，再到「训练中心」核对完成情况。

## 文档入口

- [文档中心](docs/README.md) · [本地配置与功能开关](docs/local-setup.md) · [部署指南](docs/DEPLOYMENT.md)
- [Gilo 教练](docs/agent/coach-agent-demo-v1.md) · [RAG 索引与维护](docs/rag/rag-2.0-architecture-and-maintenance.md) · [周复盘工作流](docs/weekly-review/langgraph-weekly-review-v1.md)
- [Garmin 同步](docs/deployment/garmin-smart-sync.md) · [MCP 工具与授权范围](docs/mcp/TOOL_REGISTRY.md) · [数据库结构](sql/schema.sql)

部分 MCP 查询在授权条件下会排队触发同步。外部写入另受功能开关、用户授权与独立权限范围控制。

## 系统介绍

以下界面使用虚构数据，展示工作区中的待发布功能。线上演示的版本与启用项可能不同。

### 今日训练

查看当天课表、配速目标和近期跑量，跑后直接记录主观强度。

![今日训练工作台](docs/assets/readme/desktop-today.png)

### 训练日历

选中一天即可对照目标、实际距离、配速和当天活动。

![训练日历与活动详情](docs/assets/readme/desktop-training-calendar.png)

### Gilo 教练

在对话中对照训练记录，展开查看引用来源和适用条件。

![Gilo 问答与知识依据](docs/assets/readme/desktop-gilo-coach.png)

### 手机网页端

<p align="center"><img src="docs/assets/readme/mobile-today.png" alt="手机网页端今日训练与快捷反馈" width="320" /></p>

### 技术架构

![前端、FastAPI、训练服务、AI、RAG、MCP 与数据存储](docs/architecture/01-system-layered.png)

<details>
<summary>Gilo 教练的证据检索与推理</summary>

![只读工具、证据评估与输出校验](docs/architecture/02-gilo.svg)

</details>

<details>
<summary>周复盘与自适应调整</summary>

![周训练事实、调整提案、审批与回滚，里程为示例](docs/architecture/03-weekly.svg)

</details>

[下载三张架构图（PDF）](docs/architecture/GaitLogic-Layered.pdf)

| 技术领域 | 主要组件 |
| --- | --- |
| Web 与移动端 | Vue 3 · TypeScript · Vite · Element Plus · ECharts · uni-app |
| 后端与存储 | FastAPI · Pydantic 2 · SQLAlchemy 2 · MySQL 8 · openpyxl |
| AI 与检索 | OpenAI 兼容接口 · LangGraph · BM25 · RRF · 可选 Qdrant |
| 集成与验证 | MCP · OAuth · OpenTelemetry · pytest · Vitest |

<details>
<summary>项目目录</summary>

```text
apps/web/         Vue 3 标准工作台
web/ · mobile/    uni-app 跨端工程
packages/shared/  共享契约与样式
server/           API、训练服务、智能体与 MCP
planner_core/     配置与数据模型
knowledge/        公共知识清单与知识卡
sql/ · scripts/   数据库结构与维护脚本
tests/ · docs/    测试与文档
```

</details>

## 参与贡献

欢迎反馈训练场景、改进设备适配、补充测试或参与 Gilo 评测。请先阅读[贡献指南](CONTRIBUTING.md)。提交问题时请移除真实训练记录、账号、密钥和令牌。安全漏洞请按[安全策略](SECURITY.md)私下报告。

## 项目边界与许可

项目专注个人跑步训练管理，不提供社交动态、商城或医疗诊断。

[AGPL-3.0-only](LICENSE) · [开源治理](OPEN_SOURCE_POLICY.md) · [商标说明](TRADEMARK.md)
