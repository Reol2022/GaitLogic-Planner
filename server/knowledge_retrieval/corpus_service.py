from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

from server.knowledge_retrieval.chunker import (
    CHUNKER_VERSION,
    CHUNKER_VERSION_V2,
    DeterministicKnowledgeChunker,
    DeterministicKnowledgeChunkerV2,
)
from server.knowledge_retrieval.admission import is_document_admitted, is_source_admitted
from server.knowledge_retrieval.enums import KnowledgeDocumentStatus
from server.knowledge_retrieval.errors import (
    KnowledgeBuildError,
    KnowledgeNotFoundError,
    KnowledgeValidationError,
)
from server.knowledge_retrieval.loader import KnowledgeCorpusLoader
from server.knowledge_retrieval.manifest import (
    CORPUS_SCHEMA_VERSION,
    CORPUS_SCHEMA_VERSION_V2,
    CORPUS_VERSION,
    CORPUS_VERSION_V2,
    GENERATOR_VERSION,
    GENERATOR_VERSION_V2,
    build_manifest,
    load_manifest,
    write_manifest_atomic,
)
from server.knowledge_retrieval.paths import CorpusPaths, safe_output_path
from server.knowledge_retrieval.schemas import (
    CorpusBuildResult,
    CorpusListItem,
    CorpusManifest,
    KnowledgeChunk,
    KnowledgeDocument,
    KnowledgeSource,
)
from server.knowledge_retrieval.validator import KnowledgeCorpusValidator


DEFAULT_MANIFEST_PATH = Path("knowledge/manifests/corpus-v1.json")
DEFAULT_MANIFEST_V2_PATH = Path("knowledge/manifests/corpus-v2.json")


