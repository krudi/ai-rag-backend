from functools import lru_cache
from pathlib import Path
from typing import Any

from docling.chunking import HybridChunker
from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import (
    PdfPipelineOptions,
    TesseractCliOcrOptions,
)
from docling.document_converter import DocumentConverter, PdfFormatOption
from docling_core.transforms.chunker.tokenizer.huggingface import HuggingFaceTokenizer
from llama_index.core import SimpleDirectoryReader
from llama_index.core.ingestion import DocstoreStrategy, IngestionPipeline
from llama_index.core.node_parser import SentenceSplitter
from llama_index.core.storage.docstore import SimpleDocumentStore
from llama_index.embeddings.huggingface import HuggingFaceEmbedding
from llama_index.node_parser.docling import DoclingNodeParser
from llama_index.readers.docling import DoclingReader
from llama_index.storage.docstore.redis import RedisDocumentStore
from llama_index.vector_stores.postgres import PGVectorStore
from redis import Redis
from sqlalchemy import make_url

from src.ingestion.config import settings
from src.tenancy import tenant_storage


def resolve_docstore_namespace(
    namespace: str | None = None,
    table_name: str | None = None,
) -> str:
    """Build the Redis docstore namespace for a single vector table."""
    base_namespace = (namespace or settings.redis_namespace).strip(":")
    collection = (table_name or settings.table_name).strip(":")
    return f"{base_namespace}:{collection}"


def build_docstore(namespace: str | None = None) -> RedisDocumentStore:
    return RedisDocumentStore.from_host_and_port(
        host=settings.redis_host,
        port=settings.redis_port,
        namespace=namespace or resolve_docstore_namespace(),
    )


def reset_stores(
    organization_id: str,
    table_name: str | None = None,
    redis_namespace: str | None = None,
) -> None:
    """Clear one organization's vector and docstore data before a full reingest."""
    storage = tenant_storage(organization_id, settings.table_name, settings.redis_namespace)
    resolved_table_name = table_name or storage.table_name
    resolved_redis_namespace = redis_namespace or storage.redis_namespace
    build_vector_store(table_name=resolved_table_name).clear()

    namespace = resolved_redis_namespace
    redis = Redis(
        host=settings.redis_host,
        port=settings.redis_port,
        db=settings.redis_db,
    )
    keys = list(redis.scan_iter(match=f"{namespace}/*"))
    if keys:
        redis.delete(*keys)


def build_vector_store(table_name: str | None = None) -> PGVectorStore:
    url = make_url(settings.database_url)
    # Use rendered connection strings so reserved characters in credentials
    # stay URL-escaped and are not reassembled unsafely downstream.
    sync_connection = url.set(drivername="postgresql+psycopg2").render_as_string(
        hide_password=False
    )
    async_connection = url.set(drivername="postgresql+asyncpg").render_as_string(
        hide_password=False
    )
    return PGVectorStore.from_params(
        connection_string=sync_connection,
        async_connection_string=async_connection,
        table_name=(table_name or settings.table_name),
        embed_dim=settings.embed_dim,
    )


def _build_pdf_pipeline_options() -> PdfPipelineOptions:
    """Return high-quality Docling PDF options, prioritizing OCR accuracy over speed."""
    options = PdfPipelineOptions()
    options.do_ocr = True
    options.ocr_options = TesseractCliOcrOptions(lang=["deu", "eng", "pol"])
    options.force_backend_text = False
    options.images_scale = 2.0
    return options


def _build_docling_reader() -> DoclingReader:
    converter = DocumentConverter(
        format_options={
            InputFormat.PDF: PdfFormatOption(
                pipeline_options=_build_pdf_pipeline_options(),
            )
        }
    )
    return DoclingReader(export_type=DoclingReader.ExportType.JSON, doc_converter=converter)


def load_documents(data_dir: Path) -> list[Any]:
    reader = _build_docling_reader()
    dir_reader = SimpleDirectoryReader(
        input_dir=str(data_dir),
        file_extractor={".pdf": reader},
        recursive=True,
    )
    return dir_reader.load_data(show_progress=True)


