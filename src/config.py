"""Application configuration loaded from environment variables."""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings for the RAG backend."""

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

    ollama_base_url: str = Field(default="http://localhost:11434", alias="OLLAMA_BASE_URL")
    ollama_model: str = Field(default="qwen2.5:3b", alias="OLLAMA_MODEL")
    ollama_embed_model: str = Field(default="nomic-embed-text", alias="OLLAMA_EMBED_MODEL")

    postgres_host: str = Field(default="localhost", alias="POSTGRES_HOST")
    postgres_port: int = Field(default=5432, alias="POSTGRES_PORT")
    postgres_db: str = Field(default="rag", alias="POSTGRES_DB")
    postgres_user: str = Field(default="postgres", alias="POSTGRES_USER")
    postgres_password: str = Field(default="postgres", alias="POSTGRES_PASSWORD")
    postgres_schema: str = Field(default="public", alias="POSTGRES_SCHEMA")
    collection_name: str = Field(default="rag_chunks", alias="PGVECTOR_TABLE_NAME")
    embedding_dimensions: int = Field(default=768, alias="EMBEDDING_DIMENSIONS")

    chunk_size_tokens: int = Field(default=350, alias="CHUNK_SIZE_TOKENS")
    chunk_tokenizer_model: str = Field(
        default="sentence-transformers/all-MiniLM-L6-v2",
        alias="CHUNK_TOKENIZER_MODEL",
    )
    embedding_batch_size: int = Field(default=32, alias="EMBEDDING_BATCH_SIZE")
    retrieval_top_k: int = Field(default=3, alias="RETRIEVAL_TOP_K")
    retrieval_candidate_multiplier: int = Field(default=3, alias="RETRIEVAL_CANDIDATE_MULTIPLIER")
    retrieval_hybrid_enabled: bool = Field(default=True, alias="RETRIEVAL_HYBRID_ENABLED")
    retrieval_bm25_top_k: int = Field(default=8, alias="RETRIEVAL_BM25_TOP_K")
    retrieval_min_score: float = Field(default=0.15, alias="RETRIEVAL_MIN_SCORE")
    rerank_enabled: bool = Field(default=True, alias="RERANK_ENABLED")
    rerank_top_n: int = Field(default=8, alias="RERANK_TOP_N")
    max_context_chars: int = Field(default=8000, alias="MAX_CONTEXT_CHARS")
    history_max_turns: int = Field(default=6, alias="HISTORY_MAX_TURNS")
    query_cache_ttl_seconds: int = Field(default=60, alias="QUERY_CACHE_TTL_SECONDS")
    query_cache_max_size: int = Field(default=512, alias="QUERY_CACHE_MAX_SIZE")
    service_timeout_seconds: float = Field(default=60.0, alias="SERVICE_TIMEOUT_SECONDS")
    service_max_retries: int = Field(default=2, alias="SERVICE_MAX_RETRIES")
    service_retry_base_delay_ms: int = Field(default=250, alias="SERVICE_RETRY_BASE_DELAY_MS")

    ingestion_state_table: str = Field(
        default="ingestion_file_state", alias="INGESTION_STATE_TABLE"
    )
    ingestion_jobs_max_history: int = Field(default=100, alias="INGESTION_JOBS_MAX_HISTORY")
    ingestion_max_files_per_job: int = Field(default=5000, alias="INGESTION_MAX_FILES_PER_JOB")
    ingestion_max_file_size_mb: int = Field(default=25, alias="INGESTION_MAX_FILE_SIZE_MB")
    pdf_ingest_max_size_mb: int = Field(default=25, alias="PDF_INGEST_MAX_SIZE_MB")
    min_chunk_chars: int = Field(default=80, alias="MIN_CHUNK_CHARS")
    min_alpha_ratio: float = Field(default=0.55, alias="MIN_ALPHA_RATIO")
    procrastinate_queue_name: str = Field(default="ingestion", alias="PROCRASTINATE_QUEUE_NAME")
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
        populate_by_name=True,
    )

    @property
    def postgres_dsn(self) -> str:
        return (
            f"postgresql://{self.postgres_user}:{self.postgres_password}@"
            f"{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings instance."""

    return Settings()
