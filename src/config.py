"""Application configuration loaded from environment variables."""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings for API + rudi-rag pipeline."""

    app_name: str = Field(default="rag-backend")
    app_env: str = Field(default="dev")
    app_version: str = Field(default="0.1.0", alias="APP_VERSION")
    host: str = Field(default="0.0.0.0")
    port: int = Field(default=8000)
    log_level: str = Field(default="INFO")
    cors_origins: str = Field(default="http://localhost:3000", alias="CORS_ORIGINS")

    auth_jwks_url: str = Field(default="http://localhost:3000/api/auth/jwks", alias="AUTH_JWKS_URL")
    auth_issuer: str = Field(default="http://localhost:3000", alias="AUTH_ISSUER")
    auth_audience: str = Field(default="http://localhost:3000", alias="AUTH_AUDIENCE")

    database_url: str | None = Field(default=None, alias="DATABASE_URL")
    postgres_host: str = Field(default="localhost", alias="POSTGRES_HOST")
    postgres_port: int = Field(default=5432, alias="POSTGRES_PORT")
    postgres_db: str = Field(default="rag", alias="POSTGRES_DB")
    postgres_user: str = Field(default="postgres", alias="POSTGRES_USER")
    postgres_password: str = Field(default="postgres", alias="POSTGRES_PASSWORD")
    collection_name: str = Field(default="documents", alias="PGVECTOR_TABLE_NAME")

    openai_api_key: str = Field(default="", alias="OPENAI_API_KEY")
    openai_base_url: str | None = Field(default=None, alias="OPENAI_BASE_URL")
    embed_model: str = Field(default="BAAI/bge-m3", alias="EMBED_MODEL")
    embedding_dimensions: int = Field(default=1024, alias="EMBEDDING_DIMENSIONS")
    llm_model: str = Field(default="gpt-4o-mini", alias="LLM_MODEL")

    redis_host: str = Field(default="localhost", alias="REDIS_HOST")
    redis_port: int = Field(default=6379, alias="REDIS_PORT")
    redis_namespace: str = Field(default="rag", alias="REDIS_NAMESPACE")

    rerank_model: str = Field(default="BAAI/bge-reranker-large", alias="RERANK_MODEL")
    rerank_top_n: int = Field(default=5, alias="RERANK_TOP_N")
    rerank_max_candidates: int = Field(default=20, alias="RERANK_MAX_CANDIDATES")
    retrieval_top_k: int = Field(default=10, alias="RETRIEVAL_TOP_K")
    source_score_min: float = Field(default=0.15, alias="SOURCE_SCORE_MIN")
    ocr_profile: str = Field(default="balanced", alias="OCR_PROFILE")
    pdf_ingest_max_size_mb: int = Field(default=25, alias="PDF_INGEST_MAX_SIZE_MB")
    healthcheck_timeout_seconds: float = Field(default=2.0, alias="HEALTHCHECK_TIMEOUT_SECONDS")
    healthcheck_cache_ttl_seconds: float = Field(default=5.0, alias="HEALTHCHECK_CACHE_TTL_SECONDS")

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
        return (
            f"postgresql://{self.postgres_user}:{self.postgres_password}@"
            f"{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
