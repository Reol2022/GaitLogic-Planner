"""Use the real Qdrant/BM25/RRF/reranker adapters on the immutable public holdout."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from planner_core.config import Settings
from server.knowledge_retrieval.admission import admitted_chunks, matches_canonical
from server.knowledge_retrieval.embeddings.openai_compatible import OpenAICompatibleEmbeddingProvider
from server.knowledge_retrieval.evaluation.datasets import load_retrieval_dataset
from server.knowledge_retrieval.evaluation.holdout import _evaluate
from server.knowledge_retrieval.hybrid.retriever import HybridKnowledgeRetriever
from server.knowledge_retrieval.index_service import KnowledgeIndexService
from server.knowledge_retrieval.manifest import load_manifest
from server.knowledge_retrieval.reranking.retriever import RerankingKnowledgeRetriever
from server.knowledge_retrieval.reranking.siliconflow import SiliconFlowReranker
from server.knowledge_retrieval.retrieval_schemas import KnowledgeRetrievalRequest
from server.knowledge_retrieval.retriever import TrainingKnowledgeRetriever
from server.knowledge_retrieval.sparse.index_service import Bm25IndexService
from server.knowledge_retrieval.sparse.retriever import TrainingKnowledgeBm25Retriever


class Measured:
    def __init__(self, retriever, corpus):
        self.retriever, self.corpus = retriever, corpus
        self.results = self.disallowed = 0

    def retrieve(self, request):
        response = self.retriever.retrieve(request)
        admitted = admitted_chunks(self.corpus, request)
        self.results += len(response.results)
        self.disallowed += sum(not matches_canonical(item, admitted.get(item.chunk_id)) for item in response.results)
        return response


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index-root", type=Path, required=True)
    parser.add_argument("--index-id", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--confirmation-only", action="store_true")
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Refusing to overwrite an evaluation artifact.")
    key, model = os.getenv("GILO_RAG_EMBEDDING_KEY"), os.getenv("GILO_RAG_EMBEDDING_MODEL")
    if not key or not model:
        parser.error("Set the dedicated authorized SiliconFlow embedding configuration.")
    dense_service = KnowledgeIndexService(repository_root=ROOT, index_root=args.index_root, vector_store="qdrant")
    index = dense_service.validate(args.index_id)
    path = dense_service.corpus_manifest_path
    corpus = load_manifest(path)
    dataset = load_retrieval_dataset(ROOT / "docs/evaluation/datasets/retrieval-holdout-v2.json", corpus_manifest_path=path)
    bm25_service = Bm25IndexService(repository_root=ROOT, index_root=Path("var/evaluations/gilo-v213/bm25"))
    sparse_index = bm25_service.build()
    settings = Settings(
        _env_file=None, KNOWLEDGE_EMBEDDING_ENABLED=True, KNOWLEDGE_EMBEDDING_API_KEY=key,
        KNOWLEDGE_EMBEDDING_BASE_URL="https://api.siliconflow.cn/v1", KNOWLEDGE_EMBEDDING_MODEL=model,
        KNOWLEDGE_EMBEDDING_DIMENSIONS=index.embedding_dimensions, KNOWLEDGE_EMBEDDING_MAX_RETRIES=0,
        KNOWLEDGE_RERANKER_ENABLED=True, KNOWLEDGE_RERANKER_MAX_RETRIES=0,
    )
    provider = OpenAICompatibleEmbeddingProvider(settings)
    reranker = SiliconFlowReranker(settings)
    dense = TrainingKnowledgeRetriever(index_service=dense_service, provider=provider, index_id=index.index_id, vector_store="qdrant")
    sparse = TrainingKnowledgeBm25Retriever(index_service=bm25_service, index_id=sparse_index.index_id)
    strategies = {
        "hybrid_qdrant": HybridKnowledgeRetriever(dense_retriever=dense, bm25_retriever=sparse, corpus_manifest_path=path),
        "rerank_qdrant": RerankingKnowledgeRetriever(dense_retriever=dense, bm25_retriever=sparse, reranker=reranker, corpus_manifest_path=path),
    }
    report = {"dataset_sha256": dataset.content_sha256, "strategies": {},
              "dense_index": index.index_id, "sparse_index": sparse_index.index_id,
              "embedding_model": model, "reranker_model": settings.knowledge_reranker_model}
    try:
        for name, implementation in strategies.items():
            measured = Measured(implementation, corpus)
            if args.confirmation_only:
                samples = (ROOT / "evaluation/coach_agent/gilo_rag_confirmation_v213.json").read_bytes()
                report["confirmation_sha256"] = sha256(samples).hexdigest()
                cases = []
                for row in json.loads(samples):
                    request = KnowledgeRetrievalRequest.model_validate({
                        k: v for k, v in row.items() if k not in {"id", "expect_results"}
                    })
                    previous = measured.disallowed
                    outcome = measured.retrieve(request)
                    cases.append({"id": row["id"], "results": len(outcome.results),
                                  "pass": bool(outcome.results) == row["expect_results"] and measured.disallowed == previous})
                metrics = {"cases": cases, "passed_cases": sum(x["pass"] for x in cases), "case_count": len(cases)}
            else:
                metrics = _evaluate(name, measured, dataset, reranker=reranker if name.startswith("rerank") else None).report
            report["strategies"][name] = {**metrics, "final_results": measured.results,
                                          "canonical_admission_violations": measured.disallowed}
    finally:
        provider.close()
        reranker.close()
    with args.out.open("x", encoding="utf-8") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
