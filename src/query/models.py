"""Stable, validated contracts returned by the retrieval layer."""

from pydantic import BaseModel, ConfigDict, Field


class SearchResult(BaseModel):
    """One ranked piece of evidence retrieved from the knowledge base."""

    model_config = ConfigDict(extra="forbid")

    document_id: str | None = Field(
        default=None,
        description="Stable source document identifier when available.",
    )
    file_name: str = Field(description="Human-readable source file name.")
    file_path: str | None = Field(
        default=None,
        description="Source path recorded during ingestion.",
    )
    page_number: int | None = Field(
        default=None,
        ge=1,
        description="One-based page number when provided by the document parser.",
    )
    page_label: str | None = Field(
        default=None,
        description="Original page label when it cannot be represented as a number.",
    )
    headings: list[str] = Field(
        default_factory=list,
        description="Document heading hierarchy associated with the chunk.",
    )
    text: str = Field(description="Retrieved source text to ground the answer.")
    score: float = Field(description="Final relevance score after reranking.")


class SearchResponse(BaseModel):
    """Structured MCP output for a private knowledge-base search."""

    model_config = ConfigDict(extra="forbid")

    query: str
    results: list[SearchResult]
    result_count: int = Field(ge=0)
