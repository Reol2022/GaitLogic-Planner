"""Structured Training Knowledge Cards schema, loader, validator, and registry.

Knowledge Cards sit on top of canonical raw document chunks — they NEVER replace
raw document retrieval, and unreviewed candidates are strictly excluded from
verified runtime retrieval.
"""

from __future__ import annotations

from collections import Counter
from datetime import date
from enum import Enum
from pathlib import Path
from typing import Collection, Iterable

from pydantic import Field, ValidationError, field_validator, model_validator
import yaml

from server.knowledge_retrieval.admission import is_source_admitted
from server.knowledge_retrieval.enums import KnowledgeCategory
from server.knowledge_retrieval.errors import KnowledgeLoadError, KnowledgeValidationError
from server.knowledge_retrieval.paths import ensure_within_root
from server.knowledge_retrieval.sanitizer import scan_prompt_injection
from server.knowledge_retrieval.schemas import ID_PATTERN, StrictModel
from server.schemas.runner_state import TrainingPhaseState


class KnowledgeType(str, Enum):
    PHYSIOLOGICAL_MECHANISM = "PHYSIOLOGICAL_MECHANISM"
    EXPERIMENTAL_FINDING = "EXPERIMENTAL_FINDING"
    SYSTEMATIC_REVIEW_META = "SYSTEMATIC_REVIEW_META"
    INSTITUTIONAL_CONSENSUS = "INSTITUTIONAL_CONSENSUS"
    COACHING_PHILOSOPHY = "COACHING_PHILOSOPHY"
    TRAINING_CASE = "TRAINING_CASE"
    PRACTICAL_EXPERIENCE = "PRACTICAL_EXPERIENCE"
    EXECUTABLE_FORMULA = "EXECUTABLE_FORMULA"
    RISK_WARNING = "RISK_WARNING"


class EvidenceStrengthLevel(str, Enum):
    HIGH = "HIGH"
    MODERATE = "MODERATE"
    LOW = "LOW"
    VERY_LOW = "VERY_LOW"
    NOT_APPLICABLE = "NOT_APPLICABLE"


class StudyQualityLevel(str, Enum):
    META_ANALYSIS_OR_GUIDELINE = "META_ANALYSIS_OR_GUIDELINE"
    RCT_OR_CONTROLLED = "RCT_OR_CONTROLLED"
    COHORT_OR_OBSERVATIONAL = "COHORT_OR_OBSERVATIONAL"
    EXPERT_CONSENSUS_OR_REVIEW = "EXPERT_CONSENSUS_OR_REVIEW"
    COACHING_TEXT_OR_PRACTICE = "COACHING_TEXT_OR_PRACTICE"
    INTERNAL_SYNTHESIS = "INTERNAL_SYNTHESIS"


class SourceAuthenticityLevel(str, Enum):
    PEER_REVIEWED_DOI_VERIFIED = "PEER_REVIEWED_DOI_VERIFIED"
    OFFICIAL_INSTITUTION_VERIFIED = "OFFICIAL_INSTITUTION_VERIFIED"
    PUBLISHER_METADATA_VERIFIED = "PUBLISHER_METADATA_VERIFIED"
    SECONDARY_SUMMARY_REVIEWED = "SECONDARY_SUMMARY_REVIEWED"
    UNVERIFIED = "UNVERIFIED"


class IndividualApplicabilityLevel(str, Enum):
    BROAD_WITH_CAVEATS = "BROAD_WITH_CAVEATS"
    CONTEXT_DEPENDENT = "CONTEXT_DEPENDENT"
    HIGHLY_INDIVIDUALIZED = "HIGHLY_INDIVIDUALIZED"
    POPULATION_SPECIFIC = "POPULATION_SPECIFIC"


class CardReviewStatus(str, Enum):
    VERIFIED = "VERIFIED"
    SECONDARY_REFERENCE = "SECONDARY_REFERENCE"
    CANDIDATE_UNREVIEWED = "CANDIDATE_UNREVIEWED"
    DISPUTED = "DISPUTED"
    REVOKED = "REVOKED"


class CardVerificationStage(str, Enum):
    """Distinguishes automated checks from human sports-science expert review."""

    AUTO_STRUCTURAL_ONLY = "AUTO_STRUCTURAL_ONLY"
    AUTO_PRIMARY_SOURCE_MATCHED = "AUTO_PRIMARY_SOURCE_MATCHED"
    SECONDARY_SUMMARY_ONLY = "SECONDARY_SUMMARY_ONLY"
    HUMAN_EXPERT_REVIEWED = "HUMAN_EXPERT_REVIEWED"


