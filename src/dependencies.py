"""Dependency wiring for FastAPI handlers."""

from __future__ import annotations

from functools import lru_cache

from src.clients import OllamaEmbedder, PostgresVectorStore
from src.config import Settings, get_settings
from src.ingestion.jobs import IngestionJobManager
from src.ingestion.service import IngestionService
from src.retrieval.rag_pipeline import RagPipeline
from src.retrieval.reranker import OllamaReranker
from src.retrieval.retriever import Retriever


@lru_cache(maxsize=1)
def get_embedder() -> OllamaEmbedder:
    """Return singleton embedder."""

    settings = get_settings()
    return OllamaEmbedder(
        base_url=settings.ollama_base_url,
        model=settings.ollama_embed_model,
        batch_size=settings.embedding_batch_size,
    )


@lru_cache(maxsize=1)
def get_vector_store() -> PostgresVectorStore:
    """Return singleton PostgreSQL vector store."""

    settings = get_settings()
    return PostgresVectorStore(
        host=settings.postgres_host,
        port=settings.postgres_port,
        database=settings.postgres_db,
        user=settings.postgres_user,
        password=settings.postgres_password,
        schema_name=settings.postgres_schema,
        table_name=settings.collection_name,
        embed_dim=settings.embedding_dimensions,
        embed_model=get_embedder().model_client,
    )


@lru_cache(maxsize=1)
def get_retriever() -> Retriever:
    """Return singleton retriever."""

    settings = get_settings()
    return Retriever(
        vector_store=get_vector_store(),
        cache_ttl_seconds=settings.query_cache_ttl_seconds,
        cache_max_size=settings.query_cache_max_size,
        hybrid_enabled=settings.retrieval_hybrid_enabled,
        bm25_top_k=settings.retrieval_bm25_top_k,
    )


@lru_cache(maxsize=1)
def get_ingestion_service() -> IngestionService:
    """Return singleton ingestion service."""

    return IngestionService(
        settings=get_settings(),
        vector_store=get_vector_store(),
    )


@lru_cache(maxsize=1)
def get_rag_pipeline() -> RagPipeline:
    """Return singleton RAG pipeline."""

    settings = get_settings()
    return RagPipeline(
        base_url=settings.ollama_base_url,
        model=settings.ollama_model,
        retriever=get_retriever(),
        retrieval_candidate_multiplier=settings.retrieval_candidate_multiplier,
        retrieval_min_score=settings.retrieval_min_score,
        reranker=OllamaReranker(
            base_url=settings.ollama_base_url,
            model=settings.ollama_model,
            enabled=settings.rerank_enabled,
            top_n=settings.rerank_top_n,
            timeout_seconds=settings.service_timeout_seconds,
        ),
        max_context_chars=settings.max_context_chars,
        history_max_turns=settings.history_max_turns,
        timeout_seconds=settings.service_timeout_seconds,
        max_retries=settings.service_max_retries,
        retry_base_delay_ms=settings.service_retry_base_delay_ms,
    )


@lru_cache(maxsize=1)
def get_ingestion_job_manager() -> IngestionJobManager:
    """Return singleton background ingestion job manager."""

    settings = get_settings()
    return IngestionJobManager(max_history=settings.ingestion_jobs_max_history)


def app_settings() -> Settings:
    """FastAPI dependency for settings."""

    return get_settings()
