"""Parser/chunker helpers for ingestion workflows."""

from __future__ import annotations

from pathlib import Path

from docling.document_converter import DocumentConverter
from docling_core.transforms.chunker.hybrid_chunker import HybridChunker
from docling_core.transforms.chunker.tokenizer.huggingface import HuggingFaceTokenizer
from llama_index.core.schema import TextNode

from src.config import Settings
from src.ingestion.metadata import ExtractedMetadata, MetadataExtractor


def build_parser_components(
    settings: Settings,
) -> tuple[DocumentConverter, HybridChunker, MetadataExtractor]:
    return (
        DocumentConverter(),
        HybridChunker(
            tokenizer=HuggingFaceTokenizer.from_pretrained(
                settings.chunk_tokenizer_model,
                max_tokens=settings.chunk_size_tokens,
            ),
        ),
        MetadataExtractor(
            base_url=settings.ollama_base_url,
            model=settings.ollama_model,
        ),
    )


def parse_file(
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
        headings = list(getattr(chunk.meta, "headings", None) or [])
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


def apply_metadata(nodes: list[TextNode], extracted: ExtractedMetadata) -> None:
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
