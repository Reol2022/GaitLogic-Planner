# 旧 MCP 分页回归：独立整改记录

复现：运行 `tests/test_mcp_reliability_v32.py::test_legacy_page_one_gets_real_cursor_and_full_window_summary`。历史 `a498b74` 和当前分支均失败；不修改断言、不增加 xfail。

合成最小复现：用五条合成日志，固定日期，直接调用 `server.mcp.facts_v2.read_training(db, 101, days=7, limit=2)`。

1. 没有进程级测试签名密钥时，首屏转入 cursor 链路，`signing_key()` 抛出 `JWT_SECRET_KEY is not configured.`。
2. 配置一次性合成签名密钥后仍然失败：旧 Mock 仅模拟 `scalars().all()`，训练负荷的数据完整性检查还依赖 `db.scalar()` 返回未解决活动的计数，默认 Mock 无法转为整数。
3. 在独立的诊断进程中提供签名密钥与明确的合成标量 0，真实事实函数三页返回 2/2/1，且各页汇总同为 25 km，最后无游标。未改生产配置，未改变旧测试。

确定的是测试夹具与当前依赖不一致；未证明正确配置生产环境出现同一分页错误。建议另起修复分支，注入隔离签名配置，补齐 mock 或用合成 SQLite 服务夹具，保持所有原断言，再增加跨页联合与缺配置诊断。当前全量 Engineering Gate 仍 FAIL。
