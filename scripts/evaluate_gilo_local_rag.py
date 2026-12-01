"""Evaluate the fixed public retrieval set with a copied local Qdrant index."""

import argparse
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from planner_core.config import Settings
from server.knowledge_retrieval.embeddings.openai_compatible import OpenAICompatibleEmbeddingProvider
from server.knowledge_retrieval.evaluation.datasets import load_retrieval_dataset
from server.knowledge_retrieval.evaluation.holdout import _evaluate
from server.knowledge_retrieval.index_service import KnowledgeIndexService
from server.knowledge_retrieval.retriever import TrainingKnowledgeRetriever


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index-root", type=Path, required=True)
    parser.add_argument("--index-id", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Refusing to overwrite a result")
    key = os.environ.get("GILO_RAG_EMBEDDING_KEY")
    model = os.environ.get("GILO_RAG_EMBEDDING_MODEL")
    if not key or not model:
        parser.error("Set the dedicated SiliconFlow embedding key and model")
    service = KnowledgeIndexService(repository_root=ROOT, index_root=args.index_root.resolve(), vector_store="qdrant")
    manifest = service.validate(args.index_id)
    dataset = load_retrieval_dataset(
        ROOT / "docs/evaluation/datasets/retrieval-holdout-v2.json",
        corpus_manifest_path=service.corpus_manifest_path,
    )
    settings = Settings(
        _env_file=None, KNOWLEDGE_EMBEDDING_ENABLED=True, KNOWLEDGE_EMBEDDING_API_KEY=key,
        KNOWLEDGE_EMBEDDING_BASE_URL="https://api.siliconflow.cn/v1", KNOWLEDGE_EMBEDDING_MODEL=model,
        KNOWLEDGE_EMBEDDING_DIMENSIONS=manifest.embedding_dimensions, KNOWLEDGE_EMBEDDING_MAX_RETRIES=0,
    )
    provider = OpenAICompatibleEmbeddingProvider(settings)
    try:
        retriever = TrainingKnowledgeRetriever(
            index_service=service, provider=provider, index_id=args.index_id, vector_store="qdrant",
        )
        outcome = _evaluate("dense_qdrant_local", retriever, dataset)
    finally:
        provider.close()
    report = {
        "case_set_sha256": dataset.content_sha256,
        "embedding_model": model,
        "index_manifest": {"index_id": manifest.index_id, "chunk_count": manifest.chunk_count,
                           "corpus_manifest_sha256": manifest.corpus_manifest_sha256},
        **outcome.report,
    }
    with args.out.open("x", encoding="utf-8") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
