"""Pydantic API schemas."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, Field


class IngestRequest(BaseModel):
    folder_path: str = Field(..., description="Absolute or relative folder path to scan for .pdf")


class IngestResponse(BaseModel):
    files_discovered: int
    files_changed_or_new: int = 0
    files_deleted_from_index: int = 0
    files_skipped_unchanged: int = 0
    sections_parsed: int
    chunks_created: int
    chunks_filtered_out: int = 0
    points_upserted: int


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=8000)


class QueryRequest(BaseModel):
    question: str = Field(..., min_length=1)
    top_k: int | None = Field(default=None, ge=1, le=20)
    chat_history: list[ChatMessage] = Field(default_factory=list)
    filters: dict[Literal["file_names", "file_paths", "headings"], list[str]] | None = None


class SourceReference(BaseModel):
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
    answer: str
    sources: list[SourceReference]
    collection_name: str


class PdfIngestRequest(BaseModel):
    file_name: str = Field(..., min_length=1, max_length=255)
    file_content_base64: str = Field(..., min_length=1)


class PdfIngestResponse(BaseModel):
    file_name: str
    doc_hash: str
    total_chunks: int
    new_chunks_indexed: int
    collection_name: str


class DependencyHealth(BaseModel):
    status: Literal["ok", "error"]
    message: str | None = None


class DependenciesHealth(BaseModel):
    postgres: DependencyHealth
    redis: DependencyHealth
    provider: DependencyHealth


class HealthResponse(BaseModel):
    status: str = "ok"
    timestamp_utc: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())
    dependencies: DependenciesHealth | None = None
