"""Canonical admission shared by Dense, BM25, Hybrid and external reranking."""
from __future__ import annotations

from datetime import date
from typing import Collection

from server.knowledge_retrieval.enums import (
    CorpusAccessScope,
    IngestionPermission,
    KnowledgeDocumentStatus,
    RedistributionPermission,
    SourceVerificationStatus,
)
from server.knowledge_retrieval.retrieval_schemas import MAX_EXCERPT_CHARS

_BLOCKED_SOURCE_VERIFICATIONS = frozenset({
    SourceVerificationStatus.REVOKED_OR_SUPERSEDED,
    SourceVerificationStatus.UNVERIFIABLE,
    SourceVerificationStatus.LICENSE_UNCLEAR,
    SourceVerificationStatus.METADATA_ONLY_REGISTERED,
    SourceVerificationStatus.PENDING_LEGAL_SOURCE,
})
_BLOCKED_INGESTION_PERMISSIONS = frozenset({
    IngestionPermission.METADATA_ONLY,
    IngestionPermission.DENIED,
})
_NON_PUBLIC_REDISTRIBUTION = frozenset({
    RedistributionPermission.PRIVATE_ONLY,
    RedistributionPermission.NO_REDISTRIBUTION,
})


def is_source_admitted(
    source,
    *,
    revoked_source_ids: Collection[str] | None = None,
    require_public_redistribution: bool = False,
) -> bool:
    if source is None:
        return False
    if revoked_source_ids and source.source_id in revoked_source_ids:
        return False
    if getattr(source, "revoked_at", None) is not None:
        return False
    verification = getattr(source, "verification_status", None)
    if verification is not None and verification in _BLOCKED_SOURCE_VERIFICATIONS:
        return False
    ingestion = getattr(source, "ingestion_permission", None)
    if ingestion is not None and ingestion in _BLOCKED_INGESTION_PERMISSIONS:
        return False
    scope = getattr(source, "corpus_scope", None)
    if scope == CorpusAccessScope.USER_PRIVATE:
        return False
    if require_public_redistribution:
        redistribution = getattr(source, "redistribution_permission", None)
        if redistribution is not None and redistribution in _NON_PUBLIC_REDISTRIBUTION:
            return False
    return True


def is_document_admitted(
    document,
    *,
    as_of_date: date | None = None,
    revoked_document_ids: Collection[str] | None = None,
) -> bool:
    if document is None or document.status != KnowledgeDocumentStatus.ACTIVE:
        return False
    if revoked_document_ids and document.document_id in revoked_document_ids:
        return False
    if as_of_date is not None:
        valid_from = getattr(document, "valid_from", None)
        valid_until = getattr(document, "valid_until", None)
        if valid_from is not None and as_of_date < valid_from:
            return False
        if valid_until is not None and as_of_date > valid_until:
            return False
    return True


def admitted_chunks(
    corpus,
    request,
    *,
    as_of_date: date | None = None,
    revoked_source_ids: Collection[str] | None = None,
    revoked_document_ids: Collection[str] | None = None,
    require_public_redistribution: bool = False,
):
    active = KnowledgeDocumentStatus.ACTIVE
    documents = {
        item.document_id: item
        for item in corpus.documents
        if is_document_admitted(
            item,
            as_of_date=as_of_date,
            revoked_document_ids=revoked_document_ids,
        )
    }
    sources = {
        item.source_id
        for item in corpus.sources
        if is_source_admitted(
            item,
            revoked_source_ids=revoked_source_ids,
            require_public_redistribution=require_public_redistribution,
        )
    }
    result = {}
    for chunk in corpus.chunks:
        document = documents.get(chunk.document_id)
        if (document is None or chunk.metadata.status != active
                or chunk.source_id not in sources or chunk.source_id != document.source_id
                or chunk.knowledge_version != document.knowledge_version
                or chunk.chunk_id not in document.chunk_ids):
            continue
        if (request.categories and chunk.category not in request.categories
                or request.tags and not set(request.tags).issubset(chunk.tags)
                or request.language and request.language != chunk.metadata.language):
            continue
        result[chunk.chunk_id] = chunk
    return result


def matches_canonical(result, chunk):
    return (chunk is not None and result.document_id == chunk.document_id
            and result.source_id == chunk.source_id and result.knowledge_version == chunk.knowledge_version
            and result.excerpt == chunk.content[:MAX_EXCERPT_CHARS]
            and result.title == chunk.title and result.section == chunk.section)
