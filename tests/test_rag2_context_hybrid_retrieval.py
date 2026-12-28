from __future__ import annotations

from server.knowledge_retrieval.context_retriever import ContextAwareHybridRetriever, RetrievalContext
from server.knowledge_retrieval.hybrid.fusion import ReciprocalRankFusion
from server.knowledge_retrieval.retrieval_schemas import KnowledgeRetrievalRequest
from server.knowledge_retrieval.sparse.bm25 import expand_bilingual_query
from server.schemas.runner_state import TrainingPhaseState


def test_bilingual_synonym_expansion() -> None:
    assert "最大摄氧量" in expand_bilingual_query("VO2max training")
    assert "polarized" in expand_bilingual_query("极化训练")
    assert "double threshold" in expand_bilingual_query("挪威模式")
    # ASCII terms must respect word boundaries (no false substring triggers).
    assert expand_bilingual_query("average pace") == "average pace"
    assert expand_bilingual_query("clean form") == "clean form"
    assert expand_bilingual_query("lots of miles") == "lots of miles"
    assert expand_bilingual_query("wheat bread") == "wheat bread"
    # True standalone ASCII terms still expand.
    assert "大龄跑者" in expand_bilingual_query("age group runner")
    assert "相对能量不足" in expand_bilingual_query("lea risk")
    assert "过度训练" in expand_bilingual_query("ots symptoms")
    assert "高温" in expand_bilingual_query("heat acclimation")


def test_revoked_backing_document_source_excludes_cards_at_runtime() -> None:
    retriever = ContextAwareHybridRetriever()
    out = retriever.retrieve(
        KnowledgeRetrievalRequest(query="极化训练 金字塔训练 区别", top_k=4),
        retrieval_context=RetrievalContext(revoked_source_ids=["kenneally-casado-2018-tid-review"]),
        include_cards=True,
    )
    assert all(r.source_id != "kenneally-casado-2018-tid-review" for r in out.response.results)
    assert all(c.evidence_document_id != "tid-polarized-vs-pyramidal-vs-threshold" for c in out.knowledge_cards)
    assert all(c.evidence_document_id != "tid-polarized-vs-pyramidal-vs-threshold" for c in out.linked_conflict_cards)


def test_weighted_rrf_respects_weights() -> None:
    fusion = ReciprocalRankFusion(rank_constant=60, dense_weight=0.5, bm25_weight=2.0)
    fused = fusion.fuse(dense_chunk_ids=["d1", "b1"], bm25_chunk_ids=["b1", "d1"], top_k=2)
    assert fused[0].chunk_id == "b1"


def test_pure_knowledge_query_works_without_profile_and_missing_context_stays_none() -> None:
    retriever = ContextAwareHybridRetriever()
    out = retriever.retrieve(
        KnowledgeRetrievalRequest(query="极化训练 金字塔训练 区别", top_k=4),
        retrieval_context=None,
        include_cards=True,
    )
    assert out.response.results
    assert out.knowledge_cards
    assert out.linked_conflict_cards or any(c.conflict_topic == "polarized_vs_pyramidal" for c in out.knowledge_cards)

    ctx = RetrievalContext(target_distance="marathon", training_phase=TrainingPhaseState.BUILD)
    assert ctx.recent_weekly_km is None  # Missing stays None, never 0.
    out_ctx = retriever.retrieve(
        KnowledgeRetrievalRequest(query="马拉松 长距离 汉森 传统", top_k=4),
        retrieval_context=ctx,
        include_cards=True,
    )
    assert any(r.document_id == "system-marathon-philosophies-hansons-pfitzinger" for r in out_ctx.response.results)


def test_revoked_source_and_document_blocked_at_runtime() -> None:
    retriever = ContextAwareHybridRetriever()
    out = retriever.retrieve(
        KnowledgeRetrievalRequest(query="赛前减量 2周 41%-60%", top_k=4),
        retrieval_context=RetrievalContext(revoked_document_ids=["taper-bosquet-meta-analysis"]),
        include_cards=True,
    )
    assert all(r.document_id != "taper-bosquet-meta-analysis" for r in out.response.results)
    assert all(c.evidence_document_id != "taper-bosquet-meta-analysis" for c in out.knowledge_cards)


def test_document_diversity_and_mode_d_abstention_integrity() -> None:
    retriever = ContextAwareHybridRetriever()
    out = retriever.retrieve(
        KnowledgeRetrievalRequest(query="polarized vs pyramidal training intensity distribution", top_k=4),
        include_cards=True,
    )
    doc_ids = [r.document_id for r in out.response.results]
    assert len(doc_ids) == len(set(doc_ids)) == 4
    assert "tid-polarized-training-evidence-en" in doc_ids
    assert "tid-polarized-vs-pyramidal-vs-threshold" in doc_ids

    # When min_bm25_score filters out all lexical hits, cards MUST NOT bypass abstention.
    abstained = retriever.retrieve(
        KnowledgeRetrievalRequest(query="量子纠缠跑鞋磁疗在火星马拉松的临床疗效", top_k=4),
        include_cards=True,
        min_bm25_score=13.0,
    )
    assert abstained.response.results == []
    assert abstained.knowledge_cards == []
