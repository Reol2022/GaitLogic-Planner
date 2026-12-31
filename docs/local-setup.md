# 本地预览与功能开关 · Local setup

[中文快速开始](../README.md#快速开始) · [English quick start](../README-EN.md#quick-start) · [配置样例](../.env.example)

## Preview

Windows 隔离预览使用临时 MySQL 8 实例和虚构数据，无需运行 `init_db.py`。先按首页创建并激活虚拟环境，再从仓库根目录运行。此命令使用 PowerShell，要求本机已安装 MySQL **服务端**、Python 3.11+ 和 Node.js。

For a Windows preview with synthetic records, activate the virtual environment and run these commands from the repository root. Install MySQL Server 8 locally. No database initialization or project `.env` is needed.

```powershell
python -m pip install -e .
npm --prefix apps/web ci
# Only if mysqld.exe is missing from PATH, set this to your actual installation.
# $env:GAITLOGIC_MYSQLD = 'C:\Program Files\MySQL\MySQL Server 8.0\bin\mysqld.exe'
.\apps\web\scripts\start-local-preview.ps1
```

若 PATH 不含 `mysqld.exe`，取消路径设置行的注释并填入实际安装路径。启动器检查端口和依赖，等待后端就绪后打印本地账号。请使用 [本地工作台](http://127.0.0.1:5174)，不要将这个临时账号用于线上演示。输入 `q` 并回车可退出 Vite，正常退出后会清理临时实例。

Skip the path assignment if `mysqld.exe` is on PATH. Wait for the printed local credentials, open the [local workspace](http://127.0.0.1:5174), then type `q` and press Enter in the terminal to stop Vite and clean up the temporary instance.

| 服务 / Service | 常规开发 / Development | 隔离预览 / Preview |
| --- | --- | --- |
| MySQL | 3306 | 33972 |
| FastAPI | 8000 | 18732 |
| Vite | 5174 | 5174 |

## Proxy

标准 Web 工作台的请求默认使用 `/api`。Vite 开发与预览代理默认转发至本机 8000。若需连接其他后端，在启动 Vite 的终端显式设置目标，仅使用可信地址。客户端配置 `VITE_API_BASE_URL` 为绝对地址会绕过代理。不要把模型密钥写入前端变量。

The standard workspace uses `/api` by default. Override the Vite target in the shell that starts the server. Only use trusted endpoints. An absolute `VITE_API_BASE_URL` bypasses the proxy. Keep model credentials on the server.

```powershell
$env:VITE_DEV_API_PROXY_TARGET = 'http://127.0.0.1:8000'
npm --prefix apps/web run dev -- --host 127.0.0.1
```

```bash
VITE_DEV_API_PROXY_TARGET=http://127.0.0.1:8000 npm --prefix apps/web run dev -- --host 127.0.0.1
```

## Feature flags

以下为常规开发的后端配置，修改根目录 `.env` 后重启 API。隔离预览使用单独的开关和合成数据。启用外部模型或设备前，请核对将发送的数据及服务提供方。

Edit the root `.env` and restart the API. The isolated preview has its own settings. Review data sharing before enabling external providers.

| 能力 / Feature | 配置 / Configuration |
| --- | --- |
| AI 课表与周复盘 / Plans and reviews | 配置 `AI_API_KEY`、`AI_BASE_URL`、`AI_MODEL`。按需覆盖 `WEEKLY_REVIEW_MODEL`。示例占位值不能用于真实请求。 |
| Gilo | `COACH_AGENT_ENABLED=false`。启用时配置 `COACH_AGENT_API_KEY`、`COACH_AGENT_BASE_URL`、`COACH_AGENT_MODEL`。关闭时可体验[规则答复](agent/coach-agent-demo-v1.md)。 |
| 知识检索 / RAG | `COACH_AGENT_KNOWLEDGE_RETRIEVAL_ENABLED=false`。先按[维护指南](rag/rag-2.0-architecture-and-maintenance.md)准备索引，核对[索引工具](../scripts/knowledge_index.py)的索引 ID 与 `COACH_AGENT_KNOWLEDGE_INDEX_ID`。 |
| 对话排课 / Conversational planning | `GILO_TRAINING_PLANNER_ENABLED=false`。跑后小结和课表操作由 `GILO_POST_RUN_ENABLED`、`GILO_PLAN_ACTIONS_ENABLED` 单独控制。 |
| 日常训练 / Daily training | `SIMPLIFIED_WORKFLOW_ROLLOUT_MODE=all`。负荷恢复与记录补录分别为 `TRAINING_READINESS_ROLLOUT_MODE=off`、`WORKOUT_IMPORT_ROLLOUT_MODE=off`。 |
| [Garmin](deployment/garmin-smart-sync.md) | `GARMIN_SYNC_ROLLOUT_MODE=off`、`GARMIN_SMART_SYNC_ENABLED=false`。同步依赖后台工作进程。 |
| [MCP](mcp/TOOL_REGISTRY.md) | `MCP_HTTP_ENABLED`、`MCP_OAUTH_ENABLED`、`MCP_TRAINING_PLAN_WRITE_ENABLED`、`MCP_TRAINING_PLAN_DIRECT_WRITE_ENABLED` 默认为 false。读取可按条件入队同步，直接写入还需独立授权与用户主动开启。 |
| 安全控制 / Security | `SECURITY_CONTROLS_ENABLED=false`。启用前核对[部署与数据库迁移](DEPLOYMENT.md)。 |

## Verification

在仓库根目录运行。后端集成测试使用[隔离 MySQL](development/mysql-integration-setup.md)，请勿连接生产库。

Run from the repository root. Use an isolated MySQL database for integration tests.

```bash
python scripts/check_readme_links.py
python -m pytest -q
npm --prefix apps/web run typecheck
npm --prefix apps/web test
npm --prefix apps/web run build
```
