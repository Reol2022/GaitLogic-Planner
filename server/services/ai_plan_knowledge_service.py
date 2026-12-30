"""Non-PII, draft-only RAG 2.0 knowledge retrieval helper for AI Plan Generation.

Strict invariants:
- Queries are built ONLY from controlled generic training fields (target distance, goal type,
  preferred training systems, runner level bucket). Raw injury_notes, goal_description, and
  user_id NEVER leave this module into retrieval or embeddings.
- Gracefully degrades when corpus/cards are unavailable; NEVER blocks plan generation or
  consumes user quota on retrieval errors.
- Retrieved knowledge is strictly reference guidance — it NEVER bypasses deterministic
  safety validators or grants plan-write permission.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from planner_core.config import PROJECT_ROOT
from server.knowledge_retrieval.context_retriever import (
    ContextAwareHybridRetriever,
    RetrievalContext,
)
from server.knowledge_retrieval.enums import KnowledgeCategory
from server.knowledge_retrieval.retrieval_schemas import KnowledgeRetrievalRequest
from server.services.evidence_engine import (
    assess_knowledge_applicability,
    detect_knowledge_conflicts,
)

logger = logging.getLogger(__name__)


def build_safe_ai_plan_query(
    *,
    training_goal_type: str = "race",
    target_distance: str | None = None,
    preferred_training_systems: list[str] | None = None,
    runner_level: str | None = None,
) -> str:
    """Build a strictly non-PII generic query from controlled planning attributes."""
    parts: list[str] = []
    if training_goal_type == "regular_training":
        parts.append("规律跑步 健康有氧 渐进周跑量 强度分布")
    else:
        dist_labels = {
            "1500m": "1500m 中距离 周期化 VO2max",
            "3000m": "3000m 中距离 周期化 VO2max",
            "5000m": "5K 间歇 阈值 周期化",
            "10000m": "10K 阈值 间歇 周期化",
            "half_marathon": "半马 乳酸阈 长距离 周期化 赛前减量",
            "marathon": "马拉松 长距离 周期化 赛前减量 补给",
        }
        if target_distance and target_distance in dist_labels:
            parts.append(dist_labels[target_distance])
        else:
            parts.append("跑步训练 周期化 强度分布 长距离 恢复")
    if preferred_training_systems:
        safe_systems = [
            s.strip().lower()
            for s in preferred_training_systems
            if s and s.strip().lower() in {
                "daniels", "lydiard", "canova", "pfitzinger",
                "hansons", "norwegian", "polarized", "pyramidal", "tinman",
            }
        ]
        if safe_systems:
            parts.append(" ".join(safe_systems))
    if runner_level and runner_level.strip().lower() in {"beginner", "novice", "intermediate", "advanced"}:
        if runner_level.strip().lower() in {"beginner", "novice"}:
            parts.append("新手 渐进 伤病预防")
    return " ".join(parts).strip() or "跑步训练 周期化 恢复"


def retrieve_ai_plan_knowledge(
    *,
    training_goal_type: str = "race",
    target_distance: str | None = None,
    preferred_training_systems: list[str] | None = None,
    runner_level: str | None = None,
    recovery_risk_flags: list[str] | None = None,
    top_k: int = 4,
    retriever: ContextAwareHybridRetriever | None = None,
    corpus_manifest_path: Path | None = None,
    cards_dir: Path | None = None,
) -> dict[str, Any]:
    """Return bounded, traceable knowledge evidence bundle for AI plan draft generation."""
    query = build_safe_ai_plan_query(
        training_goal_type=training_goal_type,
        target_distance=target_distance,
        preferred_training_systems=preferred_training_systems,
        runner_level=runner_level,
    )
    try:
        active_retriever = retriever
        if active_retriever is None:
            resolved_manifest = (
                corpus_manifest_path
                if corpus_manifest_path is not None
                else PROJECT_ROOT / "knowledge" / "manifests" / "corpus-v2.json"
            )
            resolved_cards = (
                cards_dir
                if cards_dir is not None
                else PROJECT_ROOT / "knowledge" / "cards"
            )
            if not resolved_manifest.exists():
                return {"status": "UNAVAILABLE", "query": query, "references": [], "knowledge_cards": [], "applicability": None, "conflicts": [], "limitations": ["RAG v2 corpus manifest not available."]}
            retriever_root = PROJECT_ROOT if corpus_manifest_path is None else resolved_manifest.parent
            active_retriever = ContextAwareHybridRetriever(
                corpus_manifest_path=resolved_manifest,
                cards_dir=resolved_cards if resolved_cards.exists() else None,
                repository_root=retriever_root,
            )
        context = RetrievalContext(
            intent="AI_PLAN_GENERATION",
            target_distance=target_distance,
            recovery_risk_flags=list(recovery_risk_flags or ())[:6],
            preferred_training_systems=[
                s for s in (preferred_training_systems or ())
                if s and len(s) <= 40
            ][:5],
        )
        categories = (
            [KnowledgeCategory.RECOVERY, KnowledgeCategory.INJURY_PREVENTION, KnowledgeCategory.LOAD_MANAGEMENT]
            if recovery_risk_flags
            else []
        )
        output = active_retriever.retrieve(
            KnowledgeRetrievalRequest(query=query, top_k=min(max(top_k, 1), 6), categories=categories),
            retrieval_context=context,
            include_cards=True,
        )
        applicability = assess_knowledge_applicability(
            cards=output.knowledge_cards,
            results=output.response.results,
            context=context,
        )
        conflicts = detect_knowledge_conflicts(
            cards=output.knowledge_cards,
            linked_conflict_cards=output.linked_conflict_cards,
            query=query,
        )
        references = [
            {
                "document_id": item.document_id,
                "title": item.title,
                "section": item.section,
                "source_id": item.source_id,
                "source_title": item.source_title,
                "knowledge_version": item.knowledge_version,
                "evidence_level": item.evidence_level.value,
                "excerpt": item.excerpt[:320],
                "limitations": list(item.limitations[:4]),
            }
            for item in output.response.results
        ]
        cards = [
            {
                "card_id": card.card_id,
                "title": card.title,
                "claim": card.claim,
                "source_id": card.source_id,
                "evidence_strength": card.evidence_strength.value,
                "training_system": card.training_system,
            }
            for card in output.knowledge_cards[:5]
        ]
        return {
            "status": "USED" if references else "EMPTY",
            "strategy": output.strategy,
            "query": query,
            "references": references,
            "knowledge_cards": cards,
            "applicability": applicability.model_dump(mode="json"),
            "conflicts": [c.model_dump(mode="json") for c in conflicts],
            "limitations": list(output.limitations[:6]),
        }
    except Exception as exc:
        logger.warning("AI plan knowledge retrieval degraded (%s)", type(exc).__name__)
        return {
            "status": "UNAVAILABLE",
            "query": query,
            "references": [],
            "knowledge_cards": [],
            "applicability": None,
            "conflicts": [],
            "limitations": ["Knowledge retrieval degraded gracefully; plan constraints remain authoritative."],
        }
