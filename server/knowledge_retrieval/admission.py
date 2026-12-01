"""Canonical admission shared by Dense, BM25 and external reranking."""
from server.knowledge_retrieval.enums import KnowledgeDocumentStatus
from server.knowledge_retrieval.retrieval_schemas import MAX_EXCERPT_CHARS


def admitted_chunks(corpus, request):
    active = KnowledgeDocumentStatus.ACTIVE
    documents = {item.document_id: item for item in corpus.documents if item.status == active}
    sources = {item.source_id for item in corpus.sources}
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
