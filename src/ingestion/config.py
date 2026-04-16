"""Ingestion/query config shim matching rudi-rag layout."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from src.config import get_settings


@dataclass(frozen=True, slots=True)
class RAGConfig:
    data_dir: Path
    database_url: str
    bedrock_api_key: str | None
    aws_region: str
    embed_model: str
    embed_dim: int
    table_name: str
    llm_model: str
    redis_host: str
    redis_port: int
    redis_db: int
    redis_namespace: str
    ingest_queue_name: str
    ingest_job_timeout_seconds: int
    ingest_result_ttl_seconds: int
    ingest_failure_ttl_seconds: int
    ingest_retry_max: int
    rerank_model: str
    rerank_top_n: int
    similarity_top_k: int
    ocr_profile: str


def load_settings() -> RAGConfig:
    app = get_settings()
    return RAGConfig(
        data_dir=app.data_dir,
        database_url=app.postgres_dsn,
        bedrock_api_key=app.bedrock_api_key,
        aws_region=app.aws_region,
        embed_model=app.embed_model,
        embed_dim=app.embedding_dimensions,
        table_name=app.collection_name,
        llm_model=app.llm_model,
        redis_host=app.redis_host,
        redis_port=app.redis_port,
        redis_db=app.redis_db,
        redis_namespace=app.redis_namespace,
        ingest_queue_name=app.ingest_queue_name,
        ingest_job_timeout_seconds=app.ingest_job_timeout_seconds,
        ingest_result_ttl_seconds=app.ingest_result_ttl_seconds,
        ingest_failure_ttl_seconds=app.ingest_failure_ttl_seconds,
        ingest_retry_max=app.ingest_retry_max,
        rerank_model=app.rerank_model,
        rerank_top_n=app.rerank_top_n,
        similarity_top_k=app.retrieval_top_k,
        ocr_profile=app.ocr_profile,
    )


settings = load_settings()
