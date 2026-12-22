# 工作区恢复与移动端只读接口源码入仓记录

- **日期**：2026-12-22
- **范围**：恢复此前仅以部署叠加层形式存在、未进入正式 Git 主线的 `/api/mobile/*` 只读接口及对应 MCP 路由保护与测试。

## 实现内容与技术决策

1. **恢复运行时源码（3 个文件）**：
   - `server/api/routes/mobile.py`（`/api/mobile/training`、`/api/mobile/training/detail`、`/api/mobile/series`）
   - `server/schemas/mobile.py`
   - `server/services/mobile_read_service.py`
   - 所有路由仅使用现有 JWT `get_current_user` 上下文进行用户隔离，不接受调用方传入 `user_id`，仅执行只读查询并返回 `Cache-Control: no-store`。
2. **三方差异语义合入（2 个文件）**：
   - `server/main.py`：引入并注册 `mobile.router`（`/api` 前缀），完整保留既有 `v0.18.0` 版本、安全中间件及全部路由。
   - `server/mcp/http.py`：在 `McpHttpSecurityMiddleware` 中增加 `/mcp` 与 `/mcp/` 路径精确过滤（兼容 ASGI `root_path`），确保未匹配的 REST 路径返回标准 JSON `404` 而非误入 MCP Bearer 鉴权流程。
3. **测试纳入与临时补丁脚本处置**：
   - 纳入 `tests/test_mobile_api.py`、`tests/test_mobile_api_mysql.py`、`tests/test_mobile_https_mysql.py`，并在 `tests/test_mcp_http.py` 中补充未匹配 REST 路径 404、`root_path` 及 `main` 路由注册回归测试。
   - 历史临时补丁脚本 `scripts/audit/prepare_mobile_rest_patch.py` 归类为**已废弃 / 历史归档**，不纳入正式构建或运行时链路，避免构建期静默注入未版本化源码。

## 实际验证结果

- **定向回归 + 隔离 MySQL 集成测试（MySQL 8.0.46，`127.0.0.1:3307/gaitlogic_test_coach_chat`）**：
  - `pytest tests/test_mobile_api.py tests/test_mobile_api_mysql.py tests/test_mobile_https_mysql.py tests/test_mcp_http.py tests/test_release_version_consistency.py -v`：**82 passed in 38.78s（0 failed, 0 skipped）**。
  - 其中包含 `test_mobile_api_mysql.py` 17 项真实 MySQL 隔离查询/权限/分页/游标测试与 `test_mobile_https_mysql.py` 1 项本地 TLS + Node 编译版 Mobile TS 客户端端到端只读测试（18/18 PASS）。
- **后端全量回归（`pytest -q -rs`）**：**1,757 passed, 230 skipped, 2 failed, 2 errors**（耗时 5m27s）。
  - **无新增回归**：2 项 `FAILED`（`test_api_structure.py`、`test_mcp_reliability_v32.py`）均为既有硬编码 `'0.17.1'` 与当前 `'0.18.0'` 不一致的过期断言；2 项 `ERROR`（`test_coach_conversation_api.py`）为既有单例 `StreamableHTTPSessionManager` 重复 `.run()` 问题（`0068432` 未修改 `server/main.py` lifespan）；230 项 `SKIPPED` 为未配置对应隔离 MySQL URL、默认 3306 端口（本机 `MySQL80` 监听 `3307`）或环境权限限制。
- **干净源码构建验证（`git archive HEAD` 隔离副本）**：**PASS**。
  - **源码可追溯**：运行时全部来自 Git，不依赖 `moved-main-originals`、历史工作区或未版本化补丁；`scripts/deploy.ps1` 与 `server/` 中均无 `prepare_mobile_rest_patch.py` 引用。
  - **应用可初始化**：干净副本 `server.main.create_app()` 正常启动，`app.version == "0.18.0"`，OpenAPI 共 256 条路径，含 `/api/mobile/series`、`/api/mobile/training`、`/api/mobile/training/detail`。
  - **完整构建可复现边界**：已验证 Python 运行时与前端构建脚本来源清晰；本轮未执行生产环境镜像打包或部署。
- **版本判断**：本次为历史源码可复现性恢复与测试收尾，不涉及产品功能新增，**保持产品版本 `0.18.0` 不变**。

## 工作区收尾状态

- 主工作区唯一固定为 `master`，最终已清理 5 个干净 B 组工作区（非强制 `git worktree remove`，释放 `567.50 MB`，保留全部对应分支与归档引用；累计释放约 `2,666.17 MB`）。
- 保留 23 个本地分支与 12 个已登记工作区（1 主 + 10 个已备份且通过恢复演练、待人工决策的脏历史工作区 + 1 个 D 组失效 Temp 登记）。

## 限制与未完成事项

- 本次仅完成本地 Git 源码与构建可复现性恢复、测试验证及远端代码同步，**未执行新的生产部署**。
- 2 项既有硬编码 `'0.17.1'` 版本断言与 `test_coach_conversation_api.py` 单例 lifespan 复用问题留待后续独立修复。
