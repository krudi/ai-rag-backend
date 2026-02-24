"""Ingestion/query config shim matching rudi-rag layout."""

from __future__ import annotations

from dataclasses import dataclass

from src.config import get_settings


@dataclass(frozen=True, slots=True)
class RAGConfig:
    database_url: str
    llm_base_url: str
    llm_request_timeout_seconds: float
    embed_model: str
    embed_dim: int
    table_name: str
    llm_model: str
    redis_host: str
    redis_port: int
    redis_namespace: str
    rerank_model: str
    rerank_top_n: int
    rerank_max_candidates: int
    similarity_top_k: int
    ocr_profile: str


def load_settings() -> RAGConfig:
    app = get_settings()
    return RAGConfig(
        database_url=app.postgres_dsn,
        llm_base_url=app.llm_base_url,
        llm_request_timeout_seconds=app.llm_request_timeout_seconds,
        embed_model=app.embed_model,
        embed_dim=app.embedding_dimensions,
        table_name=app.collection_name,
        llm_model=app.llm_model,
        redis_host=app.redis_host,
        redis_port=app.redis_port,
        redis_namespace=app.redis_namespace,
        rerank_model=app.rerank_model,
        rerank_top_n=app.rerank_top_n,
        rerank_max_candidates=app.rerank_max_candidates,
        similarity_top_k=app.retrieval_top_k,
        ocr_profile=app.ocr_profile,
    )


settings = load_settings()
