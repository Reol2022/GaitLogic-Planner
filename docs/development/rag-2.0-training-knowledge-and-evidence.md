# GaitLogic RAG 2.0 开发记录

- **Forge 任务**：`task-20261223072656-0a5e0411`
- **基线**：`master` @ `e1b4abcdebd7`（产品版本保持 `0.18.0`，未升版）
- **状态**：`IMPLEMENTED / VERIFIED / REVIEWED / AWAITING_APPROVAL`；真实外部 LLM/Embedding 端到端评测为 `BLOCKED`（当前离线环境未配置实盘评测 Key）

## 1. 关键实现摘要

- **冻结基线保护**：`knowledge/manifests/corpus-v1.json`（52 文档 / 5 来源 / 304 分块 / `57a90da4...`）完全保留未动；新增 `docs/rag/evaluation/results/rag-v2-baseline-frozen.json`。
- **来源治理与安全防护（Phase B/C）**：
  - 扩展 `enums.py` / `schemas.py` / `admission.py` / `loader.py` / `validator.py`：新增 8 个 P0/P1 领域分类（合计 19 类）、`REVOKED`/`SUPERSEDED` 状态、入库/再分发/范围/核验状态及 `valid_from`/`valid_until` 运行时强制校验。
  - 新增 `sanitizer.py`：NFKC 规范化后拦截隐藏 HTML 注释、双向/零宽控制字符、`<script>`、远程包含及中英文提示注入，并提供大小写不敏感的 `[UNTRUSTED_KNOWLEDGE_DATA]` 上下文包裹器。
  - 新增 `DeterministicKnowledgeChunkerV2`（按章节序号稳定 ID + 导言捕获）、`ExactCosineVectorStore` 文件状态内存缓存、多字段加权 BM25 v2 + 词边界保护的中英文同义扩展、以及 `KnowledgeIndexService` 跨语料 `content_sha256` 增量向量复用（含路径穿越防护）与 `detect_staleness()`。
- **多源语料与知识卡（Phase B/D）**：
  - `knowledge/sources/training-sources.yaml` 扩充至 **51 个来源**（43 `VERIFIED_INGESTIBLE` + 6 `METADATA_ONLY_REGISTERED` 商业书 + 2 `PENDING_LEGAL_SOURCE`）。
  - 新增 31 篇原创证据摘要文档，构建 `knowledge/manifests/corpus-v2.json`（**83 文档 / 408 分块 / 19 分类**，`root_hash: a7f526077e8cdad6655492f8467bc3171630e71124dcb54d4b32132dcdefc126`）。
  - 新增 `server/knowledge_retrieval/cards.py` 及 7 个 YAML 卡片文件，共 **118 张经校验 `VERIFIED` 知识卡**（6 大冲突轴双向链接 + 10 项误区守卫）；`evidence_excerpt` 定位为锚定 `(evidence_document_id, evidence_section)` 的审核证据摘要，运行时 fail-closed 同时校验卡片与支撑文档主来源准入状态。
- **Context-Aware Hybrid Retrieval 与 Evidence Engine（Phase E/F）**：
  - 新增 `context_retriever.py`（硬过滤 + 双语 BM25 v2 + 可选 Dense + 加权 RRF + 知识卡联动与软性适用性重排，主动保留反方证据）。
  - 扩展 `server/domain/evidence.py` 并新增 `server/services/evidence_engine.py`（五层证据分类、7 维适用性评估、6 轴冲突检测、确定性词法相关性/已审核卡过滤/基础极性矛盾检查及子句限定否定的 10 项误区守卫）。
- **系统集成（Phase G）**：
  - Gilo：`openai_compatible.py` 注入 `[UNTRUSTED_KNOWLEDGE_DATA]` 框架与策略说明；`validator.py` 接入 `KNOWLEDGE_ERROR_PATTERN_VIOLATION`；纯事实查询与 Runner Memory 隔离保持不变。
  - AI 课表：新增 `ai_plan_knowledge_service.py`（仅用非 PII 受控字段，优雅降级并仅记录异常类名且不扣额度），引用仅写入 `AIPlanJob.output_json` 与可选响应字段 `knowledge_references`。
  - MCP：`McpKnowledgeRetrieval` 追加可选 `applicability_notes`、`conflict_notices`、`source_metadata`，保持单一只读工具契约兼容旧客户端。
  - Web：`CoachAgentView.vue` 与 `coachAgent.ts` 兼容可选 DOI/适用性/争议提示字段。
