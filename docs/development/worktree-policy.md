# GaitLogic 单主工作区开发政策

GaitLogic Planner 当前采用单主工作区开发策略。唯一用于日常开发、调试、启动服务、
运行测试和修复缺陷的目录是：

```text
E:\我的项目\Gaitlogic-planner
```

旧 worktree 只作为历史残留或临时只读检查使用。除非维护者明确要求，不得在旧
worktree 中继续开发，也不得创建版本专属、agent、release 或 validation worktree。

每次开始工作前先在目标终端执行：

```text
git rev-parse --show-toplevel
git branch --show-current
git rev-parse --short HEAD
git status --short
```

如果仓库根目录不是上述主工作区，应停止启动、调试或写入操作并切回主工作区。
启动脚本必须从自身位置解析仓库根目录，不能硬编码旧 worktree 路径。

旧 worktree 的处理规则：

- Dirty worktree 必须保留，禁止强制删除、reset 或覆盖。
- Clean worktree 只有在 HEAD 已被主分支包含后，才能标记为可移除。
- 删除操作由维护者人工执行；自动化任务只输出建议命令，不执行删除。
- 禁止在 worktree 之间整库复制，只允许经过文件级 diff 审核的定向迁移。

## 临时 Worktree 准入与上限

- 默认保持 **1 个主工作区 + ≤ 2 个临时活跃 Worktree**；超出须说明原因并优先回收过期目录。
- 仅在以下场景按需创建临时 Worktree，且须事先获得授权并说明目的、基线 SHA、分支名、生命周期及回收条件：
  1. 多 Agent 并行且修改范围互不重叠；
  2. 高风险架构实验；
  3. 数据库迁移隔离验证；
  4. 独立集成；
  5. 紧急修复与当前未提交工作冲突。

## 分支生命周期与权限边界

- 新分支须具备明确任务边界，采用轻量化命名：`master`、`feat/*`、`fix/*`、`integration/*`、`experiment/*`、`archive/*`。
- 正式发布使用版本 Tag；已合并并通过验收的分支进入清理候选，未经批准不得自动删除。
- **权限严格分离**：提交（commit）、合并（merge）、推送（push）和部署（deploy）各自需要明确授权，不得默认串联。

## 任务收尾必报项（Workspace Closeout）

每次开发任务结束时明确区分以下 10 种状态，不得仅汇报“开发完成”而遗漏交付状态：

- `IMPLEMENTED` / `VERIFIED` / `REVIEWED` / `AWAITING_APPROVAL` / `COMMITTED` / `MERGED` / `PUSHED` / `RELEASED` / `CLOSED` / `BLOCKED`

并主动汇报：

1. 实际开发目录、当前分支及 HEAD；
2. staged / unstaged / untracked 与其他任务遗留 WIP（不得为追求干净擅自丢弃或混提）；
3. 实际测试与基于真实 diff 的审查结果（安全、权限、事务、兼容性及回归风险），默认以简明 Decision Brief 呈现；
4. 开发记录（`docs/development/`）与更新历史（`docs/更新历史.md`，未发布内容归入 Unreleased / 待发布，不得描述为已上线）状态；
5. 版本判断（见下方版本来源表）；
6. 建议提交信息与待批准的交付操作（提交/合并/推送/部署权限分离；如当前任务已获对应明确授权且变更范围未变则连续执行）；
7. 临时 Worktree 是否满足回收条件及是否存在独有资产。

## 版本来源矩阵

每次任务结束须做版本判断（非必要不升版；正式发布前核对配置、更新历史、构建产物与运行时版本）：

| 维度 | 权威来源 |
|---|---|
| Product / Backend Version | `pyproject.toml` (`project.version`)、`server/main.py` (`version`)、`server/api/routes/health.py` |
| Web Version | `web/package.json`（经 `vite.web.config.mjs` 注入 `__APP_VERSION__`） |
| Mobile Version | `mobile/package.json`、`mobile/config/environment.ts` (`mobileVersion`) |
| Gilo Version | 随 Product Version 演进（文档与阶段记录见 `docs/development/gilo-*`） |
| MCP Version | `server/mcp/catalog.py` (`PRODUCT_VERSION` / `MCP_SERVER_VERSION`) |
| Git Commit / Deployment Revision | `git rev-parse HEAD`、生产 `release-manifest.json` (`git_commit`) |

## 私有备份与公开边界

完整资产清单、私有备份 bundle、未公开源码、服务器访问信息、凭据及生产配置一律存于仓库外受控私有目录，严禁提交进公开仓库。