class TrainingKnowledgeCard(StrictModel):
    card_id: str
    title: str = Field(min_length=2, max_length=200)
    claim: str = Field(min_length=8, max_length=1200)
    source_id: str
    source_version: str = Field(min_length=1, max_length=80)
    evidence_document_id: str
    evidence_section: str = Field(min_length=1, max_length=160)
    # Audited concise evidence summary anchored to (evidence_document_id, evidence_section);
    # never claims verbatim reproduction of restricted third-party text.
    evidence_excerpt: str = Field(min_length=8, max_length=800)
    knowledge_category: KnowledgeCategory
    knowledge_type: KnowledgeType
    training_system: str = Field(min_length=2, max_length=80)
    # Separate epistemic dimensions — NEVER collapsed into one scalar score.
    evidence_strength: EvidenceStrengthLevel
    study_quality: StudyQualityLevel
    source_authenticity: SourceAuthenticityLevel
    individual_applicability: IndividualApplicabilityLevel
    target_populations: list[str] = Field(default_factory=list, max_length=12)
    target_distances: list[str] = Field(default_factory=list, max_length=12)
    applicable_phases: list[TrainingPhaseState] = Field(default_factory=list)
    applicable_conditions: list[str] = Field(default_factory=list, max_length=12)
    contraindications: list[str] = Field(default_factory=list, max_length=12)
    measurement_method: str | None = Field(default=None, max_length=200)
    units_and_definitions: str | None = Field(default=None, max_length=260)
    known_limitations: list[str] = Field(default_factory=list, max_length=12)
    related_card_ids: list[str] = Field(default_factory=list, max_length=16)
    conflicting_card_ids: list[str] = Field(default_factory=list, max_length=16)
    conflict_topic: str | None = Field(default=None, max_length=80)
    review_status: CardReviewStatus = CardReviewStatus.VERIFIED
    verification_stage: CardVerificationStage = CardVerificationStage.AUTO_STRUCTURAL_ONLY
    human_expert_reviewed: bool = False
    reviewed_at: date | None = None
    allow_deterministic_rule: bool = False
    language: str = "zh-CN"
    tags: list[str] = Field(default_factory=list, max_length=20)
    error_pattern_guard: str | None = Field(default=None, max_length=80)

    @field_validator("card_id", "source_id", "evidence_document_id")
    @classmethod
    def validate_ids(cls, value: str) -> str:
        if not ID_PATTERN.fullmatch(value):
            raise ValueError("card IDs must use lowercase kebab-case.")
        return value

    @field_validator("tags")
    @classmethod
    def validate_tags(cls, values: list[str]) -> list[str]:
        normalized: list[str] = []
        for raw in values:
            tag = raw.strip().lower()
            if not ID_PATTERN.fullmatch(tag):
                raise ValueError("card tags must use lowercase kebab-case.")
            if tag not in normalized:
                normalized.append(tag)
        return normalized

    @model_validator(mode="after")
    def validate_formula_rule_boundary(self) -> TrainingKnowledgeCard:
        if self.allow_deterministic_rule and (
            self.review_status != CardReviewStatus.VERIFIED
            or self.verification_stage
            not in {
                CardVerificationStage.AUTO_PRIMARY_SOURCE_MATCHED,
                CardVerificationStage.HUMAN_EXPERT_REVIEWED,
            }
        ):
            raise ValueError(
                "Only VERIFIED primary-source or human-reviewed cards may be marked allow_deterministic_rule."
            )
        if self.human_expert_reviewed != (
            self.verification_stage == CardVerificationStage.HUMAN_EXPERT_REVIEWED
        ):
            raise ValueError(
                "human_expert_reviewed must match verification_stage == HUMAN_EXPERT_REVIEWED."
            )
        return self


