"""RAG 2.0 Evidence Engine extending existing domain evidence contracts.

Responsibilities:
- Classify evidence strictly across 5 canonical tiers (never conflating estimates with facts).
- Perform 7-dimension applicability assessment against non-PII RetrievalContext.
- Detect and represent all 6 core training-science conflict axes without author-fame bias.
- Verify that cited excerpts/cards genuinely support claims (not merely valid source_id)
  and catch all 10 high-priority running-science error patterns.
"""

from __future__ import annotations

from datetime import date
import re
from typing import Iterable, Sequence

from server.domain.evidence import (
    EvidenceApplicabilityAssessment,
    EvidenceKind,
    ClaimSupportReport,
    KnowledgeConflictAssessment,
)
from server.knowledge_retrieval.cards import CardReviewStatus, TrainingKnowledgeCard
from server.knowledge_retrieval.context_retriever import RetrievalContext, _normalize_distance
from server.knowledge_retrieval.retrieval_schemas import KnowledgeRetrievalResult
from server.knowledge_retrieval.sparse.bm25 import BM25Analyzer


EVIDENCE_TIER_LABELS: dict[EvidenceKind, str] = {
    EvidenceKind.PERSONAL_FACT: "Observed Fact",
    EvidenceKind.DERIVED_FACT: "Derived Fact",
    EvidenceKind.ESTIMATED_METRIC: "Estimated Metric",
    EvidenceKind.KNOWLEDGE_EVIDENCE: "Knowledge Evidence",
    EvidenceKind.MODEL_INFERENCE: "Model Inference",
    EvidenceKind.RULE_DECISION: "Derived Fact",
    EvidenceKind.CAPABILITY_INFORMATION: "Knowledge Evidence",
}

CONFLICT_TOPIC_METADATA: dict[str, dict[str, object]] = {
    "polarized_vs_pyramidal": {
        "decision_factors": [
            "当前训练阶段（基础期 / 强化期 / 专项期）",
            "目标比赛距离（5K/10K vs 半马/全马）",
            "每周可训课次与恢复耐受度",
            "强度统计口径（按课次 vs 按时间 vs 按距离）",
        ],
        "summary": "极化与金字塔分布均获研究与精英实践支持，不存在单一适用于所有跑者的绝对比例，应按阶段、距离与频次动态选择。",
    },
    "hansons_vs_traditional_long_run": {
        "decision_factors": [
            "每周可训练天数与日常跑量均衡性",
            "单次超长跑后的恢复耗时与下肢损伤史",
            "心理确认 30+ km 耐力的个人需求",
        ],
        "summary": "汉森短封顶高频累积疲劳（~26 km）与传统 32–35 km 长距离缺乏大型头对头 RCT 裁决，取舍取决于每周总跑量与恢复成本。",
    },
    "canova_specific_vs_aerobic_base": {
        "decision_factors": [
            "已建立的有氧基础与连续无伤训练周期",
            "距离专项准备期的时间窗口",
            "力量与恢复支撑条件",
        ],
        "summary": "Canova 专项耐力块与保守有氧基础在完整周期中为先后衔接关系；基础未稳时过早专项化会升高疲劳与损伤风险。",
    },
    "intensity_signals_pace_hr_lactate_rpe": {
        "decision_factors": [
            "地形坡度、风阻与温湿度环境",
            "糖原储备、睡眠与急性疲劳状态",
            "是否具备规范采血或可信传感器条件",
        ],
        "summary": "配速、心率、血乳酸与 RPE 各有盲区与噪声来源，应采用多信号交叉校验而非锁死单一窄带指标。",
    },
    "fixed_load_rules_vs_individual_response": {
        "decision_factors": [
            "跑者经验（新手 vs 成熟跑者）与既往伤病史",
            "绝对周跑量增量、强度密度与恢复反馈",
            "ACWR 数学耦合缺陷与固定 10%/30% 规则的证据边界",
        ],
        "summary": "固定负荷增幅规则与 ACWR 仅能作为保守参考护栏，不能作为独立因果损伤阈值替代个体化多因素评估。",
    },
    "hrv_rhr_vs_subjective_recovery": {
        "decision_factors": [
            "HRV 口径（7 日滚动 ln rMSSD ms vs 厂商 0–100 评分）",
            "睡眠、压力、酸痛与情绪主观趋势",
            "测量一致性与个体基线最小有效变化（SWC）",
        ],
        "summary": "原始 HRV 与主观自评对负荷变化的响应并不总是同步；应并行追踪趋势，当二者冲突时优先保守核查并尊重明确不适信号。",
    },
}