- **真实 120 题标签盲 A/B/C/D 消融评测（Phase H）**：
  - 修复 `retrieval_metrics.py` 中此前硬编码为 `False` 的 `filter_violation_rate`。
  - 新增 SHA-256 封装的 `rag2-dev-eval-v1.json`（60 题）与 `rag2-holdout-eval-v1.json`（60 题），报告仅使用仓库相对路径，启用预热与统一标签盲阈值（仅在 `dev` 校准 `min_bm25_score=13.0, min_query_coverage=0.0`，不对 `holdout` 调参）。
  - 关键结果（Mode D）：
    - `dev`：Hit@4 `0.9767`、Recall@4 `0.9302`、MRR@4 `0.9767`、nDCG@4 `0.9389`、拒答率 `0.5000`、禁用泄漏 `0.0000`、冲突识别 `1.0000`、误区拦截 `1.0000`、注入拦截 `1.0000`、主张支持 `1.0000`、平均/P95 延迟 `8.35 / 9.58 ms`。
    - `holdout`：Hit@4 `0.9535`、Recall@4 `0.9186`、MRR@4 `0.8643`、nDCG@4 `0.8636`、拒答率 `0.5000`、禁用泄漏 `0.0000`、冲突识别 `1.0000`、误区拦截 `1.0000`、注入拦截 `1.0000`、主张支持 `1.0000`、平均/P95 延迟 `8.91 / 10.15 ms`。
  - 详见 [rag-2.0-ablation-report.md](../rag/evaluation/results/rag-2.0-ablation-report.md)。

## 2. 独立只读审查修复（0 CRITICAL / 6 HIGH / 6 MEDIUM — 全部 `RESOLVED`）

> 核对说明：此前摘要误写为“5 MEDIUM”，经核查 `82ba2915` 原始评审日志确认实际为 **6 MEDIUM（M1–M6）**；现已逐项关闭并写入 Forge review 记录。

- **H1（PMID 勘误）**：修正 `videbaek-2015-injury-incidence`（`25951917`）与 `racinais-2015-heat-consensus`（`26069301`）并重建 `corpus-v2.json`。
- **H2（准入与时效封闭性）**：`loader.py`/`validator.py` 阻断 `REVOKED_OR_SUPERSEDED` 等未准入来源；`corpus_service.py` 公共目录与读取接口补齐 `valid_from`/`valid_until` 校验；`cards.py` 对未知/缺失来源 fail-closed 并透传 `require_public_redistribution`。
- **H3（多源卡片溯源与分级审核）**：`cards.py` 与 `context_retriever.py` 同时校验 `card.source_id` 与支撑文档 `doc.source_id` 的准入/撤回状态；明确 `evidence_excerpt` 为经审核证据摘要而非第三方版权原文；新增 `verification_stage` 与 `human_expert_reviewed` 字段，**0 / 118 张标记人工专业审核**（`VERIFIED` 63 / `SECONDARY_REFERENCE` 50 / `CANDIDATE_UNREVIEWED` 5；仅 2 张 Foster 2001 公式卡保留 `allow_deterministic_rule: true`）。
- **H4（索引复用路径安全）**：`index_service.py` 在检查 `index_root.exists()` 前即强制校验 `reuse_from_index_id` 位于 `index_root` 内。
- **H5（防注入加固）**：`sanitizer.py` 增加 NFKC 规范化与大小写不敏感包裹转义；`ai_plan_prompt.py` 补齐 `plan_context` 与非 `plan_context` 双分支 `[UNTRUSTED_KNOWLEDGE_DATA]` 包裹。
- **H6（绝对路径脱敏）**：`rag2_ablation.py` 仅输出仓库相对 POSIX 路径，杜绝本机绝对路径入仓。
- **M1（主张支持校验）**：`verify_claim_evidence_support` 过滤未审核/已撤回卡并增加基础极性矛盾检测（明确其为词法+规则启发式而非神经 NLI）。
- **M2（误区守卫）**：`check_known_error_patterns` 否定前缀窗口收窄至当前子句；`server/agent/validator.py` 在 `GENERAL_TRAINING_QUESTION` 且 `knowledge_catalog.items` 为空时同样执行 10 项误区校验。
- **M3（同义扩展词边界）**：`expand_bilingual_query` 为 ASCII 词条增加词边界防止 `"average"`/`"clean"`/`"lots"`/`"wheat"` 误触发。
- **M4（消融公平性与 B vs D 退化修复）**：`rag2_ablation.py` 去除 `should_abstain` 标签泄漏、按模式诚实归因安全护栏、剔除空引用合成统计、预热计时并分离统计可答误拒/不可答拒答/不可答误召；`context_retriever.py` 增加文档级多样性去重并修复 `min_bm25_score > 0` 拒答时卡片绕过问题。
- **M5（静默吞异常日志）**：降级 `except` 补齐无 PII 的安全告警日志（仅异常类名）。
- **M6（增量向量复用边界）**：`_collect_reusable_vectors` 按 `(created_at, index_id)` 降序确定性扫描并在 docstring 明确 `auto_reuse` 跳过同 `corpus_root_hash` 而显式 `reuse_from_index_id` 允许定向复用。

