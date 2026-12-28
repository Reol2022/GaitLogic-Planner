from __future__ import annotations

from pathlib import Path

import pytest

from server.knowledge_retrieval.cards import (
    CardReviewStatus,
    KnowledgeCardRegistry,
    load_knowledge_cards,
    validate_knowledge_cards,
)
from server.knowledge_retrieval.errors import KnowledgeValidationError
from server.knowledge_retrieval.manifest import load_manifest


def test_repository_knowledge_cards_valid_and_meet_scale() -> None:
    manifest = load_manifest(Path("knowledge/manifests/corpus-v2.json"))
    cards = load_knowledge_cards(Path("knowledge/cards"))
    assert len(cards) == 118
    validate_knowledge_cards(
        cards,
        sources_by_id={s.source_id: s for s in manifest.sources},
        document_ids={d.document_id for d in manifest.documents},
        documents_by_id={d.document_id: d for d in manifest.documents},
        require_bidirectional_conflicts=True,
    )
    # No automated check may impersonate human sports-science expert review.
    assert all(c.human_expert_reviewed is False for c in cards)
    verified = [c for c in cards if c.review_status == CardReviewStatus.VERIFIED]
    secondary = [c for c in cards if c.review_status == CardReviewStatus.SECONDARY_REFERENCE]
    candidate = [c for c in cards if c.review_status == CardReviewStatus.CANDIDATE_UNREVIEWED]
    assert len(verified) == 63
    assert len(secondary) == 50
    assert len(candidate) == 5
    # Only the 2 peer-reviewed Foster 2001 formulas remain marked allow_deterministic_rule=True.
    assert sorted(c.card_id for c in cards if c.allow_deterministic_rule) == [
        "load-monotony-strain",
        "load-srpe-formula",
    ]
    # Downgraded coaching-book/pending cards are excluded from verified runtime registry.
    registry = KnowledgeCardRegistry(cards)
    runtime_ids = {c.card_id for c in registry.verified_cards()}
    for cid in (
        "phys-tinman-cv-practice",
        "sys-hansons-cumulative-fatigue",
        "sys-traditional-32km-long-run",
        "sys-marathon-long-run-tradeoff",
        "sys-adaptive-hudson-magness",
    ):
        assert cid not in runtime_ids
    assert all(c.review_status == CardReviewStatus.VERIFIED for c in registry.verified_cards())
    assert len(registry.verified_cards(include_secondary_references=True)) == 113

    categories = {c.knowledge_category.value for c in cards}
    assert len(categories) >= 10
    conflict_topics = {c.conflict_topic for c in cards if c.conflict_topic}
    assert {
        "polarized_vs_pyramidal",
        "hansons_vs_traditional_long_run",
        "canova_specific_vs_aerobic_base",
        "intensity_signals_pace_hr_lactate_rpe",
        "fixed_load_rules_vs_individual_response",
        "hrv_rhr_vs_subjective_recovery",
    }.issubset(conflict_topics)


def test_unreviewed_and_revoked_cards_excluded_from_verified_registry() -> None:
    base = next(c for c in load_knowledge_cards(Path("knowledge/cards")) if c.review_status == CardReviewStatus.VERIFIED)
    candidate = base.model_copy(
        update={
            "card_id": "candidate-card-unreviewed",
            "review_status": CardReviewStatus.CANDIDATE_UNREVIEWED,
            "allow_deterministic_rule": False,
        }
    )
    revoked = base.model_copy(
        update={
            "card_id": "revoked-card-item",
            "review_status": CardReviewStatus.REVOKED,
            "allow_deterministic_rule": False,
        }
    )
    registry = KnowledgeCardRegistry([base, candidate, revoked])
    verified_ids = {c.card_id for c in registry.verified_cards()}
    assert base.card_id in verified_ids
    assert "candidate-card-unreviewed" not in verified_ids
    assert "revoked-card-item" not in verified_ids


def test_verified_card_cannot_reference_metadata_only_source() -> None:
    manifest = load_manifest(Path("knowledge/manifests/corpus-v2.json"))
    base = next(c for c in load_knowledge_cards(Path("knowledge/cards")) if c.review_status == CardReviewStatus.VERIFIED)
    bad = base.model_copy(update={"source_id": "hansons-marathon-method-meta"})
    with pytest.raises(KnowledgeValidationError, match="blocked/unverified/revoked"):
        validate_knowledge_cards(
            [bad],
            sources_by_id={s.source_id: s for s in manifest.sources},
            document_ids={d.document_id for d in manifest.documents},
        )


def test_verified_cards_fail_closed_and_block_revoked_backing_document_source() -> None:
    manifest = load_manifest(Path("knowledge/manifests/corpus-v2.json"))
    sources = {s.source_id: s for s in manifest.sources}
    docs = {d.document_id: d for d in manifest.documents}
    all_cards = load_knowledge_cards(Path("knowledge/cards"))
    multi_source_card = next(
        c for c in all_cards if c.source_id != docs[c.evidence_document_id].source_id
    )
    backing_doc_source = docs[multi_source_card.evidence_document_id].source_id
    registry = KnowledgeCardRegistry(all_cards)

    # Empty sources_by_id must fail closed (never admit unknown source_id).
    assert registry.verified_cards(sources_by_id={}) == []

    # Revoking the backing document's primary source blocks the card and linked conflicts.
    filtered = registry.verified_cards(
        revoked_source_ids={backing_doc_source},
        sources_by_id=sources,
        documents_by_id=docs,
    )
    assert all(c.card_id != multi_source_card.card_id for c in filtered)

    linked = registry.linked_conflicts(
        all_cards,
        revoked_source_ids={backing_doc_source},
        sources_by_id=sources,
        documents_by_id=docs,
    )
    assert all(c.card_id != multi_source_card.card_id for c in linked)
    assert all(docs[c.evidence_document_id].source_id != backing_doc_source for c in linked)

    # validate_knowledge_cards rejects a VERIFIED card whose backing doc source is blocked.
    bad_doc = docs[multi_source_card.evidence_document_id].model_copy(
        update={"source_id": "hansons-marathon-method-meta"}
    )
    with pytest.raises(KnowledgeValidationError, match="backing document"):
        validate_knowledge_cards(
            [multi_source_card],
            sources_by_id=sources,
            document_ids=set(docs.keys()),
            documents_by_id={**docs, multi_source_card.evidence_document_id: bad_doc},
        )