def load_knowledge_cards(
    cards_dir: Path = Path("knowledge/cards"),
    *,
    repository_root: Path | None = None,
) -> list[TrainingKnowledgeCard]:
    """Load all YAML Training Knowledge Card files from a safe directory."""
    root = (repository_root or Path.cwd()).resolve()
    resolved_dir = cards_dir.resolve() if cards_dir.is_absolute() else (root / cards_dir).resolve()
    ensure_within_root(resolved_dir, root)
    if not resolved_dir.exists():
        return []
    cards: list[TrainingKnowledgeCard] = []
    seen: set[str] = set()
    for path in sorted(resolved_dir.glob("*.yaml")):
        ensure_within_root(path, resolved_dir)
        try:
            payload = yaml.safe_load(path.read_text(encoding="utf-8"))
        except (OSError, yaml.YAMLError) as exc:
            raise KnowledgeLoadError(f"cards/{path.name}: invalid YAML.") from exc
        if not isinstance(payload, dict) or not isinstance(payload.get("cards"), list):
            raise KnowledgeLoadError(f"cards/{path.name}: expected object with cards list.")
        for idx, raw in enumerate(payload["cards"]):
            try:
                card = TrainingKnowledgeCard.model_validate(raw)
            except ValidationError as exc:
                raise KnowledgeLoadError(
                    f"cards/{path.name}: card[{idx}] invalid: {exc}"
                ) from exc
            if card.card_id in seen:
                raise KnowledgeLoadError(f"Duplicate knowledge card_id: {card.card_id}.")
            seen.add(card.card_id)
            text_blob = " ".join(
                filter(
                    None,
                    [
                        card.title,
                        card.claim,
                        card.evidence_excerpt,
                        *card.known_limitations,
                        *card.applicable_conditions,
                        *card.contraindications,
                    ],
                )
            )
            hits = scan_prompt_injection(text_blob)
            if hits:
                raise KnowledgeLoadError(
                    f"cards/{path.name}: {card.card_id} blocked unsafe content ({', '.join(hits)})."
                )
            cards.append(card)
    return sorted(cards, key=lambda item: item.card_id)


def validate_knowledge_cards(
    cards: Iterable[TrainingKnowledgeCard],
    *,
    sources_by_id: dict[str, object],
    document_ids: set[str],
    documents_by_id: dict[str, object] | None = None,
    require_bidirectional_conflicts: bool = True,
) -> None:
    """Validate provenance, evidence links, permissions, and conflict symmetry."""
    card_list = list(cards)
    card_map = {card.card_id: card for card in card_list}
    dupes = [cid for cid, count in Counter(card.card_id for card in card_list).items() if count > 1]
    if dupes:
        raise KnowledgeValidationError(f"Duplicate card IDs: {dupes}")
    for card in card_list:
        source = sources_by_id.get(card.source_id)
        if source is None:
            raise KnowledgeValidationError(
                f"card {card.card_id}: missing source_id '{card.source_id}'."
            )
        if card.evidence_document_id not in document_ids:
            raise KnowledgeValidationError(
                f"card {card.card_id}: missing evidence_document_id '{card.evidence_document_id}'."
            )
        if card.review_status in {CardReviewStatus.VERIFIED, CardReviewStatus.SECONDARY_REFERENCE}:
            if not is_source_admitted(source):
                raise KnowledgeValidationError(
                    f"card {card.card_id}: {card.review_status.value} card cannot reference blocked/unverified/revoked source '{card.source_id}'."
                )
            if documents_by_id is not None:
                doc = documents_by_id.get(card.evidence_document_id)
                if doc is None:
                    raise KnowledgeValidationError(
                        f"card {card.card_id}: missing backing document '{card.evidence_document_id}'."
                    )
                doc_source_id = getattr(doc, "source_id", None) or getattr(
                    getattr(doc, "metadata", None), "source_id", None
                )
                doc_source = sources_by_id.get(doc_source_id) if doc_source_id else None
                if doc_source is None or not is_source_admitted(doc_source):
                    raise KnowledgeValidationError(
                        f"card {card.card_id}: backing document '{card.evidence_document_id}' references blocked/unverified/revoked source '{doc_source_id}'."
                    )
        for related in card.related_card_ids:
            if related not in card_map:
                raise KnowledgeValidationError(
                    f"card {card.card_id}: missing related_card_id '{related}'."
                )
        for conflict in card.conflicting_card_ids:
            if conflict not in card_map:
                raise KnowledgeValidationError(
                    f"card {card.card_id}: missing conflicting_card_id '{conflict}'."
                )
            if require_bidirectional_conflicts and card.card_id not in card_map[conflict].conflicting_card_ids:
                raise KnowledgeValidationError(
                    f"card {card.card_id}: conflict link to '{conflict}' is not bidirectional."
                )