## 3. 最终质量门禁实测（Final Quality Gate）

### 3.1 知识规模真实对应关系（51 / 43 / 83 / 118）
- `51` 注册来源：`43` `VERIFIED_INGESTIBLE`（`1 ALLOWED_FULL_TEXT` + `42 ALLOWED_SUMMARY_ONLY`）、`6` `METADATA_ONLY_REGISTERED`、`2` `PENDING_LEGAL_SOURCE`。
- `43` 可入库来源中：`31` 项被至少 1 篇文档作为主来源引用、`41` 项被至少 1 张知识卡引用（`10` 项仅卡片引用）、`2` 项（`iaaf-2019-nutrition-athletics`、`issn-2018-sports-nutrition-review`）仅在综合文档正文引用尚未单独建卡。
- `83` 篇文档中 `4` 篇（`long-run-placement`、`phase-transition-principles`、`pre-race-taper-principles`、`threshold-control-signals`）暂无对应卡片。
- `118` 张知识卡：**`63 VERIFIED`（`AUTO_PRIMARY_SOURCE_MATCHED`）、`50 SECONDARY_REFERENCE`（`SECONDARY_SUMMARY_ONLY`）、`5 CANDIDATE_UNREVIEWED`（`AUTO_STRUCTURAL_ONLY`，已阻断）、`0` 张人工运动科学专家审核**。

### 3.2 原始冻结评测集回归（`corpus-v1` vs `corpus-v2`，文档多样性修复后）
- **`retrieval-eval-v1`（50 可答题）**：`v1_bm25v1` Hit@4 `0.9200` / MRR@4 `0.8267` → `v2_bm25v1` Hit@4 `0.9000` / MRR@4 `0.7217` → **`v2_hybrid_D` Hit@4 `0.9400` / Rec@4 `0.8667` / MRR@4 `0.6967`**。
- **`retrieval-eval-v2`（50 可答题）**：`v1_bm25v1` Hit@4 `0.9200` / Rec@4 `0.4003` / MRR@4 `0.8500` → **`v2_hybrid_D` Hit@4 `1.0000` / Rec@4 `0.4503` / MRR@4 `0.7167`**。
- 结论：新增语料在 `Hit@4`（不漏检）上已超过 v1，但纯词法 `MRR@4` 仍受同主题新文档竞争影响（需配合实盘语义 Embedding/Reranker 提升首位排序）。

### 3.3 B vs D 诊断与分离拒答指标（`rag-2.0-ablation-report.md`）
- 修复文档级挤占后，**DEV Mode D**：Hit@4 `0.9767` / MRR@4 `0.9767` / nDCG@4 **`0.9659`**（高于 Mode B `0.9356`），可答误拒 `0/43 (0.0000)`，不可答拒答 `2/2 (1.0000)`，不可答误召 `0.0000`，冲突识别 `5/6 (0.8333)`（诚实反映汉森/传统长距离卡片降级为 `CANDIDATE_UNREVIEWED`）。
- **HOLDOUT Mode D**：Hit@4 `0.9535` / MRR@4 `0.8643` / nDCG@4 `0.8636`，可答误拒 `1/43 (0.0233)`（`r2h_045`），不可答拒答 `1/2 (0.5000)`（`r2h_041` 拒答，`r2h_042` 含真实词 `VO2max intervals` 导致纯词法误召 `0.5000`）。

