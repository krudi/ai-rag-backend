"""Ingestion/query config shim matching rudi-rag layout."""

from __future__ import annotations

from dataclasses import dataclass

from src.config import get_settings


@dataclass(frozen=True, slots=True)
class RAGConfig:
    database_url: str
    openai_api_key: str
    openai_base_url: str | None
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
        openai_api_key=app.openai_api_key,
        openai_base_url=app.openai_base_url,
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