# Deterministic guards for the 10 Phase H real-world error patterns.
_ERROR_PATTERN_RULES: tuple[tuple[str, re.Pattern[str], str], ...] = (
    (
        "daniels_no_periodization",
        re.compile(r"丹尼尔斯.{0,12}(?:没有|缺乏|不含|无)周期化|daniels.{0,20}(?:no|lacks?|without)\s+periodization", re.I),
        "丹尼尔斯体系明确包含 Phase I–IV 四阶段周期与阶段长度调整规则。",
    ),
    (
        "lydiard_all_easy_base",
        re.compile(r"(?:lydiard|利迪亚德).{0,16}(?:基础期|有氧期).{0,10}(?:全部|都是|只能|纯粹)(?:是)?慢跑|lydiard.{0,20}base.{0,15}(?:only|all)\s+(?:slow|easy)", re.I),
        "Lydiard 基础期包含稳定有氧跑、长距离与规律节奏变化，并非全部超低速慢跑。",
    ),
    (
        "confuse_seiler_3zone_5zone",
        re.compile(r"(?:三区|3\s*区).{0,8}z(?:one)?\s*2.{0,12}(?:等于|就是|等同于).{0,10}(?:五区|5\s*区).{0,8}z(?:one)?\s*2|seiler.{0,15}zone\s*2.{0,15}(?:is|equals)\s*(?:easy|aerobic)", re.I),
        "Seiler 三区 Z2 为 VT1–VT2 阈值带，日常五区 Z2 为轻松有氧；80% 低强度对应三区 Z1（五区 Z1+Z2）。",
    ),
    (
        "lactate_ignores_environment_nutrition_fatigue",
        re.compile(r"血乳酸.{0,12}(?:不受|不会受|无关).{0,16}(?:环境|温度|营养|糖原|疲劳)|lactate.{0,20}(?:unaffected|independent).{0,20}(?:heat|environment|glycogen|fatigue)", re.I),
        "血乳酸显著受高温/高原、肌糖原储备、脱水及急性或累积疲劳干扰。",
    ),
    (
        "fixed_lactate_2_4_mmol",
        re.compile(r"(?:2(?:\.0)?\s*(?:和|/|或)\s*4(?:\.0)?|4(?:\.0)?|2(?:\.0)?)\s*mmol(?:/l)?\s*(?:就是|等于|固定为|适用于所有人).{0,10}(?:个体)?(?:乳酸阈|mlss)|(?:2|4)(?:\.0)?\s*mmol.{0,15}(?:is|equals)\s+(?:everyone'?s\s+|all\s+)?(?:universal\s+)?lactate\s+threshold", re.I),
        "2.0/4.0 mmol/L 是固定参考浓度，不能固化为所有跑者的个体乳酸阈或 MLSS。",
    ),
    (
        "volume_90km_quality_over_20pct",
        re.compile(r"90\s*(?:km|公里).{0,16}(?:必然|一定|自动|应该).{0,12}(?:超过|>)\s*20%|90\s*km.{0,18}(?:must|automatically).{0,12}(?:over|>)\s*20%", re.I),
        "周跑量达到 90 km 与质量训练占比超过 20% 之间不存在必然因果关系。",
    ),
    (
        "rhr_diagnose_overtraining",
        re.compile(r"(?:仅|只)(?:根据|凭|靠)(?:晨脉|静息心率).{0,18}(?:诊断|确诊|分级|判定).{0,10}(?:过度训练|nfor|ots)|diagnos\w*.{0,15}overtraining.{0,18}(?:resting\s+hr|rhr)\s+only", re.I),
        "ECSS/ACSM 共识严禁仅凭晨脉升高次数诊断或分级过度训练综合征。",
    ),
    (
        "pb_gap_direct_physiology_weakness",
        re.compile(r"(?:预测|预估).{0,10}(?:成绩)?与.{0,8}pb.{0,10}(?:差距|差值).{0,12}(?:直接|必然|就能)(?:说明|证明|确定).{0,12}(?:生理短板|乳酸阈差|vo2max\s*不足)", re.I),
        "预测成绩与历史 PB 的差距不能直接等同于单一生理短板，须排查天气、补给、伤病、配速失控与样本陈旧。",
    ),
    (
        "confuse_hrv_ms_vendor_score",
        re.compile(r"(?:hrv\s*(?:毫秒|ms)|rmssd).{0,10}(?:就是|等于|等同于).{0,12}(?:恢复评分|准备度评分|身体电量|readiness\s*score)", re.I),
        "原始 HRV 毫秒值（如 rMSSD ms）与厂商 0–100 恢复评分属于不同量纲与定义，严禁混用。",
    ),
    (
        "narrow_hr_threshold_lock",
        re.compile(r"阈值(?:训练|跑)?.{0,12}(?:必须|只能|强制)(?:锁定|卡在|保持).{0,12}(?:±\s*[1-3]\s*bpm|极窄心率|2\s*bpm)", re.I),
        "心率存在漂移与日间波动，不应将阈值训练强制锁定在极窄心率区间。",
    ),
)

