"""Context-aware hybrid retrieval combining enhanced BM25, optional Dense, RRF, and Knowledge Cards.

Design rules:
- Hard filters: revoked, superseded, expired, unauthorized, or unverified content is ALWAYS blocked.
- Soft ranking: training phase, distance, system preferences, and safety context gently re-rank
  candidates WITHOUT hiding counter-evidence or conflict-linked cards.
- Missing context fields remain None — never coerced to 0.
- Pure knowledge queries work cleanly with retrieval_context=None.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import date
import logging
from pathlib import Path
from typing import Collection

from pydantic import Field

from server.knowledge_retrieval.admission import (
    admitted_chunks,
    is_document_admitted,
    is_source_admitted,
)
from server.knowledge_retrieval.cards import (
    KnowledgeCardRegistry,
    TrainingKnowledgeCard,
)
from server.knowledge_retrieval.hybrid.fusion import ReciprocalRankFusion
from server.knowledge_retrieval.manifest import load_manifest
from server.knowledge_retrieval.retrieval_schemas import (
    MAX_EXCERPT_CHARS,
    KnowledgeRetrievalRequest,
    KnowledgeRetrievalResponse,
    KnowledgeRetrievalResult,
)
from server.knowledge_retrieval.schemas import CorpusManifest, StrictModel
from server.knowledge_retrieval.sparse.bm25 import (
    ANALYZER_VERSION_V2,
    BM25Analyzer,
    BM25Index,
    Bm25Document,
    build_weighted_field_terms,
    expand_bilingual_query,
)
from server.schemas.runner_state import TrainingPhaseState

logger = logging.getLogger(__name__)


class RetrievalContext(StrictModel):
    """Non-PII runner/session context for soft applicability ranking."""

    intent: str | None = Field(default=None, max_length=64)
    target_distance: str | None = Field(default=None, max_length=40)
    training_phase: TrainingPhaseState | None = None
    recent_weekly_km: float | None = Field(default=None, ge=0.0, le=500.0)
    verified_pb_level: str | None = Field(default=None, max_length=40)
    training_history_summary: str | None = Field(default=None, max_length=120)
    available_time_level: str | None = Field(default=None, max_length=40)
    recovery_risk_flags: list[str] = Field(default_factory=list, max_length=12)
    preferred_training_systems: list[str] = Field(default_factory=list, max_length=8)
    as_of_date: date | None = None
    revoked_source_ids: list[str] = Field(default_factory=list, max_length=100)
    revoked_document_ids: list[str] = Field(default_factory=list, max_length=200)
    require_public_redistribution: bool = False


@dataclass(frozen=True)
class ContextRetrievalOutput:
    response: KnowledgeRetrievalResponse
    knowledge_cards: list[TrainingKnowledgeCard] = field(default_factory=list)
    linked_conflict_cards: list[TrainingKnowledgeCard] = field(default_factory=list)
    strategy: str = "context-hybrid-v2"
    analyzer_version: str = ANALYZER_VERSION_V2
    limitations: list[str] = field(default_factory=list)


def _normalize_distance(value: str | None) -> str | None:
    if not value:
        return None
    raw = value.strip().lower().replace(" ", "_").replace("-", "_")
    mapping = {
        "800": "800m",
        "800m": "800m",
        "1500": "1500m",
        "1500m": "1500m",
        "3000": "3000m",
        "3k": "3000m",
        "5000": "5k",
        "5k": "5k",
        "10000": "10k",
        "10k": "10k",
        "half": "half_marathon",
        "half_marathon": "half_marathon",
        "hm": "half_marathon",
        "半马": "half_marathon",
        "marathon": "marathon",
        "full": "marathon",
        "fm": "marathon",
        "全马": "marathon",
    }
    return mapping.get(raw, raw)


def _card_match_score(
    card: TrainingKnowledgeCard,
    query_tokens: set[str],
    context: RetrievalContext | None,
    top_doc_ids: set[str] | None = None,
) -> float:
    text = f"{card.title} {card.claim} {card.training_system} {' '.join(card.tags)} {card.conflict_topic or ''}"
    all_card_tokens = set(BM25Analyzer.tokenize(text))
    meaningful_query = {t for t in query_tokens if len(t) >= 2} or query_tokens
    meaningful_card = {t for t in all_card_tokens if len(t) >= 2} or all_card_tokens
    if not meaningful_query or not meaningful_card:
        return 0.0
    overlap = len(meaningful_query & meaningful_card)
    doc_hit = bool(top_doc_ids and card.evidence_document_id in top_doc_ids)
    if overlap == 0 and not doc_hit:
        return 0.0
    score = overlap / max(len(meaningful_query), 1)
    if doc_hit:
        score += 0.25
    if card.conflict_topic and (overlap >= 1 or doc_hit):
        score += 0.12
    if card.error_pattern_guard and overlap >= 2:
        score += 0.05
    if context is not None:
        dist = _normalize_distance(context.target_distance)
        if dist and dist in card.target_distances:
            score += 0.08
        if context.training_phase and context.training_phase in card.applicable_phases:
            score += 0.06
        if context.preferred_training_systems:
            prefs = {s.strip().lower() for s in context.preferred_training_systems}
            if card.training_system.lower() in prefs:
                score += 0.14
        if context.recovery_risk_flags and card.knowledge_category.value in {
            "RECOVERY",
            "INJURY_PREVENTION",
            "LOAD_MANAGEMENT",
        }:
            score += 0.12
    return score


def _query_term_coverage(query: str, text: str) -> float:
    q_tokens = {t for t in BM25Analyzer.tokenize(query) if len(t) >= 2}
    if not q_tokens:
        return 1.0
    d_tokens = {t for t in BM25Analyzer.tokenize(text) if len(t) >= 2}
    return len(q_tokens & d_tokens) / len(q_tokens)


class ContextAwareHybridRetriever:
    """Unified RAG 2.0 retriever: hard governance filters + bilingual BM25 v2 + optional Dense + RRF + Cards."""

    def __init__(
        self,
        *,
        corpus_manifest_path: Path = Path("knowledge/manifests/corpus-v2.json"),
        cards_dir: Path | None = Path("knowledge/cards"),
        repository_root: Path | None = None,
        dense_retriever=None,
        dense_weight: float = 1.0,
        bm25_weight: float = 1.2,
        rrf_k: int = 60,
        candidate_depth: int = 12,
    ) -> None:
        self.repository_root = (repository_root or Path.cwd()).resolve()
        self.corpus_manifest_path = (
            corpus_manifest_path
            if corpus_manifest_path.is_absolute()
            else self.repository_root / corpus_manifest_path
        )
        self.cards_dir = (
            None
            if cards_dir is None
            else (cards_dir if cards_dir.is_absolute() else self.repository_root / cards_dir)
        )
        self.dense_retriever = dense_retriever
        self.fusion = ReciprocalRankFusion(
            rank_constant=rrf_k,
            dense_weight=dense_weight,
            bm25_weight=bm25_weight,
        )
        self.candidate_depth = max(4, candidate_depth)
        self._corpus_cache_key: tuple[int, int] | None = None
        self._corpus: CorpusManifest | None = None
        self._bm25_index: BM25Index | None = None
        self._card_registry: KnowledgeCardRegistry | None = None

    def _load_corpus_and_index(self) -> tuple[CorpusManifest, BM25Index]:
        stat = self.corpus_manifest_path.stat()
        key = (stat.st_mtime_ns, stat.st_size)
        if self._corpus is not None and self._bm25_index is not None and self._corpus_cache_key == key:
            return self._corpus, self._bm25_index
        corpus = load_manifest(self.corpus_manifest_path)
        bm25_docs: list[Bm25Document] = []
        for chunk in corpus.chunks:
            weighted_tf = build_weighted_field_terms(
                content=chunk.content,
                title=chunk.title,
                section=chunk.section,
                tags=tuple(chunk.tags),
            )
            bm25_docs.append(
                Bm25Document(
                    chunk_id=chunk.chunk_id,
                    document_id=chunk.document_id,
                    content_sha256=chunk.content_sha256,
                    category=chunk.category.value,
                    tags=tuple(sorted(chunk.tags)),
                    language=chunk.metadata.language,
                    term_frequencies=weighted_tf,
                    document_length=sum(weighted_tf.values()),
                )
            )
        self._corpus = corpus
        self._bm25_index = BM25Index(bm25_docs)
        self._corpus_cache_key = key
        return corpus, self._bm25_index

    def _load_cards(self) -> KnowledgeCardRegistry:
        if self._card_registry is not None:
            return self._card_registry
        if self.cards_dir is None or not self.cards_dir.exists():
            self._card_registry = KnowledgeCardRegistry([])
        else:
            self._card_registry = KnowledgeCardRegistry.from_directory(
                self.cards_dir,
                repository_root=self.repository_root,
            )
        return self._card_registry

    def _soft_boost(
        self,
        chunk,
        document,
        context: RetrievalContext | None,
        matched_doc_ids: set[str],
    ) -> float:
        if context is None:
            return 0.0
        boost = 0.0
        if context.training_phase and context.training_phase in chunk.metadata.applicable_phases:
            boost += 0.0025
        dist = _normalize_distance(context.target_distance)
        if dist:
            dist_tags = {dist, dist.replace("_", "-")}
            if dist_tags & set(chunk.tags) or dist in chunk.document_id:
                boost += 0.0030
        if context.preferred_training_systems:
            prefs = {s.strip().lower() for s in context.preferred_training_systems}
            if prefs & {t.lower() for t in chunk.tags}:
                boost += 0.0035
        if context.recovery_risk_flags and chunk.category.value in {
            "RECOVERY",
            "INJURY_PREVENTION",
            "LOAD_MANAGEMENT",
        }:
            boost += 0.0040
        if chunk.document_id in matched_doc_ids:
            boost += 0.0015
        return boost

    def retrieve(
        self,
        request: KnowledgeRetrievalRequest,
        *,
        retrieval_context: RetrievalContext | None = None,
        include_cards: bool = True,
        include_secondary_card_references: bool = False,
        min_bm25_score: float = 0.0,
        min_query_coverage: float = 0.0,
    ) -> ContextRetrievalOutput:
        corpus, bm25_index = self._load_corpus_and_index()
        as_of = retrieval_context.as_of_date if retrieval_context else None
        revoked_sources: Collection[str] = retrieval_context.revoked_source_ids if retrieval_context else ()
        revoked_docs: Collection[str] = retrieval_context.revoked_document_ids if retrieval_context else ()
        require_public = retrieval_context.require_public_redistribution if retrieval_context else False

        admitted = admitted_chunks(
            corpus,
            request,
            as_of_date=as_of,
            revoked_source_ids=revoked_sources,
            revoked_document_ids=revoked_docs,
            require_public_redistribution=require_public,
        )
        documents = {item.document_id: item for item in corpus.documents}
        sources = {item.source_id: item for item in corpus.sources}
        admitted_docs = {
            doc_id: doc
            for doc_id, doc in documents.items()
            if is_document_admitted(
                doc,
                as_of_date=as_of,
                revoked_document_ids=revoked_docs,
            )
            and doc.source_id in sources
            and is_source_admitted(
                sources[doc.source_id],
                revoked_source_ids=revoked_sources,
                require_public_redistribution=require_public,
            )
        }
        limitations: list[str] = []

        expanded_query = expand_bilingual_query(request.query)
        raw_bm25_hits = bm25_index.search(
            expanded_query,
            top_k=max(request.top_k * 3, self.candidate_depth * 2),
            categories={item.value for item in request.categories} if request.categories else None,
            tags=set(request.tags) if request.tags else None,
            language=None,  # Allow bilingual EN<->ZH cross-language evidence retrieval.
        )
        bm25_filtered = [
            (doc.chunk_id, score)
            for doc, score in raw_bm25_hits
            if doc.chunk_id in admitted and score >= min_bm25_score
            and (
                min_query_coverage <= 0.0
                or _query_term_coverage(
                    request.query,
                    f"{admitted[doc.chunk_id].title} {admitted[doc.chunk_id].section} {' '.join(admitted[doc.chunk_id].tags)} {admitted[doc.chunk_id].content}",
                ) >= min_query_coverage
            )
        ]
        # Prefer requested language first when scores tie or are close, without dropping valid cross-lingual hits.
        bm25_ids = [cid for cid, _ in bm25_filtered[: self.candidate_depth]]

        dense_ids: list[str] = []
        if self.dense_retriever is not None:
            try:
                dense_resp = self.dense_retriever.retrieve(
                    request.model_copy(
                        update={"top_k": min(10, max(request.top_k, self.candidate_depth)), "language": None}
                    )
                )
                dense_ids = [item.chunk_id for item in dense_resp.results if item.chunk_id in admitted]
            except Exception as exc:
                logger.warning("Dense retrieval degraded to BM25 v2 (%s)", type(exc).__name__)
                limitations.append("Dense retrieval unavailable; fell back to bilingual BM25 v2.")

        fused = self.fusion.fuse(
            dense_chunk_ids=dense_ids,
            bm25_chunk_ids=bm25_ids,
            top_k=max(request.top_k * 2, self.candidate_depth),
        )
        fused_scores: dict[str, float] = {item.chunk_id: item.fusion_score for item in fused}
        bm25_score_map = dict(bm25_filtered)
        top_doc_ids = {
            admitted[item.chunk_id].document_id
            for item in fused[: request.top_k]
            if item.chunk_id in admitted
        }

        # Match audited Knowledge Cards (never replaces raw chunks; also surfaces conflict counter-evidence).
        matched_cards: list[TrainingKnowledgeCard] = []
        conflict_cards: list[TrainingKnowledgeCard] = []
        matched_card_docs: set[str] = set()
        if include_cards and (fused_scores or (min_bm25_score <= 0.0 and min_query_coverage <= 0.0)):
            registry = self._load_cards()
            query_tokens = set(BM25Analyzer.tokenize(expanded_query))
            scored_cards = []
            for card in registry.verified_cards(
                revoked_source_ids=revoked_sources,
                revoked_document_ids=revoked_docs,
                sources_by_id=sources,
                documents_by_id=admitted_docs,
                admitted_document_ids=admitted_docs.keys(),
                require_public_redistribution=require_public,
                include_secondary_references=include_secondary_card_references,
            ):
                if request.categories and card.knowledge_category not in request.categories:
                    continue
                if card.evidence_document_id not in admitted_docs:
                    continue
                c_score = _card_match_score(card, query_tokens, retrieval_context, top_doc_ids=top_doc_ids)
                if c_score >= 0.20:
                    scored_cards.append((c_score, card))
            scored_cards.sort(key=lambda pair: (-pair[0], pair[1].card_id))
            matched_cards = [card for _, card in scored_cards[:6]]
            conflict_cards = registry.linked_conflicts(
                matched_cards,
                revoked_source_ids=revoked_sources,
                revoked_document_ids=revoked_docs,
                sources_by_id=sources,
                documents_by_id=admitted_docs,
                admitted_document_ids=admitted_docs.keys(),
                require_public_redistribution=require_public,
                include_secondary_references=include_secondary_card_references,
            )
            matched_card_docs = {
                card.evidence_document_id for card in [*matched_cards, *conflict_cards]
            }

        # Apply soft context-aware re-ranking over admitted candidates.
        ranked_candidates: list[tuple[float, str]] = []
        for cid, base_score in fused_scores.items():
            chunk = admitted.get(cid)
            if chunk is None:
                continue
            document = documents[chunk.document_id]
            lang_bonus = 0.0012 if (request.language and chunk.metadata.language == request.language) else 0.0
            total = base_score + self._soft_boost(chunk, document, retrieval_context, matched_card_docs) + lang_bonus
            ranked_candidates.append((total, cid))

        # Backfill raw evidence chunks for matched conflict cards if not yet in top results.
        existing_docs = {admitted[cid].document_id for _, cid in ranked_candidates if cid in admitted}
        for c_card in conflict_cards:
            if c_card.evidence_document_id in existing_docs:
                continue
            for cid, chunk in admitted.items():
                if chunk.document_id == c_card.evidence_document_id:
                    ranked_candidates.append((0.001, cid))
                    existing_docs.add(chunk.document_id)
                    break

        ranked_candidates.sort(key=lambda pair: (-pair[0], pair[1]))

        # Document-level diversity selection: prefer 1 best chunk per document first,
        # then backfill remaining slots from highest-ranked chunks if fewer than top_k docs matched.
        selected_candidates: list[tuple[float, str]] = []
        seen_doc_ids: set[str] = set()
        deferred_candidates: list[tuple[float, str]] = []
        for item in ranked_candidates:
            doc_id = admitted[item[1]].document_id
            if doc_id not in seen_doc_ids:
                selected_candidates.append(item)
                seen_doc_ids.add(doc_id)
                if len(selected_candidates) >= request.top_k:
                    break
            else:
                deferred_candidates.append(item)
        if len(selected_candidates) < request.top_k:
            for item in deferred_candidates:
                selected_candidates.append(item)
                if len(selected_candidates) >= request.top_k:
                    break

        results: list[KnowledgeRetrievalResult] = []
        for total_score, cid in selected_candidates:
            chunk = admitted[cid]
            document = documents[chunk.document_id]
            source = sources[chunk.source_id]
            if not is_source_admitted(
                source,
                revoked_source_ids=revoked_sources,
                require_public_redistribution=require_public,
            ):
                continue
            raw_b = bm25_score_map.get(cid, 0.0)
            bounded_score = (raw_b / (1.0 + raw_b)) if raw_b > 0 else min(1.0, total_score * 10.0)
            results.append(
                KnowledgeRetrievalResult(
                    rank=len(results) + 1,
                    score=round(max(-1.0, min(1.0, bounded_score)), 8),
                    chunk_id=chunk.chunk_id,
                    document_id=chunk.document_id,
                    title=chunk.title,
                    section=chunk.section,
                    excerpt=chunk.content[:MAX_EXCERPT_CHARS],
                    category=chunk.category,
                    tags=chunk.tags,
                    source_id=chunk.source_id,
                    source_title=source.title,
                    knowledge_version=chunk.knowledge_version,
                    evidence_level=chunk.metadata.evidence_level,
                    relative_path=document.relative_path,
                    limitations=list(document.limitations),
                )
            )

        if not results:
            limitations.append("No admitted knowledge chunks matched the query and filters.")
        if conflict_cards:
            limitations.append("Counter-evidence or conflicting training philosophy cards were retained for balanced context.")

        strategy = "context-hybrid-rrf-cards-v2" if (dense_ids and include_cards) else (
            "context-bm25v2-cards" if include_cards else "context-bm25v2"
        )
        return ContextRetrievalOutput(
            response=KnowledgeRetrievalResponse(
                query=request.query,
                results=results,
                limitations=sorted(set(limitations)),
                index_id=strategy,
                corpus_root_hash=corpus.root_hash,
            ),
            knowledge_cards=matched_cards,
            linked_conflict_cards=conflict_cards,
            strategy=strategy,
            limitations=sorted(set(limitations)),
        )
