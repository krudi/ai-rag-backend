"""Ingestion service for Markdown/PDF documents with LlamaIndex + pgvector."""

from __future__ import annotations

import base64
import hashlib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile

from llama_index.core.schema import TextNode

from src.config import Settings
from src.ingestion.loader import DocumentLoader
from src.ingestion.parsing import apply_metadata, build_parser_components, parse_file
from src.ingestion.planning import (
    build_plan_from_state,
    filter_high_signal_nodes,
    plan_folder_ingestion,
)
from src.ingestion.state import IngestionStateStore
from src.models.schemas import IngestResponse, PdfIngestResponse
from src.vectorstore.postgres_client import PostgresVectorStore

ProgressCallback = Callable[[str], None]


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
        converter, chunker, metadata_extractor = build_parser_components(self.settings)

        plan = plan_folder_ingestion(loader, self.settings.ingestion_max_files_per_job)
        if not plan.all_paths:
            raise FileNotFoundError("No supported files found (.md, .markdown, .pdf)")
        callback(f"Discovered {len(plan.all_paths)} files")
        plan = await build_plan_from_state(
            plan=plan,
            callback=callback,
            state_store=state_store,
            max_file_size_mb=self.settings.ingestion_max_file_size_mb,
        )

        if plan.removed_paths:
            await self.vector_store.delete_by_file_paths(
                plan.removed_paths, collection_name=target_collection
            )
            callback(f"Removed stale vectors for {len(plan.removed_paths)} deleted files")

        if not plan.changed_paths:
            callback("No changed files detected, skipping embeddings")
            await state_store.save(plan.current_hashes)
            return self._build_ingest_response(
                files_discovered=len(plan.all_paths),
                files_changed_or_new=0,
                files_deleted_from_index=len(plan.removed_paths),
                files_skipped_unchanged=len(plan.all_paths),
                sections_parsed=0,
                chunks_created=0,
                chunks_filtered_out=0,
                points_upserted=0,
            )

        parsed_chunks: list[TextNode] = []
        raw_sections = 0
        for idx, file_path in enumerate(plan.changed_paths, start=1):
            callback(f"Parsing {idx}/{len(plan.changed_paths)}: {file_path.name}")
            file_nodes = parse_file(
                file_path,
                converter=converter,
                chunker=chunker,
            )
            if file_nodes:
                extracted = await metadata_extractor.extract(
                    "\n".join(node.get_content() for node in file_nodes)
                )
                apply_metadata(file_nodes, extracted)
            raw_sections += len(file_nodes)
            parsed_chunks.extend(file_nodes)

        if not parsed_chunks:
            await state_store.save(plan.current_hashes)
            return self._build_ingest_response(
                files_discovered=len(plan.all_paths),
                files_changed_or_new=len(plan.changed_paths),
                files_deleted_from_index=len(plan.removed_paths),
                files_skipped_unchanged=len(plan.all_paths) - len(plan.changed_paths),
                sections_parsed=0,
                chunks_created=0,
                chunks_filtered_out=0,
                points_upserted=0,
            )

        changed_absolute_paths = [str(path.resolve()) for path in plan.changed_paths]
        await self.vector_store.delete_by_file_paths(
            changed_absolute_paths, collection_name=target_collection
        )

        filtered_nodes = filter_high_signal_nodes(
            parsed_chunks,
            min_chars=self.settings.min_chunk_chars,
            min_alpha_ratio=self.settings.min_alpha_ratio,
        )
        filtered_out = len(parsed_chunks) - len(filtered_nodes)
        if not filtered_nodes:
            callback("No high-signal chunks produced from changed files")
            await state_store.save(plan.current_hashes)
            return self._build_ingest_response(
                files_discovered=len(plan.all_paths),
                files_changed_or_new=len(plan.changed_paths),
                files_deleted_from_index=len(plan.removed_paths),
                files_skipped_unchanged=len(plan.all_paths) - len(plan.changed_paths),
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
        await state_store.save(plan.current_hashes)

        return self._build_ingest_response(
            files_discovered=len(plan.all_paths),
            files_changed_or_new=len(plan.changed_paths),
            files_deleted_from_index=len(plan.removed_paths),
            files_skipped_unchanged=len(plan.all_paths) - len(plan.changed_paths),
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
        converter, chunker, metadata_extractor = build_parser_components(self.settings)

        with NamedTemporaryFile(suffix=".pdf", delete=True) as temp_file:
            temp_file.write(file_bytes)
            temp_file.flush()
            nodes = parse_file(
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
            apply_metadata(nodes, extracted)

        filtered_nodes = filter_high_signal_nodes(
            nodes,
            min_chars=self.settings.min_chunk_chars,
            min_alpha_ratio=self.settings.min_alpha_ratio,
        )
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
    def _build_ingest_response(
        *,
        files_discovered: int,
        files_changed_or_new: int,
        files_deleted_from_index: int,
        files_skipped_unchanged: int,
        sections_parsed: int,
        chunks_created: int,
        chunks_filtered_out: int,
        points_upserted: int,
    ) -> IngestResponse:
        return IngestResponse(
            files_discovered=files_discovered,
            files_changed_or_new=files_changed_or_new,
            files_deleted_from_index=files_deleted_from_index,
            files_skipped_unchanged=files_skipped_unchanged,
            sections_parsed=sections_parsed,
            chunks_created=chunks_created,
            chunks_filtered_out=chunks_filtered_out,
            points_upserted=points_upserted,
        )
