from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Literal, Protocol

from pydantic import Field, field_validator

from planner_core.config import Settings
from server.agent.enums import AgentIntent
from server.agent.schemas import AgentContext, AgentContractModel
from server.agent.tool import AgentTool
from server.knowledge_retrieval.embeddings.openai_compatible import (
    OpenAICompatibleEmbeddingProvider,
)
from server.knowledge_retrieval.enums import (
    KnowledgeCategory,
    KnowledgeEvidenceLevel,
)
from server.knowledge_retrieval.index_service import KnowledgeIndexService
from server.knowledge_retrieval.errors import KnowledgeEmbeddingProviderError
from server.knowledge_retrieval.retrieval_schemas import (
    MAX_QUERY_CHARS,
    KnowledgeRetrievalRequest,
)
from server.knowledge_retrieval.retriever import TrainingKnowledgeRetriever
from server.knowledge_retrieval.sparse.index_service import Bm25IndexService
from server.knowledge_retrieval.sparse.retriever import TrainingKnowledgeBm25Retriever
from server.knowledge_retrieval.hybrid.retriever import HybridKnowledgeRetriever
from server.knowledge_retrieval.reranking.retriever import RerankingKnowledgeRetriever
from server.knowledge_retrieval.reranking.siliconflow import SiliconFlowReranker
from server.knowledge_retrieval.schemas import ID_PATTERN
from server.observability.tracing import active_trace_handle, active_tracer