def load_pdf_document(pdf_path: Path) -> list[Any]:
    reader = _build_docling_reader()
    file_reader = SimpleDirectoryReader(
        input_files=[str(pdf_path)],
        file_extractor={".pdf": reader},
    )
    return file_reader.load_data(show_progress=False)


def list_pdf_files(data_dir: Path) -> list[Path]:
    return sorted(data_dir.rglob("*.pdf"))


@lru_cache(maxsize=1)
def build_embed_model() -> HuggingFaceEmbedding:
    """Build and cache embedding model to avoid reloading on every request."""
    return HuggingFaceEmbedding(model_name=settings.embed_model)


def build_pipeline(vector_store: PGVectorStore) -> IngestionPipeline:
    hf_tokenizer = HuggingFaceTokenizer.from_pretrained(
        model_name=settings.embed_model,
        max_tokens=512,
    )
    chunker = HybridChunker(
        tokenizer=hf_tokenizer,
        merge_peers=True,
    )
    return IngestionPipeline(
        transformations=[
            DoclingNodeParser(chunker=chunker),
            build_embed_model(),
        ],
        vector_store=vector_store,
        docstore=SimpleDocumentStore(),
        docstore_strategy=DocstoreStrategy.UPSERTS,
    )


def build_fallback_pipeline(vector_store: PGVectorStore) -> IngestionPipeline:
    """Fallback chunker for documents where Docling node parsing yields zero nodes."""
    return IngestionPipeline(
        transformations=[
            SentenceSplitter(chunk_size=1024, chunk_overlap=120),
            build_embed_model(),
        ],
        vector_store=vector_store,
        docstore=SimpleDocumentStore(),
        docstore_strategy=DocstoreStrategy.UPSERTS,
    )


def _store_documents(
    documents: list[Any],
    organization_id: str,
    table_name: str | None = None,
    redis_namespace: str | None = None,
) -> int:
    if not documents:
        return 0

    storage = tenant_storage(organization_id, settings.table_name, settings.redis_namespace)
    resolved_table_name = table_name or storage.table_name
    resolved_redis_namespace = redis_namespace or storage.redis_namespace
    for document in documents:
        document.metadata = {
            **dict(document.metadata or {}),
            "organization_id": organization_id,
        }

    vector_store = build_vector_store(table_name=resolved_table_name)
    pipeline = build_pipeline(vector_store)
    fallback_pipeline = build_fallback_pipeline(vector_store)

    nodes: list[Any] = []
    for document in documents:
        primary_nodes = pipeline.run(documents=[document], show_progress=False)
        if primary_nodes:
            nodes.extend(primary_nodes)
            continue

        # Some PDFs are parsed into plain text but produce no Docling nodes.
        # Fall back to sentence-based splitting to avoid silently dropping files.
        fallback_nodes = fallback_pipeline.run(documents=[document], show_progress=False)
        nodes.extend(fallback_nodes)

    docstore = build_docstore(namespace=resolved_redis_namespace)
    docstore.add_documents(nodes)

    return len(nodes)


def process_pdf(
    pdf_path: Path,
    organization_id: str,
    table_name: str | None = None,
    redis_namespace: str | None = None,
) -> int:
    print(f"Processing PDF: {pdf_path}")
    documents = load_pdf_document(pdf_path)
    node_count = _store_documents(
        documents,
        organization_id=organization_id,
        table_name=table_name,
        redis_namespace=redis_namespace,
    )
    print(f"Ingested {node_count} node(s) for {pdf_path}.")
    return node_count


def run(
    data_dir: Path,
    organization_id: str,
    table_name: str | None = None,
    redis_namespace: str | None = None,
) -> int:
    documents = load_documents(data_dir)
    return _store_documents(
        documents,
        organization_id=organization_id,
        table_name=table_name,
        redis_namespace=redis_namespace,
    )
