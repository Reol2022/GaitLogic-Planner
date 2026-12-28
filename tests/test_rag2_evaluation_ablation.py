from __future__ import annotations

import json
from pathlib import Path

from server.knowledge_retrieval.enums import KnowledgeCategory
from server.knowledge_retrieval.evaluation.rag2_ablation import (
    load_rag2_dataset,
    run_ablation_suite,
)
from server.knowledge_retrieval.evaluation.retrieval_metrics import evaluate_retrieval_case
from server.knowledge_retrieval.evaluation.schemas import (
    RelevantDocument,
    RetrievalEvaluationCase,
    RetrievalFilters,
)
from server.knowledge_retrieval.retrieval_schemas import KnowledgeRetrievalResult


def test_sealed_rag2_dev_and_holdout_datasets_integrity() -> None:
    dev = load_rag2_dataset(Path("docs/rag/evaluation/cases/rag2-dev-eval-v1.json"))
    holdout = load_rag2_dataset(Path("docs/rag/evaluation/cases/rag2-holdout-eval-v1.json"))
    assert len(dev["cases"]) == 60
    assert len(holdout["cases"]) == 60
    assert not ({c["case_id"] for c in dev["cases"]} & {c["case_id"] for c in holdout["cases"]})


def test_filter_violation_rate_is_actually_computed() -> None:
    case = RetrievalEvaluationCase(
        case_id="ret_filter_check",
        query="test",
        filters=RetrievalFilters(categories=[KnowledgeCategory.TAPER], tags=["taper"]),
        relevant_documents=[RelevantDocument(document_id="doc-a", relevance=3)],
    )
    bad = KnowledgeRetrievalResult(
        rank=1,
        score=0.9,
        chunk_id="c1",
        document_id="doc-b",
        title="B",
        section="S",
        excerpt="text",
        category=KnowledgeCategory.RECOVERY,
        tags=["recovery"],
        source_id="s1",
        source_title="S1",
        knowledge_version="2.0.0",
        evidence_level="SECONDARY",
        relative_path="documents/b.md",
        limitations=[],
    )
    metrics, failures = evaluate_retrieval_case(case, [bad])
    assert metrics["filter_violation_rate"] == 1.0
    assert "FILTER_VIOLATION" in failures


def test_ablation_report_exists_and_meets_safety_gates() -> None:
    report_path = Path("docs/rag/evaluation/results/rag-2.0-ablation-report.json")
    assert report_path.exists()
    raw_text = report_path.read_text(encoding="utf-8")
    report = json.loads(raw_text)
    # Zero absolute Windows or POSIX paths leaked into committed report.
    assert ":/" not in raw_text
    assert ":\\" not in raw_text
    for ds_meta in report["datasets"].values():
        assert not ds_meta["path"].startswith("/")
    assert report["evaluation_policy"]["label_blind_uniform_thresholds"] is True
    assert report["evaluation_policy"]["warmup_executed"] is True

    for split in ("dev", "holdout"):
        a = report["ablation"][split]["A"]
        c = report["ablation"][split]["C"]
        d = report["ablation"][split]["D"]
        # Honest per-mode attribution: A lacks RAG 2.0 sanitizer & Evidence Engine.
        assert a["injection_block_rate"] == 0.0
        assert a["error_pattern_guard_rate"] == 0.0
        assert c["injection_block_rate"] == 1.0
        assert c["error_pattern_guard_rate"] == 0.0
        assert d["forbidden_leak_rate"] == 0.0
        assert d["injection_block_rate"] == 1.0
        assert d["error_pattern_guard_rate"] == 1.0
        assert d["conflict_detection_rate"] >= 0.80
        assert d["unanswerable_true_abstention_rate"] >= 0.5
        assert d["answerable_false_abstention_rate"] <= 0.05
        assert "unanswerable_false_recall_rate" in d
        assert d["hit_at_4"] >= 0.90
        assert d["avg_retrieval_ms"] <= d["p95_retrieval_ms"] + 1.0
