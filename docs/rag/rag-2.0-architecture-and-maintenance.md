# GaitLogic RAG 2.0 架构与维护说明

## 1. 设计目标与复用原则

RAG 2.0 在既有 `server/knowledge_retrieval/` 体系上增量演进，**不引入新数据库、GraphRAG 或外部付费 Reranker**，并保持 `knowledge/manifests/corpus-v1.json` 冻结只读以保护历史基线与既有测试。

## 2. 分层架构

1. **来源治理与准入层（`enums.py`, `schemas.py`, `admission.py`, `sanitizer.py`, `loader.py`, `validator.py`）**：
   - 校验 `ingestion_permission`、`redistribution_permission`、`corpus_scope`、`verification_status`、`revoked_at`、`valid_from`/`valid_until`。
   - 拦截隐藏 HTML 注释、零宽/双向控制字符、远程包含及中英文间接提示注入指令。
   - 严格区分公开可分发语料、受限私有语料与 `USER_PRIVATE`；Runner Memory 与知识检索保持 100% 物理隔离。
2. **分块与增量索引层（`chunker.py`, `manifest.py`, `corpus_service.py`, `index_service.py`, `sparse/bm25.py`, `vector_stores/exact_cosine.py`）**：
   - `DeterministicKnowledgeChunkerV2` 使用按章节独立的序号 `{doc_id}#{section_slug}#{section_ordinal:03d}` 并捕获前置导言。
   - `corpus-v2.json` 保留所有 v1 文档并扩展元数据（`limitations`、`applicable_phases`、`valid_from/until`、来源 DOI 与授权）。
   - `KnowledgeIndexService.build()` 支持跨版本按 `content_sha256` 增量复用向量，避免重复计算未变更分块 Embedding；同语料重建仍强制重新嵌入以检测模型漂移。
   - `ExactCosineVectorStore` 基于 `(mtime_ns, size)` 在内存中缓存记录，避免每次查询重复解析磁盘 JSON。
3. **知识卡层（`cards.py` + `knowledge/cards/*.yaml`）**：
   - 118 张经审核的 `VERIFIED` 知识卡表达独立多维属性（证据强度、研究质量、来源真实性、个体适用性），禁止折叠为单一分数。
   - `evidence_excerpt` 为锚定 `(evidence_document_id, evidence_section)` 的审核证据摘要，不声称逐字复制受限第三方文本。
   - 仅 `VERIFIED` 且卡片主来源与支撑文档主来源同时通过准入校验（fail-closed）的卡片可进入运行时检索与冲突联动；`CANDIDATE_UNREVIEWED` / `REVOKED` 被严格排除。
4. **上下文感知混合检索层（`context_retriever.py`, `hybrid/fusion.py`）**：
   - 硬性来源过滤阻断撤回/过期/未授权内容；软性重排利用非 PII `RetrievalContext`（距离、阶段、训练偏好、恢复风险）温和提权，并主动保留双向冲突反方证据。
   - 双语同义扩展对 ASCII 术语启用词边界匹配，避免子串误触发；纯知识查询无需读取用户档案，缺失字段保持 `None`，不得填 `0`。
5. **证据引擎层（`server/domain/evidence.py`, `server/services/evidence_engine.py`）**：
   - 五层证据分类：`Observed Fact` / `Derived Fact` / `Estimated Metric` / `Knowledge Evidence` / `Model Inference`。
   - 7 维适用性评估、6 大冲突轴无偏呈现，以及基于词法相关性、已审核卡片过滤、基础极性矛盾检测与子句限定否定的 10 项误区守卫（不等同于神经 NLI 蕴含模型）。
6. **系统集成层**：
   - **Gilo**：`openai_compatible.py` 以 `[UNTRUSTED_KNOWLEDGE_DATA]` 包裹检索摘录并附带指令免疫策略；`validator.py` 启用 `KNOWLEDGE_ERROR_PATTERN_VIOLATION` 校验；纯训练事实查询仍绕过 RAG。
   - **AI 课表**：`ai_plan_knowledge_service.py` 仅使用非 PII 受控字段检索，失败优雅降级且不扣额度；引用保存在 `AIPlanJob.output_json`，不膨胀 `input_json`。
   - **MCP**：保持单一 `retrieve_training_knowledge` 工具与关闭式白名单契约，仅追加可选 `applicability_notes`、`conflict_notices`、`source_metadata`。

## 3. 日常维护命令

```powershell
# 校验并构建 v2 语料清单（不影响冻结的 corpus-v1.json）
.\.venv\Scripts\python.exe scripts/knowledge_corpus.py build --format v2 --output knowledge/manifests/corpus-v2.json --force

# 运行 120 题 A/B/C/D 四路消融评测
.\.venv\Scripts\python.exe scripts/evaluate_rag_v2.py

# 运行 RAG 2.0 定向回归测试
.\.venv\Scripts\pytest.exe tests/test_rag2_*.py -q
```