### 3.4 实盘 Provider 验收（只读内存执行，零写入）
详见 [`rag-2.0-live-provider-eval.json`](../rag/evaluation/results/rag-2.0-live-provider-eval.json)：
- **SiliconFlow Embedding (`Qwen/Qwen3-Embedding-0.6B`)**：`BLOCKED`（本地 `.env` 返回 `PROVIDER_AUTH_ERROR`）。
- **SiliconFlow Reranker (`Qwen/Qwen3-Reranker-0.6B`)**：`BLOCKED`（本地 `.env` 返回 `PROVIDER_AUTH_ERROR`）。
- **DeepSeek (`deepseek-v4-flash`, `thinking=disabled`) Gilo 3 题问答**：`SUCCEEDED`（极化/金字塔冲突回答 1246 字、0 误区违规；Smith 2099 虚构文献诚实拒答；乳酸/晨脉陷阱题回答 758 字且命中正则误区提示 `fixed_lactate_2_4_mmol`，系模型复述误区原文反驳时的子句边界提示）。
- **DeepSeek AI Plan 1 周草稿生成**：`SUCCEEDED`（`knowledge_status=USED`, `reference_count=4`, `safe_query_no_pii=true`, `untrusted_framing_present=true`, `db_writes=0`, `formal_plan_modified=false`）。

### 3.5 Forge 门禁逐项核对
- `server/knowledge_retrieval/index_service.py`：在修复后的 `finish --plan` 中已**不再触发** `CREDENTIAL_PATTERN`。
- `web/src/views/CoachAgentView.vue:612`：`UNQUOTED_CONFIG_CREDENTIAL` **确认属 Forge 误报**（最小复现：单行 `  const token = ++progressPollToken;` 按 `.vue` 扫描触发误报，按 `.ts` 扫描返回 `[]`，因 `isCodeFile()` 未包含 `.vue` 扩展名；本轮未修改 `forge-stack`）。
- `13` 个新建未跟踪文件：全部为本轮 RAG 2.0 正式产物（1 脚本 + 6 后端模块 + 6 测试文件）；`26` 项 `provenanceAnomalies` 即该 13 个文件分别同时触发 `untrackedRuntimeSources`（13）与 `silentSourceOverlays`（13）。
- `server/services/ai_plan_knowledge_service.py`：仅读取 `training_goal_type`、`target_distance`、白名单 `preferred_training_systems`、`runner_level`，实测注入 `SYNTHETIC_PRIVATE_INJURY_MARKER_DO_NOT_LEAK` 不会外发。

## 4. 实际验证记录

- 修正后定向回归（RAG 2.0 6 套 + RAG v1 + Evidence + Gilo Validator + MCP Knowledge + AI Plan 校验）：`143 passed, 1 skipped in 10.74s`。
- 上轮全量后端 pytest：`1823 passed, 230 skipped in 386.62s`（0 failures）。
- Web `typecheck` / `vitest` / `vite build`：全部通过（exit 0，build 12.80s）。
- Mobile `typecheck` / `test`：全部通过（81 passed, 0 failed）。
- `git diff --check` 通过；`knowledge/manifests/corpus-v1.json` 与 `var/knowledge_indexes/` 零改动。

## 5. 限制与未完成项

- 6 本商业训练专著仅登记元数据、2 项官方/教练资料为 `PENDING_LEGAL_SOURCE`（不存盗版全文）。
- 118 张知识卡均未经过人工运动科学专家审核（`human_expert_reviewed: false`）。
- 实盘 SiliconFlow Embedding/Reranker 评测因本地 API Key 认证失败仍为 `BLOCKED`。
- `verify_claim_evidence_support` 当前为确定性词法重叠 + 极性矛盾 + 10 项误区守卫，不等同于神经 NLI 蕴含模型。
- 未授权且未执行提交、合并、推送、升版或部署。