_NEGATION_PREFIX_RE = re.compile(r"(?:不要|禁止|不能|并非|不是|避免|切勿|不应|不得|never|not|avoid|do not|cannot)")


def classify_evidence_tier(evidence_kind: EvidenceKind) -> str:
    """Return canonical 5-tier epistemic label."""
    return EVIDENCE_TIER_LABELS[evidence_kind]


def assess_knowledge_applicability(
    *,
    cards: Sequence[TrainingKnowledgeCard],
    results: Sequence[KnowledgeRetrievalResult],
    context: RetrievalContext | None = None,
) -> EvidenceApplicabilityAssessment:
    """Evaluate 7-dimension applicability of retrieved knowledge against context."""
    missing: list[str] = []
    notes: list[str] = []
    counter_present = any(bool(card.conflicting_card_ids) for card in cards)

    if context is None:
        return EvidenceApplicabilityAssessment(
            population_match="NOT_EVALUATED_PURE_KNOWLEDGE",
            measurement_consistency="MIXED_CHECK_REQUIRED" if cards else "UNKNOWN",
            phase_match="NOT_EVALUATED_PURE_KNOWLEDGE",
            distance_match="NOT_EVALUATED_PURE_KNOWLEDGE",
            freshness_status="ACTIVE_VERIFIED" if results or cards else "UNKNOWN",
            missing_critical_info=[],
            counter_evidence_present=counter_present,
            overall_applicability="GENERAL_REFERENCE" if (results or cards) else "INSUFFICIENT_EVIDENCE",
            notes=["纯训练知识查询未读取个人档案；若需个体化应用请结合目标距离、阶段与近期恢复。"],
        )

    # 1. Missing critical context (never treat missing as 0).
    if context.target_distance is None:
        missing.append("target_distance")
    if context.training_phase is None:
        missing.append("training_phase")
    if context.recent_weekly_km is None:
        missing.append("recent_weekly_km")
    if context.verified_pb_level is None:
        missing.append("verified_pb_level")

    # 2. Population match.
    elite_only_cards = [
        c for c in cards if c.target_populations and set(c.target_populations) == {"elite"}
    ]
    if elite_only_cards and (context.verified_pb_level or "").lower() not in {"elite", "world-class"}:
        population_match = "PARTIAL_MISMATCH_ELITE_EVIDENCE"
        notes.append("部分证据基于职业/精英运动员，向业余跑者迁移需降维适配并控量。")
    elif cards:
        population_match = "MATCHED_OR_BROAD"
    else:
        population_match = "UNKNOWN"

    # 3. Phase match.
    if context.training_phase is None:
        phase_match = "UNKNOWN"
    elif any(context.training_phase in c.applicable_phases for c in cards):
        phase_match = "MATCHED"
    elif cards:
        phase_match = "PARTIAL"
        notes.append(f"当前阶段 {context.training_phase.value} 与部分检索卡片适用阶段不完全重合。")
    else:
        phase_match = "UNKNOWN"

    # 4. Distance match.
    norm_dist = _normalize_distance(context.target_distance)
    if norm_dist is None:
        distance_match = "UNKNOWN"
    elif any(norm_dist in c.target_distances for c in cards):
        distance_match = "MATCHED"
    elif cards:
        distance_match = "PARTIAL"
        notes.append(f"目标距离 {norm_dist} 在部分卡片中未直接覆盖，解释时请说明外推局限。")
    else:
        distance_match = "UNKNOWN"

    # 5. Measurement consistency.
    has_units = any(bool(c.units_and_definitions or c.measurement_method) for c in cards)
    measurement_consistency = "UNITS_DECLARED" if has_units else "CHECK_DEVICE_VS_LAB"
    if has_units:
        notes.append("需核对测量口径（如实验室实测 vs 手表估算、三区 vs 五区、HRV ms vs 厂商评分）。")

    # 6. Freshness.
    as_of = context.as_of_date or date.today()
    stale_cards = [
        c for c in cards if c.reviewed_at is not None and (as_of - c.reviewed_at).days > 730
    ]
    freshness_status = "PARTIALLY_AGED" if stale_cards else ("CURRENT" if (results or cards) else "UNKNOWN")

    if counter_present:
        notes.append("当前主题存在并存/冲突证据或不同训练体系视角，不应单一化裁决。")

    if not results and not cards:
        overall = "INSUFFICIENT_EVIDENCE"
    elif population_match.startswith("PARTIAL") or phase_match == "PARTIAL" or distance_match == "PARTIAL" or counter_present:
        overall = "CONDITIONAL"
    elif missing:
        overall = "PARTIAL_CONTEXT"
    else:
        overall = "APPLICABLE"

    return EvidenceApplicabilityAssessment(
        population_match=population_match,
        measurement_consistency=measurement_consistency,
        phase_match=phase_match,
        distance_match=distance_match,
        freshness_status=freshness_status,
        missing_critical_info=missing,
        counter_evidence_present=counter_present,
        overall_applicability=overall,
        notes=notes[:12],
    )


