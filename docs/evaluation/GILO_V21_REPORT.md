# Gilo v2.1 验收 · 不默认启用

分支 `feat/gilo-v2.1-runner-memory` 从已提交 v2.0 `a498b74` 创建；未合并独立的 COROS、Mobile、Garmin Workout Delivery、负荷项目。v2.0 工作树上的未提交 v2.0.1 报告记录了合成输入的实际 DeepSeek A/B/C（64 次 HTTP）及 40 项固定 RAG Holdout（32 通过），但未看到完成的真人评分或可复核成本验收。该记录未进入本分支，不能作为本版本的已验收质量结论。

本轮提供了可本地验证的结构化记忆、版本、拒绝、过期、Opt-in、删除、正式周期只读投影、选定 Coach 任务上下文和 Web 管理。示例（确定性上下文差异，不是模型回答）：分析训练且启用时可以携带已确认的 `ANSWER_DETAIL=BRIEF`；同一账户问「今天跑了多少公里」时不读取记忆；删除后，新的分析请求不再取得该项。

仍未完成：完整跑者画像、目标候选状态/冲突管理、跨会话训练反应与教练反馈、聊天内候选卡、输出记忆语义校验、SafeTracer 专项指标、真实质量与性能对照。当前基线没有纳管的移动端工程，未从其他分支搬入 Mobile，未执行微信/Android 或真机验收。此前旧 MCP 分页和评测计数问题原基线已独立复现；本任务不修改旧用例。

候选版本不默认启用。真实模型授权/配置、真人盲审、隔离 MySQL 并发/迁移、多端接口和脱敏验证仍是上线门槛，未推送、合并或部署。

## 本轮执行证据

- Python 3.11：定向覆盖 Memory、Gilo v2.0、Context、Provider/Validator、Runner State、Weekly Review、AI Plan、MCP HTTP/OAuth；273 通过、1 跳过。记忆迁移在 SQLite 测试替代环境重跑两次，未执行 MySQL。
- MCP v3.2 专项另跑 6 通过、1 失败；单个失败仍是 `test_legacy_page_one_gets_real_cursor_and_full_window_summary`。没有重跑全量后端套件，也没有调整旧断言。
- Web：231 通过、类型检查及构建成功；没有浏览器人工验收。合成记忆提取：24/24（开发 12、留出 12）。
- 新工作树没有找到已配置的真实模型、检索或隔离 MySQL 环境；未使用其他工作树的私有配置、真实个人数据或生产服务。
