from __future__ import annotations

import math
import os
from pathlib import Path
import shutil
from uuid import uuid4

from server.knowledge_retrieval.embeddings.base import EmbeddingProvider
from server.knowledge_retrieval.enums import KnowledgeDocumentStatus
from server.knowledge_retrieval.errors import KnowledgeIndexError
from server.knowledge_retrieval.index_manifest import (
    INDEX_MANIFEST_FILENAME,
    build_index_manifest,
    calculate_index_id,
    file_sha256,
    index_identity_payload,
    load_index_manifest,
    validate_index_manifest,
    vector_sha256,
    write_index_manifest,
)
from server.knowledge_retrieval.index_schemas import (
    IndexBuildPlan,
    IndexBuildResult,
    IndexListItem,
    IndexManifest,
    VectorRecord,
)
from server.knowledge_retrieval.manifest import load_manifest
from server.knowledge_retrieval.paths import ensure_within_root
from server.knowledge_retrieval.validator import KnowledgeCorpusValidator
from server.knowledge_retrieval.vector_stores.factory import (
    create_vector_store,
    vector_store_name,
)


DEFAULT_CORPUS_MANIFEST = Path("knowledge/manifests/corpus-v1.json")
DEFAULT_INDEX_ROOT = Path("var/knowledge_indexes")