class KnowledgeCardRegistry:
    """In-memory indexed registry over audited Training Knowledge Cards."""

    def __init__(self, cards: Iterable[TrainingKnowledgeCard]) -> None:
        self._cards: dict[str, TrainingKnowledgeCard] = {
            card.card_id: card for card in cards
        }

    @classmethod
    def from_directory(
        cls,
        cards_dir: Path = Path("knowledge/cards"),
        *,
        repository_root: Path | None = None,
    ) -> KnowledgeCardRegistry:
        return cls(load_knowledge_cards(cards_dir, repository_root=repository_root))

    def all_cards(self) -> list[TrainingKnowledgeCard]:
        return sorted(self._cards.values(), key=lambda item: item.card_id)

    def get(self, card_id: str) -> TrainingKnowledgeCard | None:
        return self._cards.get(card_id)

    def verified_cards(
        self,
        *,
        revoked_source_ids: Collection[str] | None = None,
        revoked_document_ids: Collection[str] | None = None,
        sources_by_id: dict[str, object] | None = None,
        documents_by_id: dict[str, object] | None = None,
        admitted_document_ids: Collection[str] | None = None,
        require_public_redistribution: bool = False,
        include_secondary_references: bool = False,
    ) -> list[TrainingKnowledgeCard]:
        revoked_sources = set(revoked_source_ids or ())
        revoked_docs = set(revoked_document_ids or ())
        admitted_docs = set(admitted_document_ids) if admitted_document_ids is not None else None
        allowed_statuses = {CardReviewStatus.VERIFIED}
        if include_secondary_references:
            allowed_statuses.add(CardReviewStatus.SECONDARY_REFERENCE)
        result: list[TrainingKnowledgeCard] = []
        for card in self.all_cards():
            if card.review_status not in allowed_statuses:
                continue
            if card.source_id in revoked_sources or card.evidence_document_id in revoked_docs:
                continue
            if admitted_docs is not None and card.evidence_document_id not in admitted_docs:
                continue
            if sources_by_id is not None:
                source = sources_by_id.get(card.source_id)
                if source is None or not is_source_admitted(
                    source,
                    revoked_source_ids=revoked_sources,
                    require_public_redistribution=require_public_redistribution,
                ):
                    continue
            if documents_by_id is not None:
                doc = documents_by_id.get(card.evidence_document_id)
                if doc is None:
                    continue
                doc_source_id = getattr(doc, "source_id", None) or getattr(
                    getattr(doc, "metadata", None), "source_id", None
                )
                if doc_source_id:
                    if doc_source_id in revoked_sources:
                        continue
                    if sources_by_id is not None:
                        doc_source = sources_by_id.get(doc_source_id)
                        if doc_source is None or not is_source_admitted(
                            doc_source,
                            revoked_source_ids=revoked_sources,
                            require_public_redistribution=require_public_redistribution,
                        ):
                            continue
            result.append(card)
        return result

    def linked_conflicts(
        self,
        cards: Iterable[TrainingKnowledgeCard],
        *,
        revoked_source_ids: Collection[str] | None = None,
        revoked_document_ids: Collection[str] | None = None,
        sources_by_id: dict[str, object] | None = None,
        documents_by_id: dict[str, object] | None = None,
        admitted_document_ids: Collection[str] | None = None,
        require_public_redistribution: bool = False,
        include_secondary_references: bool = False,
    ) -> list[TrainingKnowledgeCard]:
        """Return verified counter-evidence cards linked to the given cards."""
        verified_map = {
            c.card_id: c
            for c in self.verified_cards(
                revoked_source_ids=revoked_source_ids,
                revoked_document_ids=revoked_document_ids,
                sources_by_id=sources_by_id,
                documents_by_id=documents_by_id,
                admitted_document_ids=admitted_document_ids,
                require_public_redistribution=require_public_redistribution,
                include_secondary_references=include_secondary_references,
            )
        }
        present = {c.card_id for c in cards}
        extras: list[TrainingKnowledgeCard] = []
        seen: set[str] = set()
        for card in cards:
            for cid in card.conflicting_card_ids:
                if cid in present or cid in seen:
                    continue
                target = verified_map.get(cid)
                if target is not None:
                    extras.append(target)
                    seen.add(cid)
        return extras

    def by_document_ids(
        self,
        document_ids: Collection[str],
        *,
        revoked_source_ids: Collection[str] | None = None,
        revoked_document_ids: Collection[str] | None = None,
        sources_by_id: dict[str, object] | None = None,
        documents_by_id: dict[str, object] | None = None,
        admitted_document_ids: Collection[str] | None = None,
        require_public_redistribution: bool = False,
        include_secondary_references: bool = False,
    ) -> list[TrainingKnowledgeCard]:
        doc_set = set(document_ids)
        return [
            card
            for card in self.verified_cards(
                revoked_source_ids=revoked_source_ids,
                revoked_document_ids=revoked_document_ids,
                sources_by_id=sources_by_id,
                documents_by_id=documents_by_id,
                admitted_document_ids=admitted_document_ids,
                require_public_redistribution=require_public_redistribution,
                include_secondary_references=include_secondary_references,
            )
            if card.evidence_document_id in doc_set
        ]
