"""RAG query endpoints."""

from __future__ import annotations

import asyncio
import json
import re
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from src.api.auth import VerifiedUserGuard
from src.api.errors import map_backend_error
from src.config import Settings
from src.dependencies import app_settings
from src.models.schemas import QueryRequest, QueryResponse, SourceReference
from src.query.engine import build_query_engine

router = APIRouter()

SettingsDep = Annotated[Settings, Depends(app_settings)]
QueryFilterKey = Literal["file_names", "file_paths", "headings"]
QueryFilters = dict[QueryFilterKey, list[str]]


@dataclass(frozen=True, slots=True)
class QueryParams:
    top_k: int
    collection_name: str
    filters: dict[str, list[str]] | None


def compact_sources(sources: list[SourceReference]) -> list[SourceReference]:
    """Return sources with full chunk text hidden behind snippet-sized text."""
    return [source.model_copy(update={"chunk_text": source.snippet}) for source in sources]


def normalize_filters(filters: QueryFilters | None) -> dict[str, list[str]] | None:
    """Normalize typed filter keys into plain string-key dict."""
    if not filters:
        return None
    return {str(key): list(values) for key, values in filters.items()}


def resolve_query_params(payload: QueryRequest, settings: Settings) -> QueryParams:
    """Resolve request params with app defaults."""
    return QueryParams(
        top_k=payload.top_k or settings.retrieval_top_k,
        collection_name=settings.collection_name,
        filters=normalize_filters(payload.filters),
    )


def _sources_from_response(response: object, *, top_k: int) -> list[SourceReference]:
    """Map LlamaIndex source nodes into API source references."""
    sources: list[SourceReference] = []
    for node_with_score in getattr(response, "source_nodes", [])[:top_k]:
        node = node_with_score.node
        metadata = dict(node.metadata)
        headings = metadata.get("headings") or []
        if isinstance(headings, str):
            headings = [headings]
        file_name = str(metadata.get("file_name") or metadata.get("file_path") or "unknown")
        file_path = str(metadata.get("file_path") or "")
        chunk_text = node.get_content()
        citation_path = " > ".join(str(h) for h in headings) if headings else "(root)"
        citation_index = len(sources) + 1
        snippet = " ".join(chunk_text.split())
        if len(snippet) > 280:
            snippet = snippet[:279] + "..."
        sources.append(
            SourceReference(
                source_id=str(node.node_id),
                citation_index=citation_index,
                citation_label=f"{file_name} > {citation_path}",
                citation_path=citation_path,
                file_name=file_name,
                file_path=file_path,
                headings=[str(h) for h in headings],
                score=float(node_with_score.get_score() or 0.0),
                snippet=snippet,
                chunk_text=chunk_text,
            )
        )
    return sources


def _append_citations_if_missing(answer: str, sources: list[SourceReference], top_k: int) -> str:
    """Append [1]...[k] citations when answer has none but sources exist."""
    if not answer or not sources or re.search(r"\[\d+\]", answer):
        return answer
    citations = " ".join(f"[{idx}]" for idx in range(1, min(len(sources), top_k) + 1))
    return f"{answer}\n\nSources: {citations}"


@router.post("/query", response_model=QueryResponse)
async def query_documents(
    payload: QueryRequest,
    _auth: VerifiedUserGuard,
    settings: SettingsDep,
) -> QueryResponse:
    params = resolve_query_params(payload, settings)
    namespace = f"{settings.redis_namespace}:{params.collection_name}"
    try:
        engine = build_query_engine(
            similarity_top_k=params.top_k,
            table_name=params.collection_name,
            redis_namespace=namespace,
            filters=params.filters,
        )
        response = await asyncio.to_thread(engine.query, payload.question)
    except Exception as exc:
        mapped = map_backend_error(exc, operation="query")
        raise HTTPException(
            status_code=mapped.status_code,
            detail={"code": mapped.code, "message": mapped.message},
        ) from exc

    full_sources = _sources_from_response(response, top_k=params.top_k)
    answer = _append_citations_if_missing(str(response).strip(), full_sources, params.top_k)
    sources = compact_sources(full_sources)
    return QueryResponse(answer=answer, sources=sources, collection_name=params.collection_name)


@router.post("/query/stream")
async def query_documents_stream(
    payload: QueryRequest,
    _auth: VerifiedUserGuard,
    settings: SettingsDep,
) -> StreamingResponse:
    params = resolve_query_params(payload, settings)
    namespace = f"{settings.redis_namespace}:{params.collection_name}"
    try:
        engine = build_query_engine(
            similarity_top_k=params.top_k,
            table_name=params.collection_name,
            redis_namespace=namespace,
            filters=params.filters,
        )
        response = await asyncio.to_thread(engine.query, payload.question)
    except Exception as exc:
        mapped = map_backend_error(exc, operation="query")
        raise HTTPException(
            status_code=mapped.status_code,
            detail={"code": mapped.code, "message": mapped.message},
        ) from exc

    answer = str(response).strip()
    full_sources = _sources_from_response(response, top_k=params.top_k)
    answer = _append_citations_if_missing(answer, full_sources, params.top_k)
    compacted_sources = compact_sources(full_sources)

    async def _event_stream() -> AsyncIterator[str]:
        yield f"event: token\ndata: {json.dumps({'delta': answer}, ensure_ascii=True)}\n\n"
        final_payload = {
            "answer": answer,
            "sources": [source.model_dump(mode="json") for source in compacted_sources],
            "collection_name": params.collection_name,
        }
        yield f"event: done\ndata: {json.dumps(final_payload, ensure_ascii=True)}\n\n"

    return StreamingResponse(_event_stream(), media_type="text/event-stream")
