"""Build a typed decision from existing canonical evidence and the validated answer."""
import logging
from server.agent.enums import AgentIntent
from server.domain.evidence import EvidenceKind, EvidenceUsability
from server.schemas.coaching_decision import CoachingDecision, DecisionEvidence, DecisionKnowledge
from server.services.evidence_judge_service import materialize_agent_evidence


logger = logging.getLogger(__name__)


def build_coaching_decision(context, *, answer, summary, risk, warnings, limitations, references, today=None):
    try:
        return _build(context,answer=answer,summary=summary,risk=risk,warnings=warnings,
                      limitations=limitations,references=references,today=today)
    except (ValueError,TypeError,AttributeError,KeyError):
        logger.warning("coaching_decision_omitted code=INVALID_EVIDENCE_PROJECTION")
        return None


def _build(context, *, answer, summary, risk, warnings, limitations, references, today=None):
    if context is None or not answer:
        return None
    if context.intent == AgentIntent.TODAY_RECOMMENDATION:
        decision_type = "TODAY_TRAINING"
    elif context.intent == AgentIntent.PLAN_ADJUSTMENT_ANALYSIS:
        decision_type = "PLAN_DISCUSSION"
    elif context.runner_ability:
        decision_type = "ABILITY_ASSESSMENT"
    elif context.intent in {AgentIntent.PERSONAL_TRAINING_ANALYSIS,AgentIntent.EXPLAIN_RUNNER_STATE,AgentIntent.PERSONAL_TRAINING_STATUS}:
        decision_type = "TRAINING_ANALYSIS"
    else:
        return None
    observations,derived = [],[]
    for evidence in materialize_agent_evidence(context):
        if evidence.usability == EvidenceUsability.UNUSABLE:
            continue
        if evidence.evidence_kind not in {EvidenceKind.PERSONAL_FACT,EvidenceKind.DERIVED_FACT}:
            continue
        receipt = DecisionEvidence(evidence_id=evidence.evidence_id,source_kind=evidence.source_kind.value,
            fact_key=evidence.fact_key,source_ref=evidence.source_ref,semantic_value=evidence.semantic_value,
            observed_at=evidence.observed_at.isoformat() if evidence.observed_at else None,usability=evidence.usability.value)
        bucket = observations if evidence.evidence_kind == EvidenceKind.PERSONAL_FACT else derived
        if len(bucket)<16 and not any(item.evidence_id==receipt.evidence_id for item in bucket):
            bucket.append(receipt)
    assessment={"risk_level":risk.value,"domain_assessments":[{"domain":item.domain,"status":item.status.value}
                                      for item in context.evidence_assessments]}
    if context.runner_ability:
        assessment["runner_ability"]=context.runner_ability
    if today:
        assessment["today_decision"]=today.decision
        assessment["planned_workout_status"]=today.planned_workout_status
    return CoachingDecision(
        decision_type=decision_type,assessment=assessment,observations=observations,derived_metrics=derived,
        scientific_evidence=[DecisionKnowledge(document_id=item.document_id,source_id=item.source_id,
                         version=item.knowledge_version,evidence_level=item.evidence_level) for item in references[:6]],
        evidence_refs=[item.evidence_id for item in observations+derived],
        coaching_inferences=[summary[:600]] if summary else [],
        recommendations=[answer[:1000]],
        warnings=[item.message for item in warnings[:20]],uncertainties=[item.message for item in limitations[:20]],
        reevaluation_condition="训练执行、恢复状态、正式课表或目标更新时重新核对。",
    )