class KnowledgeIndexService:
    def __init__(
        self,
        *,
        repository_root: Path | None = None,
        corpus_manifest_path: Path = DEFAULT_CORPUS_MANIFEST,
        index_root: Path = DEFAULT_INDEX_ROOT,
        vector_store: str = "exact",
        qdrant_url: str | None = None,
        qdrant_api_key: str | None = None,
        qdrant_collection_prefix: str = "gaitlogic",
    ) -> None:
        self.repository_root = (repository_root or Path.cwd()).resolve()
        self.corpus_manifest_path = self._resolve_repository_path(
            corpus_manifest_path,
            label="Corpus manifest",
        )
        self.index_root = self._resolve_repository_path(
            index_root,
            label="Index root",
        )
        self.vector_store = vector_store
        self.vector_store_name = vector_store_name(vector_store)
        self.qdrant_url = qdrant_url
        self.qdrant_api_key = qdrant_api_key
        self.qdrant_collection_prefix = qdrant_collection_prefix

    def _store(
        self,
        directory: Path,
        *,
        index_id: str,
        dimensions: int,
        vector_store: str | None = None,
    ):
        return create_vector_store(
            kind=vector_store or self.vector_store,
            directory=directory,
            index_id=index_id,
            dimensions=dimensions,
            qdrant_url=self.qdrant_url,
            qdrant_api_key=self.qdrant_api_key,
            qdrant_prefix=self.qdrant_collection_prefix,
        )

    def _resolve_repository_path(self, path: Path, *, label: str) -> Path:
        resolved = path.resolve() if path.is_absolute() else (
            self.repository_root / path
        ).resolve()
        try:
            ensure_within_root(resolved, self.repository_root)
        except Exception as exc:
            raise KnowledgeIndexError(
                f"{label} must stay inside the repository."
            ) from exc
        return resolved

    def _corpus(self):
        manifest = load_manifest(self.corpus_manifest_path)
        KnowledgeCorpusValidator().validate_manifest(manifest)
        return manifest

    @staticmethod
    def _active_chunks(manifest):
        return [
            chunk
            for chunk in manifest.chunks
            if chunk.metadata.status == KnowledgeDocumentStatus.ACTIVE
        ]

    def plan(self, provider: EmbeddingProvider) -> IndexBuildPlan:
        corpus = self._corpus()
        chunks = self._active_chunks(corpus)
        dimensions = provider.dimensions or None
        identity_dimensions = dimensions or 1
        index_id = calculate_index_id(
            **index_identity_payload(
                corpus_root_hash=corpus.root_hash,
                embedding_provider=provider.provider_name,
                embedding_model=provider.model_name,
                embedding_dimensions=identity_dimensions,
                vector_store=self.vector_store_name,
            )
        )
        relative = (
            self.index_root / index_id
        ).relative_to(self.repository_root).as_posix()
        return IndexBuildPlan(
            provider=provider.provider_name,
            model=provider.model_name,
            vector_store=self.vector_store_name,
            dimensions=dimensions,
            chunk_count=len(chunks),
            estimated_batches=math.ceil(len(chunks) / provider.max_batch_size),
            corpus_root_hash=corpus.root_hash,
            index_root=relative,
        )

    def _collect_reusable_vectors(
        self,
        provider: EmbeddingProvider,
        *,
        current_corpus_root_hash: str,
        reuse_from_index_id: str | None = None,
        auto_reuse: bool = True,
    ) -> dict[str, list[float]]:
        """Load reusable vectors keyed by content_sha256 from a matching prior index.

        When auto_reuse is used (reuse_from_index_id is None), prior indexes are scanned
        in deterministic newest-first (created_at, index_id) order and same-corpus_root_hash
        candidates are skipped so rebuilding the identical corpus re-embeds fresh vectors.
        Explicit reuse_from_index_id permits targeted reuse after verifying index_root containment
        and embedding provider/model/dimensions + vector_sha256 integrity.
        """
        if not auto_reuse and not reuse_from_index_id:
            return {}
        if reuse_from_index_id:
            candidate_dir = self.index_root / reuse_from_index_id
            try:
                ensure_within_root(candidate_dir, self.index_root)
            except Exception as exc:
                raise KnowledgeIndexError("reuse_from_index_id must stay inside the index root.") from exc
        if not self.index_root.exists():
            return {}
        target_ids: list[str]
        if reuse_from_index_id:
            target_ids = [reuse_from_index_id]
        else:
            try:
                target_ids = [
                    item.index_id
                    for item in sorted(
                        self.list_indexes(),
                        key=lambda item: (item.created_at, item.index_id),
                        reverse=True,
                    )
                ]
            except Exception as exc:
                import logging
                logging.getLogger(__name__).warning("index_reuse_list_failed type=%s", type(exc).__name__)
                return {}
        reusable: dict[str, list[float]] = {}
        for candidate_id in target_ids:
            directory = self.index_root / candidate_id
            try:
                ensure_within_root(directory, self.index_root)
            except Exception as exc:
                if reuse_from_index_id:
                    raise KnowledgeIndexError("reuse_from_index_id must stay inside the index root.") from exc
                continue
            manifest_path = directory / INDEX_MANIFEST_FILENAME
            if not manifest_path.exists():
                continue
            try:
                manifest = load_index_manifest(manifest_path)
                if reuse_from_index_id is None and manifest.corpus_root_hash == current_corpus_root_hash:
                    # Rebuilding the identical corpus must re-embed so changed models/vectors are caught.
                    continue
                if (
                    manifest.embedding_provider != provider.provider_name
                    or manifest.embedding_model != provider.model_name
                    or (provider.dimensions and manifest.embedding_dimensions != provider.dimensions)
                ):
                    continue
                store = self._store(
                    directory,
                    index_id=manifest.index_id,
                    dimensions=manifest.embedding_dimensions,
                    vector_store=manifest.vector_store,
                )
                try:
                    for record in store.records():
                        if record.content_sha256 not in reusable:
                            if manifest.vector_hashes.get(record.chunk_id) == vector_sha256(record.vector):
                                reusable[record.content_sha256] = list(record.vector)
                finally:
                    store.close()
            except Exception as exc:
                import logging
                logging.getLogger(__name__).warning("index_reuse_skip id=%s type=%s", candidate_id, type(exc).__name__)
                continue
        return reusable

    def _records(
        self,
        provider: EmbeddingProvider,
        *,
        reusable_vectors: dict[str, list[float]] | None = None,
    ) -> tuple[list[VectorRecord], list[str], int, int, int]:
        corpus = self._corpus()
        chunks = self._active_chunks(corpus)
        reusable = reusable_vectors or {}
        vector_by_chunk: dict[str, list[float]] = {}
        to_embed = []
        for chunk in chunks:
            cached = reusable.get(chunk.content_sha256)
            if cached is not None:
                vector_by_chunk[chunk.chunk_id] = cached
            else:
                to_embed.append(chunk)
        reused_count = len(vector_by_chunk)
        embedded_count = len(to_embed)
        warnings: list[str] = []
        for start in range(0, len(to_embed), provider.max_batch_size):
            batch_chunks = to_embed[start : start + provider.max_batch_size]
            batch = provider.embed_documents(
                [chunk.content for chunk in batch_chunks]
            )
            if len(batch.vectors) != len(batch_chunks):
                raise KnowledgeIndexError(
                    "Embedding provider returned an unexpected vector count."
                )
            for chunk, vector in zip(batch_chunks, batch.vectors, strict=True):
                vector_by_chunk[chunk.chunk_id] = vector
            warnings.extend(batch.warnings)
        vectors = [vector_by_chunk[chunk.chunk_id] for chunk in chunks]
        dimensions = provider.dimensions or (len(vectors[0]) if vectors else 0)
        if not dimensions or any(len(vector) != dimensions for vector in vectors):
            raise KnowledgeIndexError("Embedding dimensions are inconsistent.")
        records = [
            VectorRecord(
                chunk_id=chunk.chunk_id,
                document_id=chunk.document_id,
                content_sha256=chunk.content_sha256,
                vector=vector,
                category=chunk.category,
                tags=chunk.tags,
                source_id=chunk.source_id,
                knowledge_version=chunk.knowledge_version,
                language=chunk.metadata.language,
                status=chunk.metadata.status,
                section=chunk.section,
                relative_path=chunk.metadata.document_path,
            )
            for chunk, vector in zip(chunks, vectors, strict=True)
        ]
        return records, sorted(set(warnings)), dimensions, reused_count, embedded_count

    def build(
        self,
        provider: EmbeddingProvider,
        *,
        dry_run: bool = False,
        force: bool = False,
        reuse_from_index_id: str | None = None,
        auto_reuse: bool = True,
    ) -> IndexBuildPlan | IndexBuildResult:
        if dry_run:
            return self.plan(provider)
        staging: Path | None = None
        backup: Path | None = None
        target: Path | None = None
        try:
            corpus = self._corpus()
            reusable = self._collect_reusable_vectors(
                provider,
                current_corpus_root_hash=corpus.root_hash,
                reuse_from_index_id=reuse_from_index_id,
                auto_reuse=auto_reuse,
            )
            records, warnings, dimensions, reused_count, embedded_count = self._records(
                provider,
                reusable_vectors=reusable,
            )
            if provider.provider_name != "deterministic_test":
                warnings.append(
                    "Remote embedding models may change over time; identical corpus "
                    "input does not guarantee identical future vectors."
                )
            manifest = build_index_manifest(
                corpus_root_hash=corpus.root_hash,
                corpus_manifest_sha256=file_sha256(self.corpus_manifest_path),
                embedding_provider=provider.provider_name,
                embedding_model=provider.model_name,
                embedding_dimensions=dimensions,
                embedding_normalized=provider.normalized,
                records=records,
                warnings=warnings,
                vector_store=self.vector_store_name,
            )
            self.index_root.mkdir(parents=True, exist_ok=True)
            target = self.index_root / manifest.index_id
            staging = self.index_root / f".{manifest.index_id}.{uuid4().hex}.tmp"
            backup = self.index_root / f".{manifest.index_id}.{uuid4().hex}.bak"
            relative = target.relative_to(self.repository_root).as_posix()
            if target.exists():
                existing = load_index_manifest(target / INDEX_MANIFEST_FILENAME)
                self._validate_directory(target, corpus.root_hash)
                if existing.root_hash == manifest.root_hash:
                    return IndexBuildResult(
                        manifest=existing,
                        relative_path=relative,
                        written=False,
                        unchanged=True,
                        reused_chunk_count=reused_count,
                        embedded_chunk_count=embedded_count,
                    )
                if not force:
                    raise KnowledgeIndexError(
                        "Index already exists with different vectors; use --force "
                        "to replace only the derived index."
                    )
                if self.vector_store_name != "exact_cosine_v1":
                    raise KnowledgeIndexError(
                        "Force-replacing a Qdrant index is intentionally unsupported; "
                        "publish a new immutable index identity instead."
                    )
            staging.mkdir()
            store = self._store(
                staging,
                index_id=manifest.index_id,
                dimensions=dimensions,
            )
            try:
                store.build(records)
            finally:
                store.close()
            if self.vector_store_name == "qdrant_dense_v1":
                # Reopen as runtime readers do: embedded Qdrant can also
                # normalize vectors when loading its persisted collection.
                store = self._store(staging, index_id=manifest.index_id, dimensions=dimensions)
                try:
                    # Qdrant persists float32 (and may renormalize cosine vectors).
                    # Seal the actual persisted representation, after verifying that
                    # storage changed neither payload nor meaningful vector values.
                    persisted = store.records()
                    self._check_persisted_records(records, persisted)
                    manifest = build_index_manifest(
                        corpus_root_hash=corpus.root_hash,
                        corpus_manifest_sha256=file_sha256(self.corpus_manifest_path),
                        embedding_provider=provider.provider_name,
                        embedding_model=provider.model_name,
                        embedding_dimensions=dimensions,
                        embedding_normalized=provider.normalized,
                        records=persisted,
                        warnings=warnings,
                        vector_store=self.vector_store_name,
                    )
                finally:
                    store.close()
            write_index_manifest(staging / INDEX_MANIFEST_FILENAME, manifest)
            self._validate_directory(staging, corpus.root_hash)
            if target.exists():
                os.replace(target, backup)
            os.replace(staging, target)
            if backup.exists():
                shutil.rmtree(backup)
            return IndexBuildResult(
                manifest=manifest,
                relative_path=relative,
                written=True,
                unchanged=False,
                reused_chunk_count=reused_count,
                embedded_chunk_count=embedded_count,
            )
        except Exception:
            if staging is not None and staging.exists():
                shutil.rmtree(staging, ignore_errors=True)
            if (
                backup is not None
                and target is not None
                and backup.exists()
                and not target.exists()
            ):
                os.replace(backup, target)
            raise
        finally:
            provider.close()

    @staticmethod
    def _check_persisted_records(
        original: list[VectorRecord], persisted: list[VectorRecord]
    ) -> None:
        expected = {record.chunk_id: record for record in original}
        if len(persisted) != len(expected) or len({r.chunk_id for r in persisted}) != len(expected):
            raise KnowledgeIndexError("Vector store changed record identities.")
        for record in persisted:
            source = expected.get(record.chunk_id)
            if source is None or source.model_dump(exclude={"vector"}) != record.model_dump(exclude={"vector"}):
                raise KnowledgeIndexError("Vector store changed record metadata.")
            if len(source.vector) != len(record.vector) or not all(
                math.isclose(a, b, rel_tol=1e-5, abs_tol=1e-7)
                for a, b in zip(source.vector, record.vector, strict=True)
            ):
                raise KnowledgeIndexError("Vector store changed vector values.")

    def _validate_directory(
        self,
        directory: Path,
        current_corpus_root_hash: str,
    ) -> IndexManifest:
        manifest = load_index_manifest(directory / INDEX_MANIFEST_FILENAME)
        validate_index_manifest(manifest)
        if manifest.corpus_root_hash != current_corpus_root_hash:
            raise KnowledgeIndexError("Index corpus root hash is stale.")
        if manifest.corpus_manifest_sha256 != file_sha256(
            self.corpus_manifest_path
        ):
            raise KnowledgeIndexError("Index corpus manifest file hash is stale.")
        store = self._store(
            directory,
            index_id=manifest.index_id,
            dimensions=manifest.embedding_dimensions,
            vector_store=manifest.vector_store,
        )
        try:
            records = store.records()
            validation = store.validate()
        finally:
            store.close()
        if validation.record_count != manifest.chunk_count:
            raise KnowledgeIndexError("Vector store record count is invalid.")
        ids = [record.chunk_id for record in records]
        if sorted(ids) != sorted(manifest.chunk_ids):
            raise KnowledgeIndexError("Vector store chunk references are invalid.")
        for record in records:
            if manifest.chunk_content_hashes[record.chunk_id] != record.content_sha256:
                raise KnowledgeIndexError("Vector store content hash is invalid.")
            if manifest.vector_hashes[record.chunk_id] != vector_sha256(record.vector):
                raise KnowledgeIndexError("Vector store vector hash is invalid.")
        return manifest

    def validate(self, index_id: str) -> IndexManifest:
        corpus = self._corpus()
        directory = self.index_root / index_id
        ensure_within_root(directory, self.index_root)
        return self._validate_directory(directory, corpus.root_hash)

    def list_indexes(self) -> list[IndexListItem]:
        if not self.index_root.exists():
            return []
        items: list[IndexListItem] = []
        for directory in sorted(self.index_root.iterdir(), key=lambda item: item.name):
            if not directory.is_dir() or directory.name.startswith("."):
                continue
            manifest = load_index_manifest(directory / INDEX_MANIFEST_FILENAME)
            items.append(
                IndexListItem(
                    index_id=manifest.index_id,
                    corpus_root_hash=manifest.corpus_root_hash,
                    embedding_provider=manifest.embedding_provider,
                    embedding_model=manifest.embedding_model,
                    embedding_dimensions=manifest.embedding_dimensions,
                    vector_store=manifest.vector_store,
                    chunk_count=manifest.chunk_count,
                    root_hash=manifest.root_hash,
                    created_at=manifest.created_at,
                )
            )
        return items

    def inspect(self, index_id: str) -> dict[str, object]:
        manifest = self.validate(index_id)
        relative = (
            self.index_root / index_id
        ).relative_to(self.repository_root).as_posix()
        return {
            **manifest.model_dump(mode="json"),
            "relative_path": relative,
        }

    def latest_index_id(self) -> str:
        items = self.list_indexes()
        if not items:
            raise KnowledgeIndexError("No knowledge indexes are available.")
        return sorted(
            items,
            key=lambda item: (item.created_at, item.index_id),
            reverse=True,
        )[0].index_id

    def detect_staleness(
        self,
        index_id: str,
        *,
        max_age_days: int = 30,
        revoked_source_ids: set[str] | None = None,
        revoked_document_ids: set[str] | None = None,
    ) -> dict[str, object]:
        """Return structured freshness, corpus-drift, and revocation diagnostics."""
        from datetime import datetime, timezone

        corpus = self._corpus()
        directory = self.index_root / index_id
        ensure_within_root(directory, self.index_root)
        manifest = load_index_manifest(directory / INDEX_MANIFEST_FILENAME)
        reasons: list[str] = []
        if manifest.corpus_root_hash != corpus.root_hash:
            reasons.append("CORPUS_ROOT_HASH_CHANGED")
        if manifest.corpus_manifest_sha256 != file_sha256(self.corpus_manifest_path):
            reasons.append("CORPUS_MANIFEST_CHANGED")
        age_days = (datetime.now(timezone.utc) - manifest.created_at).days
        if age_days > max_age_days:
            reasons.append(f"INDEX_AGE_EXCEEDED:{age_days}>{max_age_days}")
        current_hashes = {
            chunk.chunk_id: chunk.content_sha256
            for chunk in self._active_chunks(corpus)
        }
        added_chunks = sorted(set(current_hashes) - set(manifest.chunk_ids))
        removed_chunks = sorted(set(manifest.chunk_ids) - set(current_hashes))
        modified_chunks = sorted(
            cid
            for cid in (set(current_hashes) & set(manifest.chunk_ids))
            if current_hashes[cid] != manifest.chunk_content_hashes.get(cid)
        )
        revoked_sources = set(revoked_source_ids or set()) | {
            s.source_id for s in corpus.sources if s.revoked_at is not None
        }
        revoked_docs = set(revoked_document_ids or set()) | {
            d.document_id
            for d in corpus.documents
            if d.status in {KnowledgeDocumentStatus.REVOKED, KnowledgeDocumentStatus.SUPERSEDED}
            or d.source_id in revoked_sources
        }
        revoked_chunk_hits = sorted(
            chunk.chunk_id
            for chunk in corpus.chunks
            if (chunk.document_id in revoked_docs or chunk.source_id in revoked_sources)
            and chunk.chunk_id in manifest.chunk_ids
        )
        if revoked_chunk_hits:
            reasons.append("REVOKED_CONTENT_PRESENT")
        return {
            "index_id": index_id,
            "is_stale": bool(reasons or added_chunks or removed_chunks or modified_chunks),
            "reasons": reasons,
            "age_days": age_days,
            "added_chunk_count": len(added_chunks),
            "removed_chunk_count": len(removed_chunks),
            "modified_chunk_count": len(modified_chunks),
            "revoked_chunk_count": len(revoked_chunk_hits),
        }

    def load_records(self, index_id: str) -> tuple[IndexManifest, list[VectorRecord]]:
        manifest = self.validate(index_id)
        store = self._store(
            self.index_root / index_id,
            index_id=index_id,
            dimensions=manifest.embedding_dimensions,
            vector_store=manifest.vector_store,
        )
        try:
            records = store.records()
        finally:
            store.close()
        return manifest, records
