"""Pydantic API schemas."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, Field

IngestJobStatus = Literal["queued", "running", "completed", "failed"]


class IngestRequest(BaseModel):
    """Request for ingesting supported documents from a folder."""

    folder_path: str = Field(
        ..., description="Absolute or relative folder path to scan for .md/.markdown/.pdf"
    )


class IngestResponse(BaseModel):
    """Ingestion operation summary."""

    files_discovered: int
    files_changed_or_new: int = 0
    files_deleted_from_index: int = 0
    files_skipped_unchanged: int = 0
    sections_parsed: int
    chunks_created: int
    chunks_filtered_out: int = 0
    points_upserted: int


class IngestJobCreatedResponse(BaseModel):
    """Accepted background ingest job response."""

    job_id: str
    status: Literal["queued", "running"]
    reused_existing_job: bool = False
    collection_name: str


class IngestJobStatusResponse(BaseModel):
    """Background ingest status."""

    job_id: str
    status: IngestJobStatus
    progress_message: str
    created_at: str | None = None
    collection_name: str | None = None
    result: IngestResponse | None = None
    error: str | None = None


class ChatMessage(BaseModel):
    """Single conversation turn."""

    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=8000)


class QueryRequest(BaseModel):
    """Question asked by a user."""

    question: str = Field(..., min_length=1)
    top_k: int | None = Field(default=None, ge=1, le=20)
    chat_history: list[ChatMessage] = Field(default_factory=list)
    filters: dict[Literal["file_names", "file_paths", "headings"], list[str]] | None = None


class SourceReference(BaseModel):
    """Source document details used to build the answer."""

    source_id: str
    citation_index: int
    citation_label: str
    citation_path: str
    file_name: str
    file_path: str
    headings: list[str]
    score: float
    snippet: str
    chunk_text: str


class QueryResponse(BaseModel):
    """Generated answer and retrieval metadata."""

    answer: str
    sources: list[SourceReference]
    collection_name: str


class PdfIngestRequest(BaseModel):
    """Single PDF ingest request."""

    file_name: str = Field(..., min_length=1, max_length=255)
    file_content_base64: str = Field(..., min_length=1)


class PdfIngestResponse(BaseModel):
    """Single PDF ingest summary."""

    file_name: str
    doc_hash: str
    total_chunks: int
    new_chunks_indexed: int
    collection_name: str


class HealthResponse(BaseModel):
    """API health payload."""

    status: str = "ok"
    timestamp_utc: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())


class DependencyStatus(BaseModel):
    """Single dependency status block."""

    status: Literal["ok", "warn", "error"]
    message: str


class PostgresStatus(DependencyStatus):
    schema_name: str = Field(alias="schema", serialization_alias="schema")
    table: str


class OllamaStatus(DependencyStatus):
    base_url: str
    model: str
    embed_model: str


class QueueStatus(DependencyStatus):
    pending_jobs: int
    worker_count: int
    last_heartbeat_utc: str | None = None


class DependenciesStatus(BaseModel):
    postgres: PostgresStatus
    ollama: OllamaStatus
    queue: QueueStatus


class AppStatus(BaseModel):
    name: str
    version: str
    env: str


class IngestJobsByStatus(BaseModel):
    queued: int = 0
    running: int = 0
    completed: int = 0
    failed: int = 0


class StatusStats(BaseModel):
    chunks_count: int
    ingest_jobs_total: int
    ingest_jobs_by_status: IngestJobsByStatus


class ConfigSnapshot(BaseModel):
    retrieval_top_k: int
    retrieval_hybrid_enabled: bool
    retrieval_bm25_top_k: int
    rerank_enabled: bool
    rerank_top_n: int
    max_context_chars: int


class LastIngestJob(BaseModel):
    job_id: str
    status: str
    progress_message: str
    updated_at_utc: str
    error: str | None = None


class HealthDetailsResponse(BaseModel):
    """Detailed health and readiness payload."""

    status: Literal["ok", "degraded", "error"]
    timestamp_utc: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())
    app: AppStatus
    dependencies: DependenciesStatus
    stats: StatusStats
    config: ConfigSnapshot
    last_ingest_job: LastIngestJob | None = None