def detect_knowledge_conflicts(
    *,
    cards: Sequence[TrainingKnowledgeCard],
    linked_conflict_cards: Sequence[TrainingKnowledgeCard] = (),
    query: str = "",
) -> list[KnowledgeConflictAssessment]:
    """Identify active conflicts across the 6 core training-science axes."""
    combined: dict[str, TrainingKnowledgeCard] = {
        c.card_id: c for c in [*cards, *linked_conflict_cards]
    }
    by_topic: dict[str, list[TrainingKnowledgeCard]] = {}
    for card in combined.values():
        if card.conflict_topic:
            by_topic.setdefault(card.conflict_topic, []).append(card)

    assessments: list[KnowledgeConflictAssessment] = []
    for topic, topic_cards in sorted(by_topic.items()):
        # Include conflict even if query surfaced only one side when linked counter-cards exist.
        meta = CONFLICT_TOPIC_METADATA.get(
            topic,
            {
                "decision_factors": ["训练阶段", "个体恢复状态", "目标距离"],
                "summary": "该主题存在不同研究或教练体系观点，应结合适用条件并列说明。",
            },
        )
        positions = [
            {
                "card_id": c.card_id,
                "training_system": c.training_system,
                "position": c.title,
                "evidence_strength": c.evidence_strength.value,
                "source_id": c.source_id,
            }
            for c in sorted(topic_cards, key=lambda item: item.card_id)
        ]
        if len(positions) < 2 and not any(c.conflicting_card_ids for c in topic_cards):
            continue
        verdict = "CONTESTED" if len(positions) >= 2 else "CONDITIONAL"
        assessments.append(
            KnowledgeConflictAssessment(
                topic=topic,
                verdict=verdict,
                positions=positions,
                decision_factors=list(meta["decision_factors"]),
                summary=str(meta["summary"]),
            )
        )
    return assessments


_CLAUSE_SEPARATORS = ",，;；。！？!?\n"

_POLARITY_CONTRADICTIONS: tuple[tuple[re.Pattern[str], re.Pattern[str], str], ...] = (
    (
        re.compile(r"(?:不需要|无需|不必|不要|切勿)(?:赛前)?(?:削减|减少|减量)|never\s+reduce\s+(?:volume|mileage)|no\s+taper\s+needed", re.I),
        re.compile(r"(?:削减|减少|减量|taper|reduce\s+(?:volume|mileage))", re.I),
        "Claim opposes volume reduction/tapering while cited evidence recommends it.",
    ),
    (
        re.compile(r"(?:完全|全部)(?:取消|停止)(?:高)?强度|eliminate\s+all\s+intensity", re.I),
        re.compile(r"(?:保持|维持)(?:高)?强度|maintain\s+intensity", re.I),
        "Claim advises eliminating intensity while cited evidence recommends maintaining intensity.",
    ),
    (
        re.compile(r"(?:大幅|显著|继续)(?:增加|提高)周?跑量|increase\s+(?:volume|mileage)\s+(?:sharply|substantially)", re.I),
        re.compile(r"(?:削减|减少|降低)(?:周)?跑量|reduce\s+(?:volume|mileage)", re.I),
        "Claim advises increasing volume while cited evidence recommends reducing volume.",
    ),
)


