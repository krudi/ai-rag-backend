"""FastMCP server exposing search_naue_knowledge."""

from __future__ import annotations

from fastmcp import FastMCP

from src.dependencies import get_rag_pipeline

mcp = FastMCP("naue-rag")


@mcp.tool(name="search_naue_knowledge")
async def search_naue_knowledge(
    question: str,
    top_k: int = 5,
    file_names: list[str] | None = None,
    file_paths: list[str] | None = None,
    headings: list[str] | None = None,
) -> list[dict]:
    """Search the internal knowledge base and return cited chunks."""

    filters: dict[str, list[str]] = {}
    if file_names:
        filters["file_names"] = file_names
    if file_paths:
        filters["file_paths"] = file_paths
    if headings:
        filters["headings"] = headings

    pipeline = get_rag_pipeline()
    sources = await pipeline.search(
        question=question,
        top_k=max(1, min(top_k, 20)),
        filters=filters or None,
    )

    return [
        {
            "citation_index": source.citation_index,
            "citation_label": source.citation_label,
            "file_name": source.file_name,
            "file_path": source.file_path,
            "headings": source.headings,
            "score": source.score,
            "snippet": source.snippet,
            "source_id": source.source_id,
        }
        for source in sources
    ]
