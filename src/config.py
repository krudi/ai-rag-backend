"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from urllib.parse import quote

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings for API + rudi-rag pipeline."""

    app_name: str = Field(default="ai-rag-backend", alias="APP_NAME")
    app_version: str = Field(default="0.1.0", alias="APP_VERSION")
    log_level: str = Field(default="INFO", alias="APP_LOG_LEVEL")
    host: str = Field(
        default="0.0.0.0",
        validation_alias=AliasChoices("APP_HOST", "HOST"),
    )
    port: int = Field(default=8000, validation_alias=AliasChoices("APP_PORT", "PORT"))
    warmup_retriever: bool = Field(default=True, alias="WARMUP_RETRIEVER")
    rag_jwks_url: str | None = Field(default=None, alias="RAG_JWKS_URL")
    rag_jwt_issuer: str | None = Field(default=None, alias="RAG_JWT_ISSUER")
    rag_jwt_audience: str = Field(default="ai-rag-backend", alias="RAG_JWT_AUDIENCE")
    data_dir: Path = Field(default=Path("data"), alias="INGEST_DATA_DIR")

    database_url: str | None = Field(
        default=None,
        validation_alias=AliasChoices("PGVECTOR_DATABASE_URL", "DATABASE_URL"),
    )
    postgres_host: str = Field(default="localhost", alias="POSTGRES_HOST")
    postgres_port: int = Field(default=5433, alias="POSTGRES_PORT")
    postgres_db: str = Field(default="ai_rag_backend_db", alias="POSTGRES_DB")
    postgres_user: str = Field(default="ai_rag_backend", alias="POSTGRES_USER")
    postgres_password: str = Field(default="postgres", alias="POSTGRES_PASSWORD")
    collection_name: str = Field(default="documents", alias="PGVECTOR_TABLE_NAME")

    embed_model: str = Field(
        default="BAAI/bge-m3",
        validation_alias=AliasChoices("EMBEDDING_MODEL", "EMBED_MODEL"),
    )
    embedding_dimensions: int = Field(default=1024, alias="EMBEDDING_DIMENSIONS")

    redis_host: str = Field(default="localhost", alias="REDIS_HOST")
    redis_port: int = Field(default=6379, alias="REDIS_PORT")
    redis_db: int = Field(default=0, alias="REDIS_DB")
    redis_namespace: str = Field(default="rag", alias="REDIS_NAMESPACE")
    ingest_queue_name: str = Field(default="ingestion", alias="INGEST_QUEUE_NAME")
    ingest_job_timeout_seconds: int = Field(default=1800, alias="INGEST_JOB_TIMEOUT_SECONDS")
    ingest_result_ttl_seconds: int = Field(default=3600, alias="INGEST_RESULT_TTL_SECONDS")
    ingest_failure_ttl_seconds: int = Field(default=86400, alias="INGEST_FAILURE_TTL_SECONDS")
    ingest_retry_max: int = Field(default=3, alias="INGEST_RETRY_MAX")

    rerank_model: str = Field(
        default="BAAI/bge-reranker-large",
        validation_alias=AliasChoices("RERANKING_MODEL", "RERANK_MODEL"),
    )
    rerank_top_n: int = Field(
        default=5,
        validation_alias=AliasChoices("RERANKING_TOP_N", "RERANK_TOP_N"),
    )
    retrieval_top_k: int = Field(default=10, alias="RETRIEVAL_TOP_K")
    retrieval_min_score: float | None = Field(default=None, alias="RETRIEVAL_MIN_SCORE")
    max_query_length: int = Field(default=2000, alias="MAX_QUERY_LENGTH", ge=1, le=20000)

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
        populate_by_name=True,
    )

    @property
    def postgres_dsn(self) -> str:
        if self.database_url:
            return self.database_url
        user = quote(self.postgres_user, safe="")
        password = quote(self.postgres_password, safe="")
        return (
            f"postgresql://{user}:{password}@"
            f"{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