class KnowledgeCorpusService:
    def __init__(
        self,
        knowledge_root: Path = Path("knowledge"),
        *,
        repository_root: Path | None = None,
        output_path: Path = DEFAULT_MANIFEST_PATH,
        chunker: DeterministicKnowledgeChunker | None = None,
        corpus_format: str = "v1",
    ) -> None:
        repository = (repository_root or Path.cwd()).resolve()
        resolved_knowledge = (
            knowledge_root.resolve()
            if knowledge_root.is_absolute()
            else (repository / knowledge_root).resolve()
        )
        self.paths = CorpusPaths.create(
            resolved_knowledge,
            repository_root=repository,
        )
        self.output_path = safe_output_path(output_path, repository)
        try:
            self.output_path.relative_to(self.paths.manifests_dir.resolve())
        except ValueError as exc:
            raise KnowledgeBuildError(
                "Manifest output must be inside knowledge/manifests."
            ) from exc
        self.corpus_format = corpus_format
        self.loader = KnowledgeCorpusLoader(self.paths)
        if chunker is not None:
            self.chunker = chunker
        elif corpus_format == "v2":
            self.chunker = DeterministicKnowledgeChunkerV2()
        else:
            self.chunker = DeterministicKnowledgeChunker()
        self.validator = KnowledgeCorpusValidator()

    def _build_manifest_for_format(self, documents, sources, chunks):
        if self.corpus_format == "v2":
            return build_manifest(
                documents,
                sources,
                chunks,
                schema_version=CORPUS_SCHEMA_VERSION_V2,
                corpus_version=CORPUS_VERSION_V2,
                generator_version=GENERATOR_VERSION_V2,
                chunker_version=getattr(self.chunker, "version", CHUNKER_VERSION_V2),
                include_extended_metadata=True,
            )
        return build_manifest(
            documents,
            sources,
            chunks,
            schema_version=CORPUS_SCHEMA_VERSION,
            corpus_version=CORPUS_VERSION,
            generator_version=GENERATOR_VERSION,
            chunker_version=getattr(self.chunker, "version", CHUNKER_VERSION),
            include_extended_metadata=False,
        )

    @staticmethod
    def _filter_documents(
        documents: list[KnowledgeDocument],
        *,
        include_draft: bool,
        include_deprecated: bool,
    ) -> list[KnowledgeDocument]:
        included = {KnowledgeDocumentStatus.ACTIVE}
        if include_draft:
            included.add(KnowledgeDocumentStatus.DRAFT)
        if include_deprecated:
            included.add(KnowledgeDocumentStatus.DEPRECATED)
        return [
            document
            for document in documents
            if document.metadata.status in included
        ]

    def _current_corpus(
        self,
        *,
        include_draft: bool = False,
        include_deprecated: bool = False,
    ) -> tuple[list[KnowledgeDocument], list[KnowledgeSource], list[KnowledgeChunk]]:
        all_documents, sources = self.loader.load()
        documents = self._filter_documents(
            all_documents,
            include_draft=include_draft,
            include_deprecated=include_deprecated,
        )
        chunks = self.chunker.chunk_documents(documents)
        self.validator.validate_loaded(documents, sources, chunks)
        return documents, sources, chunks

    def validate(self) -> CorpusManifest:
        documents, sources, chunks = self._current_corpus()
        manifest = self._build_manifest_for_format(documents, sources, chunks)
        self.validator.validate_manifest(manifest)
        if self.output_path.exists():
            existing = load_manifest(self.output_path)
            self.validator.validate_manifest(existing)
            if existing.root_hash != manifest.root_hash:
                raise KnowledgeValidationError(
                    "Existing corpus manifest is stale; rebuild it after reviewing "
                    "the corpus changes."
                )
        return manifest

    def build(
        self,
        *,
        dry_run: bool = False,
        force: bool = False,
        include_draft: bool = False,
        include_deprecated: bool = False,
    ) -> CorpusBuildResult:
        documents, sources, chunks = self._current_corpus(
            include_draft=include_draft,
            include_deprecated=include_deprecated,
        )
        manifest = self._build_manifest_for_format(documents, sources, chunks)
        self.validator.validate_manifest(manifest)
        relative_output = self.output_path.relative_to(
            self.paths.repository_root
        ).as_posix()
        if dry_run:
            return CorpusBuildResult(
                manifest=manifest,
                output_path=relative_output,
                written=False,
                unchanged=False,
                dry_run=True,
            )
        if self.output_path.exists():
            existing = load_manifest(self.output_path)
            self.validator.validate_manifest(existing)
            if existing.root_hash == manifest.root_hash:
                return CorpusBuildResult(
                    manifest=existing,
                    output_path=relative_output,
                    written=False,
                    unchanged=True,
                    dry_run=False,
                )
            if not force:
                raise KnowledgeBuildError(
                    "Corpus content differs from the existing manifest; use --force "
                    "to replace only the derived manifest."
                )
        write_manifest_atomic(self.output_path, manifest)
        return CorpusBuildResult(
            manifest=manifest,
            output_path=relative_output,
            written=True,
            unchanged=False,
            dry_run=False,
        )

    def list_documents(
        self,
        *,
        include_draft: bool = False,
        include_deprecated: bool = False,
    ) -> list[CorpusListItem]:
        documents, _, chunks = self._current_corpus(
            include_draft=include_draft,
            include_deprecated=include_deprecated,
        )
        chunk_count: dict[str, int] = {}
        for chunk in chunks:
            chunk_count[chunk.document_id] = chunk_count.get(chunk.document_id, 0) + 1
        return [
            CorpusListItem(
                document_id=document.metadata.document_id,
                title=document.metadata.title,
                category=document.metadata.category,
                status=document.metadata.status,
                knowledge_version=document.metadata.knowledge_version,
                source_id=document.metadata.source_id,
                chunk_count=chunk_count.get(document.metadata.document_id, 0),
                file_sha256=document.file_sha256,
            )
            for document in documents
        ]

    def inspect_document(
        self,
        document_id: str,
        *,
        include_draft: bool = False,
        include_deprecated: bool = False,
    ) -> dict[str, Any]:
        documents, _, chunks = self._current_corpus(
            include_draft=include_draft,
            include_deprecated=include_deprecated,
        )
        document = next(
            (
                item
                for item in documents
                if item.metadata.document_id == document_id
            ),
            None,
        )
        if document is None:
            raise KnowledgeNotFoundError(f"Document not found: {document_id}.")
        return {
            **document.metadata.model_dump(mode="json", exclude_none=True),
            "relative_path": document.relative_path,
            "file_sha256": document.file_sha256,
            "chunk_ids": [
                item.chunk_id for item in chunks if item.document_id == document_id
            ],
        }

    def public_catalog(self) -> list[dict[str, object]]:
        """Return only published corpus metadata, never repository paths or hashes."""

        self.validate()
        documents, sources, _ = self._current_corpus()
        source_by_id = {source.source_id: source for source in sources}
        items: list[dict[str, object]] = []
        today = date.today()
        for document in documents:
            source = source_by_id[document.metadata.source_id]
            if not is_document_admitted(document.metadata, as_of_date=today):
                continue
            if not is_source_admitted(source, require_public_redistribution=True):
                continue
            entry: dict[str, object] = {
                "document_key": document.metadata.document_id,
                "title": document.metadata.title,
                "category": document.metadata.category.value,
                "version": document.metadata.knowledge_version,
                "evidence_level": document.metadata.evidence_level.value,
                "source": source.title,
                "limitations": document.metadata.limitations,
            }
            if source.doi:
                entry["doi"] = source.doi
            if source.verification_status is not None:
                entry["verification_status"] = source.verification_status.value
            if source.redistribution_permission is not None:
                entry["redistribution_permission"] = source.redistribution_permission.value
            items.append(entry)
        return items

    def read_public_document(self, document_key: str) -> dict[str, object]:
        """Read one allowlisted active corpus document without exposing file metadata."""

        self.validate()
        documents, sources, _ = self._current_corpus()
        document = next(
            (item for item in documents if item.metadata.document_id == document_key), None
        )
        if document is None:
            raise KnowledgeNotFoundError("Published knowledge document was not found.")
        if not is_document_admitted(document.metadata, as_of_date=date.today()):
            raise KnowledgeNotFoundError("Published knowledge document is expired or revoked.")
        source_by_id = {source.source_id: source for source in sources}
        source = source_by_id[document.metadata.source_id]
        if not is_source_admitted(source, require_public_redistribution=True):
            raise KnowledgeNotFoundError("Published knowledge document is restricted or revoked.")
        payload: dict[str, object] = {
            "document_key": document.metadata.document_id,
            "title": document.metadata.title,
            "category": document.metadata.category.value,
            "version": document.metadata.knowledge_version,
            "evidence_level": document.metadata.evidence_level.value,
            "source": source.title,
            "content": document.body,
            "limitations": document.metadata.limitations,
        }
        if source.doi:
            payload["doi"] = source.doi
        if source.canonical_url:
            payload["canonical_url"] = source.canonical_url
        if source.verification_status is not None:
            payload["verification_status"] = source.verification_status.value
        return payload

    def inspect_chunk(
        self,
        chunk_id: str,
        *,
        include_draft: bool = False,
        include_deprecated: bool = False,
    ) -> KnowledgeChunk:
        _, _, chunks = self._current_corpus(
            include_draft=include_draft,
            include_deprecated=include_deprecated,
        )
        chunk = next((item for item in chunks if item.chunk_id == chunk_id), None)
        if chunk is None:
            raise KnowledgeNotFoundError(f"Chunk not found: {chunk_id}.")
        return chunk
