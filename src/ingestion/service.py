"""Ingestion service for Markdown/PDF documents with LlamaIndex + pgvector."""

from __future__ import annotations

import base64
import hashlib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile

from docling.document_converter import DocumentConverter
from docling_core.transforms.chunker.hybrid_chunker import HybridChunker
from llama_index.core.schema import TextNode

from src.config import Settings
from src.ingestion.loader import DocumentLoader
from src.ingestion.metadata import ExtractedMetadata, MetadataExtractor
from src.ingestion.state import IngestionStateStore, compute_file_hash
from src.models.schemas import IngestResponse, PdfIngestResponse
from src.vectorstore.postgres_client import PostgresVectorStore

ProgressCallback = Callable[[str], None]


def _is_high_signal_text(text: str, min_chars: int, min_alpha_ratio: float) -> bool:
    stripped = text.strip()
    if len(stripped) < min_chars:
        return False
    letters = sum(1 for ch in stripped if ch.isalpha())
    chars = sum(1 for ch in stripped if not ch.isspace())
    if chars == 0:
        return False
    return (letters / chars) >= min_alpha_ratio


@dataclass(slots=True)
class IngestionService:
    """Incremental ingest orchestration."""

    settings: Settings
    vector_store: PostgresVectorStore

    async def ingest_folder(
        self,
        folder_path: str,
        progress: ProgressCallback | None = None,
        collection_name: str | None = None,
    ) -> IngestResponse:
        callback = progress or (lambda _: None)
        target_collection = self._resolve_collection(collection_name)
        state_store = IngestionStateStore(
            settings=self.settings,
            collection_name=target_collection,
        )
        return await self._ingest_folder_with_state(
            folder_path=folder_path,
            callback=callback,
            target_collection=target_collection,
            state_store=state_store,
        )

    async def _ingest_folder_with_state(
        self,
        *,
        folder_path: str,
        callback: ProgressCallback,
        target_collection: str,
        state_store: IngestionStateStore,
    ) -> IngestResponse:
        loader = DocumentLoader(folder_path, patterns=("*.md", "*.markdown", "*.pdf"))
        converter = DocumentConverter()
        metadata_extractor = MetadataExtractor(
            base_url=self.settings.ollama_base_url,
            model=self.settings.ollama_model,
        )
        chunker = HybridChunker(
            tokenizer=self.settings.chunk_tokenizer_model,
            max_tokens=self.settings.chunk_size_tokens,
        )

        all_paths = loader.load_paths()
        if not all_paths:
            raise FileNotFoundError("No supported files found (.md, .markdown, .pdf)")
        if len(all_paths) > self.settings.ingestion_max_files_per_job:
            raise ValueError(
                f"Too many files for one ingest job ({len(all_paths)} > {self.settings.ingestion_max_files_per_job})"
            )

        callback(f"Discovered {len(all_paths)} files")
        previous_state = await state_store.load()
        current_hashes: dict[str, str] = {}
        changed_paths: list[Path] = []

        max_bytes = self.settings.ingestion_max_file_size_mb * 1024 * 1024
        for path in all_paths:
            file_size = path.stat().st_size
            if file_size > max_bytes:
                callback(f"Skipping oversized file: {path.name} ({file_size} bytes)")
                continue
            absolute = str(path.resolve())
            file_hash = compute_file_hash(path)
            current_hashes[absolute] = file_hash
            if previous_state.get(absolute) != file_hash:
                changed_paths.append(path)

        removed_paths = sorted(set(previous_state.keys()) - set(current_hashes.keys()))
        if removed_paths:
            await self.vector_store.delete_by_file_paths(
                removed_paths, collection_name=target_collection
            )
            callback(f"Removed stale vectors for {len(removed_paths)} deleted files")

        if not changed_paths:
            callback("No changed files detected, skipping embeddings")
            await state_store.save(current_hashes)
            return IngestResponse(
                files_discovered=len(all_paths),
                files_changed_or_new=0,
                files_deleted_from_index=len(removed_paths),
                files_skipped_unchanged=len(all_paths),
                sections_parsed=0,
                chunks_created=0,
                chunks_filtered_out=0,
                points_upserted=0,
            )

        parsed_chunks: list[TextNode] = []
        raw_sections = 0
        for idx, file_path in enumerate(changed_paths, start=1):
            callback(f"Parsing {idx}/{len(changed_paths)}: {file_path.name}")
            file_nodes = self._parse_file(
                file_path,
                converter=converter,
                chunker=chunker,
            )
            if file_nodes:
                extracted = await metadata_extractor.extract(
                    "\n".join(node.get_content() for node in file_nodes)
                )
                self._apply_metadata(file_nodes, extracted)
            raw_sections += len(file_nodes)
            parsed_chunks.extend(file_nodes)

        if not parsed_chunks:
            await state_store.save(current_hashes)
            return IngestResponse(
                files_discovered=len(all_paths),
                files_changed_or_new=len(changed_paths),
                files_deleted_from_index=len(removed_paths),
                files_skipped_unchanged=len(all_paths) - len(changed_paths),
                sections_parsed=0,
                chunks_created=0,
                chunks_filtered_out=0,
                points_upserted=0,
            )

        for changed in changed_paths:
            await self.vector_store.delete_by_file_paths(
                [str(changed.resolve())], collection_name=target_collection
            )

        filtered_nodes = [
            node
            for node in parsed_chunks
            if _is_high_signal_text(
                node.get_content(),
                min_chars=self.settings.min_chunk_chars,
                min_alpha_ratio=self.settings.min_alpha_ratio,
            )
        ]
        filtered_out = len(parsed_chunks) - len(filtered_nodes)
        if not filtered_nodes:
            callback("No high-signal chunks produced from changed files")
            await state_store.save(current_hashes)
            return IngestResponse(
                files_discovered=len(all_paths),
                files_changed_or_new=len(changed_paths),
                files_deleted_from_index=len(removed_paths),
                files_skipped_unchanged=len(all_paths) - len(changed_paths),
                sections_parsed=raw_sections,
                chunks_created=0,
                chunks_filtered_out=filtered_out,
                points_upserted=0,
            )

        callback(f"Embedding/indexing {len(filtered_nodes)} chunks")
        await self.vector_store.ensure_collection(
            vector_size=self.settings.embedding_dimensions,
            collection_name=target_collection,
        )
        index = self.vector_store.get_index(target_collection)
        index.insert_nodes(filtered_nodes)
        await state_store.save(current_hashes)

        return IngestResponse(
            files_discovered=len(all_paths),
            files_changed_or_new=len(changed_paths),
            files_deleted_from_index=len(removed_paths),
            files_skipped_unchanged=len(all_paths) - len(changed_paths),
            sections_parsed=raw_sections,
            chunks_created=len(filtered_nodes),
            chunks_filtered_out=filtered_out,
            points_upserted=len(filtered_nodes),
        )

    async def ingest_pdf(
        self,
        file_name: str,
        file_content_base64: str,
        collection_name: str | None = None,
    ) -> PdfIngestResponse:
        """Ingest a single PDF supplied as base64 payload."""

        target_collection = self._resolve_collection(collection_name)
        file_bytes = self._decode_pdf_bytes(file_content_base64)
        max_size_bytes = self.settings.pdf_ingest_max_size_mb * 1024 * 1024
        if len(file_bytes) > max_size_bytes:
            raise ValueError(
                f"PDF file too large ({len(file_bytes)} bytes > {max_size_bytes} bytes limit)"
            )

        normalized_name = Path(file_name).name.strip()
        if not normalized_name.lower().endswith(".pdf"):
            raise ValueError("PDF ingest requires file_name ending with .pdf")

        stable_file_path = f"pdf://{normalized_name}"
        converter = DocumentConverter()
        chunker = HybridChunker(
            tokenizer=self.settings.chunk_tokenizer_model,
            max_tokens=self.settings.chunk_size_tokens,
        )
        metadata_extractor = MetadataExtractor(
            base_url=self.settings.ollama_base_url,
            model=self.settings.ollama_model,
        )

        with NamedTemporaryFile(suffix=".pdf", delete=True) as temp_file:
            temp_file.write(file_bytes)
            temp_file.flush()
            nodes = self._parse_file(
                Path(temp_file.name),
                converter=converter,
                chunker=chunker,
                stable_file_name=normalized_name,
                stable_file_path=stable_file_path,
            )
        if nodes:
            extracted = await metadata_extractor.extract(
                "\n".join(node.get_content() for node in nodes)
            )
            self._apply_metadata(nodes, extracted)

        filtered_nodes = [
            node
            for node in nodes
            if _is_high_signal_text(
                node.get_content(),
                min_chars=self.settings.min_chunk_chars,
                min_alpha_ratio=self.settings.min_alpha_ratio,
            )
        ]
        if not filtered_nodes:
            raise ValueError("PDF produced no high-signal chunks")

        await self.vector_store.ensure_collection(
            vector_size=self.settings.embedding_dimensions,
            collection_name=target_collection,
        )
        await self.vector_store.delete_by_file_paths(
            [stable_file_path], collection_name=target_collection
        )
        index = self.vector_store.get_index(target_collection)
        index.insert_nodes(filtered_nodes)

        doc_hash = hashlib.sha256(file_bytes).hexdigest()
        return PdfIngestResponse(
            file_name=normalized_name,
            doc_hash=doc_hash,
            total_chunks=len(filtered_nodes),
            new_chunks_indexed=len(filtered_nodes),
            collection_name=target_collection,
        )

    @staticmethod
    def _decode_pdf_bytes(file_content_base64: str) -> bytes:
        try:
            return base64.b64decode(file_content_base64, validate=True)
        except Exception as exc:
            raise ValueError("file_content_base64 is not valid base64") from exc

    def _resolve_collection(self, collection_name: str | None) -> str:
        candidate = (collection_name or "").strip()
        return candidate or self.settings.collection_name

    @staticmethod
    def _parse_file(
        file_path: Path,
        *,
        converter: DocumentConverter,
        chunker: HybridChunker,
        stable_file_name: str | None = None,
        stable_file_path: str | None = None,
    ) -> list[TextNode]:
        suffix = file_path.suffix.lower()
        if suffix not in {".md", ".markdown", ".pdf"}:
            return []

        resolved_path = stable_file_path or str(file_path.resolve())
        file_name = stable_file_name or file_path.name

        conversion = converter.convert(str(file_path))
        chunks = list(chunker.chunk(conversion.document))

        nodes: list[TextNode] = []
        for idx, chunk in enumerate(chunks, start=1):
            text = chunk.text.strip()
            if not text:
                continue
            headings = list(chunk.meta.headings or [])
            nodes.append(
                TextNode(
                    id_=f"{resolved_path}:{idx}",
                    text=text,
                    metadata={
                        "file_name": file_name,
                        "file_path": resolved_path,
                        "headings": headings or ["Docling Extract"],
                    },
                )
            )

        return nodes

    @staticmethod
    def _apply_metadata(nodes: list[TextNode], extracted: ExtractedMetadata) -> None:
        for node in nodes:
            node.metadata.update(
                {
                    "language": extracted.language,
                    "keywords": extracted.keywords,
                    "document_type": extracted.document_type,
                    "author": extracted.author or "",
                    "department": extracted.department or "",
                    "confidentiality": extracted.confidentiality,
                }
            )
