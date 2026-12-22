# 后端测试可靠性与 MCP 生命周期回归修复记录

- **日期**：2026-12-22
- **基线**：`master` @ `e07d76d5a84e418cd2dbd01e1371c3b9892aef35`（产品版本 `0.18.0`，单主工作区）
- **范围**：修复后端全量测试既有 2 项 `FAILED` 与 2 项 `ERROR`，补充 MCP 生命周期契约回归测试，不涉及业务功能新增或生产代码修改。

## 根因分析

1. **版本断言过期（2 项 `FAILED`，测试缺陷，无生产影响）**
   - `tests/test_api_structure.py::test_version_route_exposes_only_safe_build_fingerprint` 硬编码断言 `payload["app_version"] == "0.17.1"`，在产品升版至 `0.18.0` 后失配。
   - `tests/test_mcp_reliability_v32.py::test_resource_capabilities_match_actual_tools_and_schema` 硬编码断言 `data["product_version"] == PRODUCT_VERSION == "0.17.1"`，同样在升版后失配。
2. **MCP 会话管理器重复启动（2 项 `ERROR`，测试夹具缺陷，无生产影响）**
   - 当前环境 `mcp` SDK `2.0.0` 的 `StreamableHTTPSessionManager.run()` 强制单实例仅可运行一次。
   - `server/main.py:create_app()` 已在每次调用时创建独立的 `mcp_app` 与 `StreamableHTTPSessionManager`；生产 worker 每进程仅进入一次 lifespan。
   - `tests/test_coach_conversation_api.py` 复用模块级单例 `server.main.app`，在 3 个函数级测试中反复进入 `with TestClient(app):`，导致第 2、3 个测试在 setup 阶段触发 `RuntimeError`。

## 修复方案

1. **版本契约（非循环、权威外部来源校验）**：
   - `tests/test_api_structure.py`：读取 `pyproject.toml` 的 `project.version` 作为外部权威声明，校验 `payload["app_version"] == declared_version == app.version`，保留安全指纹检查。
   - `tests/test_mcp_reliability_v32.py`：读取 `pyproject.toml`，校验 `data["product_version"] == PRODUCT_VERSION == declared_version`、`data["mcp_server_version"] == MCP_SERVER_VERSION` 且 `MCP_SERVER_VERSION.startswith(f"{PRODUCT_VERSION}-")`，明确区分产品版本与 MCP Server 能力版本。
   - `tests/test_release_version_consistency.py`：保留 `EXPECTED_VERSION = "0.18.0"` 作为独立发布矩阵门禁，新增 `PRODUCT_VERSION`、`MCP_SERVER_VERSION` 前缀校验，并独立校验 `mobile/package.json` 与 `mobile/config/environment.ts`（`0.1.0`）内部一致，不强行统一不同语义的版本轨。
2. **MCP 生命周期与回归测试**：
   - `tests/test_coach_conversation_api.py`：改用 `create_app()` 为每个测试夹具创建独立应用实例与独立 `StreamableHTTPSessionManager`，不吞异常、不跳过测试、不修改 SDK 内部状态。
   - 新增 `tests/test_app_mcp_lifespan.py`：强制启用 `mcp_http_enabled=True`（同时 patch `server.main.get_settings` 与 `server.mcp.http.get_settings`），覆盖单实例启停及路由边界、多实例顺序启停、依赖覆盖与挂载隔离、异常退出清理、以及 SDK `2.0.0` 单实例不可重入契约。

## 验证结果

- **L1（静态检查）**：`py_compile` 与 `git diff --check` 全部 **PASS**。
- **L2（原失败项 + 新增生命周期测试）**：`tests/test_api_structure.py`、`tests/test_mcp_reliability_v32.py`、`tests/test_coach_conversation_api.py`、`tests/test_app_mcp_lifespan.py` → **`22 passed in 10.55s`**（独立审查修订后复跑 `tests/test_app_mcp_lifespan.py` → **`5 passed in 7.00s`**）。
- **L3（相关模块）**：`tests/test_mcp_http.py`、`tests/test_mcp_oauth_routes.py`、`tests/test_mobile_api.py`、`tests/test_release_version_consistency.py` → **`92 passed, 1 skipped in 16.17s`**。
- **L4（隔离 MySQL 8.0.46，`127.0.0.1:3307/gaitlogic_test_coach_chat`）**：定向 Mobile / MySQL / HTTPS / MCP / Version → **`82 passed in 17.82s`（0 failed, 0 skipped）**。
- **L5（后端全量回归，`pytest -q --tb=short -rs`）**：**`1,766 passed, 230 skipped in 331.16s`（0 failed, 0 errors）**；较修复前 `1,757 passed, 230 skipped, 2 failed, 2 errors` 新增 `9 passed`、消除 `2 failed` 与 `2 errors`、无新增跳过。230 项跳过均为未配置对应隔离 MySQL URL、默认 `3306` 端口（本机为 `3307`）或环境限制。
- **独立只读代码审查**：`PASS_WITH_NOTES`；已修复审查指出的 `server.mcp.http.get_settings` 漏 patch 及 `mounted_apps` 对象引用保留问题。

## 版本判断与已知限制

- **版本判断**：仅修复测试契约与夹具生命周期，无业务功能新增或运行时代码修改，**维持产品版本 `0.18.0` 不变**。
- **已知限制**：`tests/test_coach_chat_mysql_integration.py` 中仍存在复用模块级 `server.main.app` 进入 `TestClient(app)` 的用法；本轮未触碰，后续如在开启 `MCP_HTTP_ENABLED` 的环境中与其它用例组合运行可按需切换为 `create_app()`。
- **交付状态**：`AWAITING_APPROVAL`（未提交、未推送、未部署）。
