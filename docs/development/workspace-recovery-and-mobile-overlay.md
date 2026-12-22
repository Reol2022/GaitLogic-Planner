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

- `pytest tests/test_mobile_api.py tests/test_mcp_http.py tests/test_release_version_consistency.py tests/test_mobile_api_mysql.py tests/test_mobile_https_mysql.py -v`：**64 passed, 18 skipped**（18 项跳过为需要隔离 MySQL 的集成测试，未连接生产数据库）。
- 版本判断：本次为历史源码可复现性恢复，不涉及产品功能新增，**保持产品版本 `0.18.0` 不变**。

## 限制与未完成事项

- 隔离 MySQL 与真实 HTTPS 集成测试（`test_mobile_api_mysql.py`、`test_mobile_https_mysql.py`）待具备隔离测试库环境时补充验证。
- 本次仅完成本地 Git 源码与构建可复现性恢复，**未执行新的生产部署**；远端推送待单独批准。