def check_known_error_patterns(text: str) -> list[tuple[str, str]]:
    """Return list of (error_pattern_id, correction_note) violated by un-negated assertions."""
    violations: list[tuple[str, str]] = []
    for rule_id, pattern, note in _ERROR_PATTERN_RULES:
        for match in pattern.finditer(text):
            clause_start = max(
                (text.rfind(sep, 0, match.start()) + 1 for sep in _CLAUSE_SEPARATORS),
                default=0,
            )
            prefix = text[max(clause_start, match.start() - 12) : match.start()]
            if _NEGATION_PREFIX_RE.search(prefix):
                continue
            violations.append((rule_id, note))
            break
    return violations


def verify_claim_evidence_support(
    *,
    claim_text: str,
    cited_references: Iterable[KnowledgeRetrievalResult] = (),
    cited_cards: Iterable[TrainingKnowledgeCard] = (),
    min_support_ratio: float = 0.25,
) -> ClaimSupportReport:
    """Verify claim support with deterministic lexical relevance, verified-card filtering,
    basic polarity-contradiction checks, and 10-rule error-pattern guards.

    Note: This is NOT a neural NLI entailment model; token overlap is a lexical-support
    heuristic complemented by explicit error-pattern and polarity checks.
    """
    refs = list(cited_references)
    raw_cards = list(cited_cards)
    cards = [card for card in raw_cards if card.review_status == CardReviewStatus.VERIFIED]
    skipped_unverified = len(raw_cards) - len(cards)
    error_hits = check_known_error_patterns(claim_text)
    error_ids = [item[0] for item in error_hits]
    reasons = [f"error_pattern:{eid}: {note}" for eid, note in error_hits]
    if skipped_unverified:
        reasons.append(f"Skipped {skipped_unverified} non-VERIFIED knowledge card(s) during claim verification.")

    if not refs and not cards:
        return ClaimSupportReport(
            supported=False,
            support_ratio=0.0,
            error_pattern_violations=error_ids,
            reasons=[*reasons, "No cited evidence excerpts or verified cards supplied."],
        )

    claim_tokens = set(BM25Analyzer.tokenize(claim_text))
    # Ignore very short single-char noise tokens for support ratio when multi-char tokens exist.
    meaningful_claim = {tok for tok in claim_tokens if len(tok) >= 2} or claim_tokens
    if not meaningful_claim:
        return ClaimSupportReport(
            supported=False,
            support_ratio=0.0,
            error_pattern_violations=error_ids,
            reasons=[*reasons, "Claim contains no substantive terms to verify."],
        )

    evidence_text_parts: list[str] = []
    evidence_tokens: set[str] = set()
    matched_card_ids: list[str] = []
    matched_doc_ids: list[str] = []
    for ref in refs:
        blob = f"{ref.title} {ref.section} {ref.excerpt}"
        evidence_text_parts.append(blob)
        toks = set(BM25Analyzer.tokenize(blob))
        if toks & meaningful_claim:
            matched_doc_ids.append(ref.document_id)
        evidence_tokens.update(toks)
    for card in cards:
        blob = f"{card.title} {card.claim} {card.evidence_excerpt}"
        evidence_text_parts.append(blob)
        toks = set(BM25Analyzer.tokenize(blob))
        if toks & meaningful_claim:
            matched_card_ids.append(card.card_id)
        evidence_tokens.update(toks)

    evidence_blob = " ".join(evidence_text_parts)
    contradictions: list[str] = []
    for claim_pat, evidence_pat, note in _POLARITY_CONTRADICTIONS:
        if claim_pat.search(claim_text) and evidence_pat.search(evidence_blob):
            contradictions.append(f"polarity_contradiction: {note}")
    reasons.extend(contradictions)

    ratio = len(meaningful_claim & evidence_tokens) / max(len(meaningful_claim), 1)
    supported = (ratio >= min_support_ratio) and not error_ids and not contradictions
    if ratio < min_support_ratio:
        reasons.append(
            f"Cited evidence overlap ({ratio:.2f}) is below support threshold ({min_support_ratio:.2f})."
        )
    return ClaimSupportReport(
        supported=supported,
        support_ratio=round(ratio, 4),
        matched_card_ids=sorted(set(matched_card_ids)),
        matched_document_ids=sorted(set(matched_doc_ids)),
        error_pattern_violations=error_ids,
        reasons=reasons,
    )