class RetrieveTrainingKnowledgeInput(AgentContractModel):
    query: str = Field(min_length=1, max_length=MAX_QUERY_CHARS)
    top_k: int = Field(default=4, ge=1, le=6)
    categories: list[KnowledgeCategory] = Field(default_factory=list, max_length=6)
    tags: list[str] = Field(default_factory=list, max_length=10)
    language: Literal["zh-CN", "en-US"] = "zh-CN"

    @field_validator("query")
    @classmethod
    def normalize_query(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("query cannot be blank")
        return normalized

    @field_validator("tags", mode="before")
    @classmethod
    def validate_tag_types(cls, value: object) -> object:
        if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
            raise ValueError("tags must contain only strings")
        return value

    @field_validator("tags")
    @classmethod
    def normalize_tags(cls, values: list[str]) -> list[str]:
        normalized: list[str] = []
        seen: set[str] = set()
        for value in values:
            tag = value.strip().lower()
            if not tag or len(tag) > 40 or not ID_PATTERN.fullmatch(tag):
                raise ValueError("tags must use bounded lowercase kebab-case")
            if tag not in seen:
                normalized.append(tag)
                seen.add(tag)
        return normalized


class KnowledgeToolResultItem(AgentContractModel):
    knowledge_reference_id: str = Field(
        pattern=r"^knowledge_[1-9][0-9]*$",
        max_length=32,
    )
    chunk_id: str = Field(min_length=1, max_length=300)
    document_id: str = Field(min_length=1, max_length=160)
    title: str = Field(min_length=1, max_length=200)
    section: str = Field(min_length=1, max_length=200)
    excerpt: str = Field(min_length=1, max_length=600)
    category: KnowledgeCategory
    source_id: str = Field(min_length=1, max_length=160)
    source_title: str = Field(min_length=1, max_length=300)
    knowledge_version: str = Field(min_length=1, max_length=80)
    evidence_level: KnowledgeEvidenceLevel
    score: float = Field(ge=-1, le=1)
    limitations: list[str] = Field(default_factory=list, max_length=20)


class RetrieveTrainingKnowledgeOutput(AgentContractModel):
    query_status: Literal["SUCCEEDED", "EMPTY"]
    index_id: str = Field(min_length=1, max_length=80)
    corpus_root_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    results: list[KnowledgeToolResultItem] = Field(default_factory=list, max_length=6)
    limitations: list[str] = Field(default_factory=list, max_length=20)


class KnowledgeRetriever(Protocol):
    def retrieve(self, request: KnowledgeRetrievalRequest): ...


KnowledgeRetrieverFactory = Callable[[], KnowledgeRetriever]


class RetrieveTrainingKnowledgeTool(AgentTool):
    name = "retrieve_training_knowledge"
    description = (
        "Retrieve bounded training-theory excerpts from the versioned knowledge "
        "index. It cannot read runner data or change a training decision."
    )
    input_model = RetrieveTrainingKnowledgeInput
    output_model = RetrieveTrainingKnowledgeOutput
    allowed_intents = (
        AgentIntent.TODAY_RECOMMENDATION,
        AgentIntent.EXPLAIN_RUNNER_STATE,
        AgentIntent.GENERAL_TRAINING_QUESTION,
        AgentIntent.PERSONAL_TRAINING_ANALYSIS,
        AgentIntent.PLAN_ADJUSTMENT_ANALYSIS,
    )
    provided_fact_domains = ("training_knowledge",)

    def __init__(
        self,
        retriever_factory: KnowledgeRetrieverFactory,
        *,
        maximum_top_k: int = 4,
        vector_store: str = "exact",
    ) -> None:
        self.retriever_factory = retriever_factory
        self.maximum_top_k = maximum_top_k
        self.vector_store = vector_store

    def execute(
        self,
        arguments: RetrieveTrainingKnowledgeInput,
        context: AgentContext,
    ) -> RetrieveTrainingKnowledgeOutput:
        del context
        tracer = active_tracer()
        handle = active_trace_handle()
        reliability = None

        def retrieve() -> RetrieveTrainingKnowledgeOutput:
            nonlocal reliability
            retriever = self.retriever_factory()
            try:
                response = retriever.retrieve(
                    KnowledgeRetrievalRequest(
                        query=arguments.query,
                        top_k=min(arguments.top_k, self.maximum_top_k),
                        categories=arguments.categories,
                        tags=arguments.tags,
                        language=arguments.language,
                    )
                )
            finally:
                reliability = getattr(
                    getattr(retriever, "provider", None),
                    "last_reliability",
                    None,
                )
            results = [
                KnowledgeToolResultItem(
                    knowledge_reference_id=f"knowledge_{rank}",
                    chunk_id=item.chunk_id,
                    document_id=item.document_id,
                    title=item.title,
                    section=item.section,
                    excerpt=item.excerpt,
                    category=item.category,
                    source_id=item.source_id,
                    source_title=item.source_title,
                    knowledge_version=item.knowledge_version,
                    evidence_level=item.evidence_level,
                    score=item.score,
                    limitations=item.limitations,
                )
                for rank, item in enumerate(response.results, start=1)
            ]
            return RetrieveTrainingKnowledgeOutput(
                query_status="SUCCEEDED" if results else "EMPTY",
                index_id=response.index_id,
                corpus_root_hash=response.corpus_root_hash,
                results=results,
                limitations=response.limitations,
            )

        if tracer is None or handle is None:
            return retrieve()
        with tracer.span(
            handle,
            component="knowledge",
            operation="retrieve",
            metadata={"knowledge_retrieval_status": "STARTED"},
        ) as span:
            try:
                output = retrieve()
            except KnowledgeEmbeddingProviderError as exc:
                if reliability is not None:
                    span.add_metadata(
                        provider_kind="embedding",
                        attempt=reliability.attempts,
                        max_attempts=reliability.max_attempts,
                        retried=reliability.retried,
                        final_status=reliability.final_status,
                        failure_category=(
                            reliability.failure_category.value
                            if reliability.failure_category is not None
                            else "PROVIDER_UNKNOWN_ERROR"
                        ),
                    )
                span.mark_error(
                    exc.category.value if getattr(exc, "category", None) is not None else "PROVIDER_UNKNOWN_ERROR"
                )
                raise
            span.add_metadata(
                knowledge_retrieval_status=output.query_status,
                retrieval_result_count=len(output.results),
                retrieved_count=len(output.results),
                canonical_reference_count=len(output.results),
                metadata_filter_used=bool(arguments.categories or arguments.tags or arguments.language),
                retrieval_strategy=(self.vector_store if self.vector_store in {"bm25", "hybrid"} else "dense"),
                vector_store=(self.vector_store if self.vector_store not in {"bm25", "hybrid"} else ""),
            )
            if reliability is not None:
                span.add_metadata(
                    provider_kind="embedding",
                    attempt=reliability.attempts,
                    max_attempts=reliability.max_attempts,
                    retried=reliability.retried,
                    final_status=reliability.final_status,
                )
            return output


def build_configured_knowledge_tool(
    settings: Settings,
) -> RetrieveTrainingKnowledgeTool | None:
    if not settings.coach_agent_knowledge_retrieval_enabled:
        return None

    def dense() -> TrainingKnowledgeRetriever:
        if not settings.coach_agent_knowledge_index_id:
            raise ValueError("Coach knowledge index ID is not configured")
        service = KnowledgeIndexService(
            index_root=Path(settings.knowledge_index_runtime_directory),
            vector_store=settings.knowledge_vector_store,
            qdrant_url=settings.qdrant_url,
            qdrant_api_key=settings.qdrant_api_key,
            qdrant_collection_prefix=settings.qdrant_collection_prefix,
        )
        return TrainingKnowledgeRetriever(
            index_service=service, provider=OpenAICompatibleEmbeddingProvider(settings),
            index_id=settings.coach_agent_knowledge_index_id,
            vector_store=settings.knowledge_vector_store, qdrant_url=settings.qdrant_url,
            qdrant_api_key=settings.qdrant_api_key, qdrant_collection_prefix=settings.qdrant_collection_prefix,
        )

    def bm25() -> TrainingKnowledgeBm25Retriever:
        if not settings.coach_agent_knowledge_bm25_index_id:
            raise ValueError("Coach BM25 knowledge index ID is not configured")
        return TrainingKnowledgeBm25Retriever(
            index_service=Bm25IndexService(index_root=Path(settings.knowledge_bm25_index_runtime_directory)),
            index_id=settings.coach_agent_knowledge_bm25_index_id,
        )

    if settings.knowledge_retrieval_strategy == "rerank":
        if not settings.knowledge_reranker_enabled:
            raise ValueError("Knowledge reranker is disabled")
        def factory() -> RerankingKnowledgeRetriever:
            dense_retriever = dense()
            return RerankingKnowledgeRetriever(
                dense_retriever=dense_retriever,
                bm25_retriever=bm25(),
                reranker=SiliconFlowReranker(settings),
                corpus_manifest_path=dense_retriever.index_service.corpus_manifest_path,
            )
        strategy_name = "rerank"
    elif settings.knowledge_retrieval_strategy == "hybrid":
        def factory() -> HybridKnowledgeRetriever:
            dense_retriever = dense()
            return HybridKnowledgeRetriever(
                dense_retriever=dense_retriever, bm25_retriever=bm25(),
                dense_candidate_depth=settings.knowledge_hybrid_dense_candidates,
                bm25_candidate_depth=settings.knowledge_hybrid_bm25_candidates,
                corpus_manifest_path=dense_retriever.index_service.corpus_manifest_path,
            )
        strategy_name = "hybrid"
    elif settings.knowledge_retrieval_strategy == "bm25":
        factory = bm25
        strategy_name = "bm25"
    else:
        factory = dense
        strategy_name = settings.knowledge_vector_store

    return RetrieveTrainingKnowledgeTool(
        factory,
        maximum_top_k=settings.coach_agent_knowledge_top_k,
        vector_store=strategy_name,
    )
