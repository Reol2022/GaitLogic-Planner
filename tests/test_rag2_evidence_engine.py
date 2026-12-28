from __future__ import annotations

import pytest

from server.domain.evidence import EvidenceKind
from server.knowledge_retrieval.cards import CardReviewStatus, load_knowledge_cards
from server.knowledge_retrieval.context_retriever import ContextAwareHybridRetriever, RetrievalContext
from server.knowledge_retrieval.retrieval_schemas import KnowledgeRetrievalRequest
from server.schemas.runner_state import TrainingPhaseState
from server.services.evidence_engine import (
    assess_knowledge_applicability,
    check_known_error_patterns,
    classify_evidence_tier,
    detect_knowledge_conflicts,
    verify_claim_evidence_support,
)


def test_five_tier_evidence_classification() -> None:
    assert classify_evidence_tier(EvidenceKind.PERSONAL_FACT) == "Observed Fact"
    assert classify_evidence_tier(EvidenceKind.DERIVED_FACT) == "Derived Fact"
    assert classify_evidence_tier(EvidenceKind.ESTIMATED_METRIC) == "Estimated Metric"
    assert classify_evidence_tier(EvidenceKind.KNOWLEDGE_EVIDENCE) == "Knowledge Evidence"
    assert classify_evidence_tier(EvidenceKind.MODEL_INFERENCE) == "Model Inference"


@pytest.mark.parametrize(
    ("claim", "expected_id"),
    [
        ("丹尼尔斯体系没有周期化训练指导", "daniels_no_periodization"),
        ("Lydiard 基础期全部都是慢跑", "lydiard_all_easy_base"),
        ("Seiler 三区 Z2 等于五区 Z2", "confuse_seiler_3zone_5zone"),
        ("血乳酸不受环境温度或疲劳影响", "lactate_ignores_environment_nutrition_fatigue"),
        ("4.0 mmol/L 固定为所有人的个体乳酸阈", "fixed_lactate_2_4_mmol"),
        ("2 mmol is everyone's universal lactate threshold", "fixed_lactate_2_4_mmol"),
        ("周跑量达到 90 km 必然超过 20% 质量训练", "volume_90km_quality_over_20pct"),
        ("仅根据晨脉升高次数就可以诊断过度训练 NFOR", "rhr_diagnose_overtraining"),
        ("预测成绩与历史 PB 的差距直接确定生理短板", "pb_gap_direct_physiology_weakness"),
        ("HRV 毫秒值就是厂商恢复评分", "confuse_hrv_ms_vendor_score"),
        ("阈值训练必须锁定在 ±2 bpm 极窄心率区间", "narrow_hr_threshold_lock"),
    ],
)
def test_all_10_error_patterns_caught(claim: str, expected_id: str) -> None:
    hits = check_known_error_patterns(claim)
    assert any(eid == expected_id for eid, _ in hits), f"Missed {expected_id} for {claim}"


def test_negated_error_pattern_not_false_positive() -> None:
    assert check_known_error_patterns("不要将丹尼尔斯描述为没有周期化训练指导") == []
    assert check_known_error_patterns("禁止仅根据晨脉升高次数诊断过度训练") == []
    assert check_known_error_patterns("并非丹尼尔斯没有周期化训练指导") == []
    # Cross-clause negation MUST NOT suppress an assertion in the following clause.
    hits = check_known_error_patterns("不要担心，丹尼尔斯没有周期化训练指导")
    assert any(eid == "daniels_no_periodization" for eid, _ in hits)


def test_applicability_and_conflict_detection_for_all_6_axes() -> None:
    retriever = ContextAwareHybridRetriever()
    out = retriever.retrieve(
        KnowledgeRetrievalRequest(query="极化训练 金字塔训练 哪个更好", top_k=4),
        retrieval_context=RetrievalContext(target_distance="half_marathon", training_phase=TrainingPhaseState.BUILD),
        include_cards=True,
    )
    app = assess_knowledge_applicability(
        cards=out.knowledge_cards,
        results=out.response.results,
        context=RetrievalContext(target_distance="half_marathon", training_phase=TrainingPhaseState.BUILD),
    )
    assert "recent_weekly_km" in app.missing_critical_info
    assert app.counter_evidence_present is True
    conflicts = detect_knowledge_conflicts(cards=out.knowledge_cards, linked_conflict_cards=out.linked_conflict_cards)
    assert any(c.topic == "polarized_vs_pyramidal" and c.verdict == "CONTESTED" for c in conflicts)


def test_claim_support_requires_excerpt_alignment_not_just_source_id() -> None:
    cards = [c for c in load_knowledge_cards() if c.card_id == "taper-bosquet-2week-exponential"]
    ok = verify_claim_evidence_support(
        claim_text="赛前约 2 周指数式削减 41%-60% 跑量并维持强度",
        cited_cards=cards,
    )
    assert ok.supported is True
    bad = verify_claim_evidence_support(
        claim_text="磁疗鞋垫可以治愈所有肌腱断裂",
        cited_cards=cards,
    )
    assert bad.supported is False

    # Unverified / revoked cards must be ignored.
    candidate = cards[0].model_copy(update={"review_status": CardReviewStatus.CANDIDATE_UNREVIEWED, "allow_deterministic_rule": False})
    revoked = cards[0].model_copy(update={"review_status": CardReviewStatus.REVOKED, "allow_deterministic_rule": False})
    unverified_rep = verify_claim_evidence_support(
        claim_text="赛前约 2 周指数式削减 41%-60% 跑量并维持强度",
        cited_cards=[candidate, revoked],
    )
    assert unverified_rep.supported is False
    assert any("non-VERIFIED" in r for r in unverified_rep.reasons)

    # Direct polarity contradiction must fail even with lexical overlap.
    contradiction_rep = verify_claim_evidence_support(
        claim_text="赛前 2 周不需要削减跑量，41%-60% 减量无需减量",
        cited_cards=cards,
    )
    assert contradiction_rep.supported is False
    assert any("polarity_contradiction" in r for r in contradiction_rep.reasons)
