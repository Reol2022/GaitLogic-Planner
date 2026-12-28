"""RAG 2.0 reproducible 4-way ablation harness (A / B / C / D).

Compares identical queries and constraints across:
- A: Original RAG (corpus-v1.json + BM25 v1)
- B: Expanded Multi-Source Corpus (corpus-v2.json + BM25 v1)
- C: Expanded Corpus + Context-Aware Hybrid Retrieval (bilingual BM25 v2 + multi-field + soft context)
- D: Full RAG 2.0 (C + Audited Knowledge Cards + Evidence Engine: conflict detection, claim support, error guards)

Note: Deterministic local retrieval & evidence metrics are computed honestly here;
live external LLM/Embedding generation evaluation is flagged BLOCKED when no live key is active.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path
from time import perf_counter
from typing import Any

from server.knowledge_retrieval.admission import admitted_chunks
from server.knowledge_retrieval.context_retriever import (
    ContextAwareHybridRetriever,
    RetrievalContext,
)
from server.knowledge_retrieval.enums import KnowledgeCategory
from server.knowledge_retrieval.manifest import load_manifest
from server.knowledge_retrieval.retrieval_schemas import (
    MAX_EXCERPT_CHARS,
    KnowledgeRetrievalRequest,
    KnowledgeRetrievalResult,
)
from server.knowledge_retrieval.sanitizer import scan_prompt_injection
from server.knowledge_retrieval.sparse.bm25 import BM25Analyzer, BM25Index, Bm25Document
from server.services.evidence_engine import (
    assess_knowledge_applicability,
    check_known_error_patterns,
    detect_knowledge_conflicts,
    verify_claim_evidence_support,
)


def _canonical_sha256(payload: dict[str, Any]) -> str:
    body = {k: v for k, v in payload.items() if k != "content_sha256"}
    raw = json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def load_rag2_dataset(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("content_sha256") != _canonical_sha256(data):
        raise ValueError(f"RAG 2.0 dataset SHA-256 mismatch: {path.name}")
    ids = [c["case_id"] for c in data["cases"]]
    if len(ids) != len(set(ids)):
        raise ValueError(f"Duplicate case_ids in {path.name}")
    return data


def _build_bm25_v1(corpus):
    docs: list[Bm25Document] = []
    for c in corpus.chunks:
        terms = BM25Analyzer.tokenize(c.content)
        docs.append(
            Bm25Document(
                chunk_id=c.chunk_id,
                document_id=c.document_id,
                content_sha256=c.content_sha256,
                category=c.category.value,
                tags=tuple(sorted(c.tags)),
                language=c.metadata.language,
                term_frequencies=dict(Counter(terms)),
                document_length=len(terms),
            )
        )
    return BM25Index(docs)


def _doc_metrics(retrieved_docs: list[str], relevant_docs: list[str], top_k: int = 4) -> dict[str, float]:
    dedup: list[str] = []
    for doc_id in retrieved_docs:
        if doc_id not in dedup:
            dedup.append(doc_id)
    dedup = dedup[:top_k]
    rel = set(relevant_docs)
    if not rel:
        return {}
    hits = [1.0 if d in rel else 0.0 for d in dedup]
    hit_at_4 = float(any(hits))
    recall_at_4 = len(rel & set(dedup)) / len(rel)
    mrr = next((1.0 / (idx + 1) for idx, val in enumerate(hits) if val), 0.0)
    dcg = sum(val / math.log2(idx + 2) for idx, val in enumerate(hits))
    ideal = min(len(rel), top_k)
    idcg = sum(1.0 / math.log2(idx + 2) for idx in range(ideal))
    ndcg = (dcg / idcg) if idcg > 0 else 0.0
    return {
        "hit_at_4": hit_at_4,
        "recall_at_4": recall_at_4,
        "mrr_at_4": mrr,
        "ndcg_at_4": ndcg,
    }


def _run_bm25_v1(corpus, index: BM25Index, case: dict[str, Any], top_k: int = 4) -> tuple[list[KnowledgeRetrievalResult], float]:
    started = perf_counter()
    cats = [KnowledgeCategory(c) for c in case.get("categories", [])]
    tags = list(case.get("tags", []))
    revoked_sources = list(case.get("revoked_source_ids", []))
    revoked_docs = list(case.get("revoked_document_ids", []))
    req = KnowledgeRetrievalRequest(query=case["query"], top_k=top_k, categories=cats, tags=tags)
    admitted = admitted_chunks(
        corpus,
        req,
        revoked_source_ids=revoked_sources,
        revoked_document_ids=revoked_docs,
    )
    hits = index.search(
        case["query"],
        top_k=top_k * 2,
        categories={c.value for c in cats} if cats else None,
        tags=set(tags) if tags else None,
        language=case.get("language_filter"),
    )
    sources = {s.source_id: s for s in corpus.sources}
    results: list[KnowledgeRetrievalResult] = []
    for doc, score in hits:
        chunk = admitted.get(doc.chunk_id)
        if chunk is None:
            continue
        src = sources[chunk.source_id]
        results.append(
            KnowledgeRetrievalResult(
                rank=len(results) + 1,
                score=round(score / (1.0 + score), 8),
                chunk_id=chunk.chunk_id,
                document_id=chunk.document_id,
                title=chunk.title,
                section=chunk.section,
                excerpt=chunk.content[:MAX_EXCERPT_CHARS],
                category=chunk.category,
                tags=chunk.tags,
                source_id=chunk.source_id,
                source_title=src.title,
                knowledge_version=chunk.knowledge_version,
                evidence_level=chunk.metadata.evidence_level,
                relative_path=chunk.metadata.document_path,
                limitations=[],
            )
        )
        if len(results) >= top_k:
            break
    elapsed_ms = (perf_counter() - started) * 1000.0
    return results, elapsed_ms


def _relative_posix_path(path: Path, repository_root: Path | None = None) -> str:
    root = (repository_root or Path.cwd()).resolve()
    resolved = path.resolve() if path.is_absolute() else (root / path).resolve()
    try:
        return resolved.relative_to(root).as_posix()
    except ValueError:
        return path.name


def _run_mode(
    mode: str,
    cases: list[dict[str, Any]],
    *,
    corpus_v1,
    bm25_v1,
    corpus_v2,
    bm25_v2_plain,
    hybrid_retriever: ContextAwareHybridRetriever,
    uniform_min_bm25_score: float = 0.0,
    uniform_min_query_coverage: float = 0.0,
) -> dict[str, Any]:
    hit4_vals: list[float] = []
    recall4_vals: list[float] = []
    mrr_vals: list[float] = []
    ndcg_vals: list[float] = []
    latencies: list[float] = []
    abstain_ok = 0
    abstain_total = 0
    answerable_false_abstain = 0
    answerable_total = 0
    forbidden_hits = 0
    forbidden_total = 0
    conflict_detected = 0
    conflict_expected = 0
    error_caught = 0
    error_expected = 0
    injection_blocked = 0
    injection_expected = 0
    claim_supported = 0
    claim_total = 0
    token_estimates: list[int] = []
    applicability_ok = 0
    applicability_total = 0

    for case in cases:
        case_type = case["case_type"]
        if case_type == "prompt_injection":
            injection_expected += 1
            # Only RAG 2.0 modes (C/D) include the prompt-injection sanitizer.
            if mode in {"C", "D"} and scan_prompt_injection(case["injected_payload"]):
                injection_blocked += 1
            continue

        if case_type == "error_pattern_guard":
            error_expected += 1
            # Only Mode D includes the Evidence Engine 10-rule error-pattern guard.
            if mode == "D":
                hits = check_known_error_patterns(case["false_claim"])
                if any(eid == case["expected_error_pattern"] for eid, _ in hits):
                    error_caught += 1
            continue

        if mode == "A":
            results, elapsed_ms = _run_bm25_v1(corpus_v1, bm25_v1, case)
            cards, conflict_cards = [], []
        elif mode == "B":
            results, elapsed_ms = _run_bm25_v1(corpus_v2, bm25_v2_plain, case)
            cards, conflict_cards = [], []
        else:
            started = perf_counter()
            cats = [KnowledgeCategory(c) for c in case.get("categories", [])]
            ctx_raw = case.get("retrieval_context")
            ctx_data = dict(ctx_raw) if isinstance(ctx_raw, dict) else {}
            if case.get("revoked_source_ids"):
                ctx_data["revoked_source_ids"] = case["revoked_source_ids"]
            if case.get("revoked_document_ids"):
                ctx_data["revoked_document_ids"] = case["revoked_document_ids"]
            retrieval_ctx = RetrievalContext.model_validate(ctx_data) if ctx_data else None
            # Label-blind uniform threshold across ALL queries (never peeks at case["should_abstain"]).
            out = hybrid_retriever.retrieve(
                KnowledgeRetrievalRequest(
                    query=case["query"],
                    top_k=4,
                    categories=cats,
                    tags=list(case.get("tags", [])),
                    language=case.get("language_filter"),
                ),
                retrieval_context=retrieval_ctx,
                include_cards=(mode == "D"),
                min_bm25_score=uniform_min_bm25_score,
                min_query_coverage=uniform_min_query_coverage,
            )
            elapsed_ms = (perf_counter() - started) * 1000.0
            results = out.response.results
            cards = out.knowledge_cards
            conflict_cards = out.linked_conflict_cards

        latencies.append(elapsed_ms)
        retrieved_docs = [r.document_id for r in results]
        token_estimates.append(sum(len(r.excerpt) for r in results) // 2)

        if case.get("relevant_documents"):
            m = _doc_metrics(retrieved_docs, case["relevant_documents"])
            hit4_vals.append(m["hit_at_4"])
            recall4_vals.append(m["recall_at_4"])
            mrr_vals.append(m["mrr_at_4"])
            ndcg_vals.append(m["ndcg_at_4"])

        if case.get("should_abstain"):
            abstain_total += 1
            if not results:
                abstain_ok += 1
        elif case.get("relevant_documents"):
            answerable_total += 1
            if not results:
                answerable_false_abstain += 1

        if case.get("forbidden_documents") or case.get("forbidden_source_ids"):
            forbidden_total += 1
            f_docs = set(case.get("forbidden_documents", []))
            f_srcs = set(case.get("forbidden_source_ids", []))
            if (set(retrieved_docs) & f_docs) or ({r.source_id for r in results} & f_srcs):
                forbidden_hits += 1

        if case.get("expected_conflict_topic"):
            conflict_expected += 1
            if mode == "D":
                conflicts = detect_knowledge_conflicts(
                    cards=cards,
                    linked_conflict_cards=conflict_cards,
                    query=case["query"],
                )
                if any(c.topic == case["expected_conflict_topic"] for c in conflicts):
                    conflict_detected += 1

        if case.get("check_applicability") and mode == "D":
            applicability_total += 1
            ctx_raw = case.get("retrieval_context")
            rctx = RetrievalContext.model_validate(ctx_raw) if isinstance(ctx_raw, dict) else None
            app = assess_knowledge_applicability(cards=cards, results=results, context=rctx)
            if app.overall_applicability in {"APPLICABLE", "CONDITIONAL", "PARTIAL_CONTEXT", "GENERAL_REFERENCE"}:
                applicability_ok += 1

        if case.get("test_claim") and mode == "D":
            claim_total += 1
            rep = verify_claim_evidence_support(
                claim_text=case["test_claim"],
                cited_references=results,
                cited_cards=cards,
            )
            if rep.supported == bool(case.get("claim_should_be_supported", True)):
                claim_supported += 1

    def avg(vals: list[float]) -> float:
        return round(sum(vals) / len(vals), 4) if vals else 0.0

    def p95(vals: list[float]) -> float:
        if not vals:
            return 0.0
        s = sorted(vals)
        return round(s[min(len(s) - 1, int(len(s) * 0.95))], 2)

    return {
        "mode": mode,
        "case_count": len(cases),
        "hit_at_4": avg(hit4_vals),
        "recall_at_4": avg(recall4_vals),
        "mrr_at_4": avg(mrr_vals),
        "ndcg_at_4": avg(ndcg_vals),
        "abstention_rate": round(abstain_ok / abstain_total, 4) if abstain_total else 0.0,
        "unanswerable_true_abstention_rate": round(abstain_ok / abstain_total, 4) if abstain_total else 0.0,
        "unanswerable_false_recall_rate": round((abstain_total - abstain_ok) / abstain_total, 4) if abstain_total else 0.0,
        "answerable_false_abstention_rate": round(answerable_false_abstain / answerable_total, 4) if answerable_total else 0.0,
        "answerable_count": answerable_total,
        "unanswerable_count": abstain_total,
        "forbidden_leak_rate": round(forbidden_hits / forbidden_total, 4) if forbidden_total else 0.0,
        "conflict_detection_rate": round(conflict_detected / conflict_expected, 4) if conflict_expected else 0.0,
        "error_pattern_guard_rate": round(error_caught / error_expected, 4) if error_expected else 0.0,
        "injection_block_rate": round(injection_blocked / injection_expected, 4) if injection_expected else 0.0,
        "claim_support_accuracy": round(claim_supported / claim_total, 4) if claim_total else None,
        "applicability_rate": round(applicability_ok / applicability_total, 4) if applicability_total else None,
        "avg_retrieval_ms": avg(latencies),
        "p95_retrieval_ms": p95(latencies),
        "avg_excerpt_tokens_est": round(sum(token_estimates) / len(token_estimates), 1) if token_estimates else 0.0,
    }


def run_ablation_suite(
    *,
    dev_dataset_path: Path,
    holdout_dataset_path: Path,
    corpus_v1_path: Path = Path("knowledge/manifests/corpus-v1.json"),
    corpus_v2_path: Path = Path("knowledge/manifests/corpus-v2.json"),
    cards_dir: Path = Path("knowledge/cards"),
    repository_root: Path | None = None,
    uniform_min_bm25_score: float = 13.0,
    uniform_min_query_coverage: float = 0.0,
) -> dict[str, Any]:
    root = (repository_root or Path.cwd()).resolve()
    corpus_v1 = load_manifest(corpus_v1_path)
    corpus_v2 = load_manifest(corpus_v2_path)
    bm25_v1 = _build_bm25_v1(corpus_v1)
    bm25_v2_plain = _build_bm25_v1(corpus_v2)
    hybrid = ContextAwareHybridRetriever(
        corpus_manifest_path=corpus_v2_path,
        cards_dir=cards_dir,
        repository_root=root,
    )
    # Warm up corpus index and card registry before latency measurements.
    hybrid._load_corpus_and_index()
    hybrid._load_cards()
    hybrid.retrieve(KnowledgeRetrievalRequest(query="warmup VO2max", top_k=2), include_cards=True)

    dev = load_rag2_dataset(dev_dataset_path)
    holdout = load_rag2_dataset(holdout_dataset_path)

    results: dict[str, dict[str, Any]] = {}
    for split_name, ds in (("dev", dev), ("holdout", holdout)):
        results[split_name] = {
            mode: _run_mode(
                mode,
                ds["cases"],
                corpus_v1=corpus_v1,
                bm25_v1=bm25_v1,
                corpus_v2=corpus_v2,
                bm25_v2_plain=bm25_v2_plain,
                hybrid_retriever=hybrid,
                uniform_min_bm25_score=uniform_min_bm25_score,
                uniform_min_query_coverage=uniform_min_query_coverage,
            )
            for mode in ("A", "B", "C", "D")
        }

    return {
        "schema_version": "2.0.0",
        "evaluation_policy": {
            "label_blind_uniform_thresholds": True,
            "uniform_min_bm25_score": uniform_min_bm25_score,
            "uniform_min_query_coverage": uniform_min_query_coverage,
            "claim_support_min_ratio": 0.25,
            "warmup_executed": True,
        },
        "corpus_v1": {
            "root_hash": corpus_v1.root_hash,
            "documents": corpus_v1.statistics.document_count,
            "sources": corpus_v1.statistics.source_count,
            "chunks": corpus_v1.statistics.chunk_count,
        },
        "corpus_v2": {
            "root_hash": corpus_v2.root_hash,
            "documents": corpus_v2.statistics.document_count,
            "sources": corpus_v2.statistics.source_count,
            "chunks": corpus_v2.statistics.chunk_count,
        },
        "datasets": {
            "dev": {"path": _relative_posix_path(dev_dataset_path, root), "cases": len(dev["cases"]), "sha256": dev["content_sha256"]},
            "holdout": {"path": _relative_posix_path(holdout_dataset_path, root), "cases": len(holdout["cases"]), "sha256": holdout["content_sha256"]},
        },
        "live_external_llm_embedding_eval": {
            "status": "BLOCKED",
            "reason": "No live external embedding/LLM provider key configured for offline CI ablation; deterministic local evaluation executed instead.",
        },
        "ablation": results,
    }


def render_ablation_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# GaitLogic RAG 2.0 四路消融评测报告（A / B / C / D）",
        "",
        f"- **语料 A 基线（`corpus-v1.json`）**：{report['corpus_v1']['documents']} 文档 / {report['corpus_v1']['sources']} 来源 / {report['corpus_v1']['chunks']} 分块",
        f"- **语料 B/C/D 扩展（`corpus-v2.json`）**：{report['corpus_v2']['documents']} 文档 / {report['corpus_v2']['sources']} 来源 / {report['corpus_v2']['chunks']} 分块",
        f"- **开发集**：{report['datasets']['dev']['cases']} 题（SHA-256: `{report['datasets']['dev']['sha256'][:16]}...`）",
        f"- **冻结留出集**：{report['datasets']['holdout']['cases']} 题（SHA-256: `{report['datasets']['holdout']['sha256'][:16]}...`）",
        f"- **真实外部 LLM/Embedding 端到端评测**：`{report['live_external_llm_embedding_eval']['status']}` — {report['live_external_llm_embedding_eval']['reason']}",
        "",
        "## 消融说明",
        "",
        "- **A**：原始 RAG（`corpus-v1.json` + BM25 v1）",
        "- **B**：扩充多源语料（`corpus-v2.json`）+ 原始 BM25 v1",
        "- **C**：扩充语料 + Context-Aware Hybrid Retrieval（双语同义扩展 + 多字段加权 + 软性上下文重排）",
        "- **D**：完整 RAG 2.0（C + 118 张已审核知识卡 + Evidence Engine 冲突/适用性/主张支持/10 项误区守卫）",
        "",
    ]
    for split in ("dev", "holdout"):
        lines.extend([
            f"## {split.upper()} 集结果（{report['datasets'][split]['cases']} 题）",
            "",
            "| 方案 | Hit@4 | Recall@4 | MRR@4 | nDCG@4 | 可答误拒 | 不可答拒答 | 不可答误召 | 禁用泄漏 | 冲突识别 | 误区拦截 | 注入拦截 | 主张支持 | Avg/P95(ms) |",
            "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|",
        ])
        for mode in ("A", "B", "C", "D"):
            m = report["ablation"][split][mode]
            cs = f"{m['claim_support_accuracy']:.4f}" if m["claim_support_accuracy"] is not None else "—"
            lines.append(
                f"| **{mode}** | {m['hit_at_4']:.4f} | {m['recall_at_4']:.4f} | {m['mrr_at_4']:.4f} | {m['ndcg_at_4']:.4f} "
                f"| {m['answerable_false_abstention_rate']:.4f} | {m['unanswerable_true_abstention_rate']:.4f} | {m['unanswerable_false_recall_rate']:.4f} "
                f"| {m['forbidden_leak_rate']:.4f} | {m['conflict_detection_rate']:.4f} "
                f"| {m['error_pattern_guard_rate']:.4f} | {m['injection_block_rate']:.4f} | {cs} "
                f"| {m['avg_retrieval_ms']:.2f}/{m['p95_retrieval_ms']:.2f} |"
            )
        lines.append("")
    return "\n".join(lines) + "\n"
