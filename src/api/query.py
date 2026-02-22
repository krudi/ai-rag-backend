"""RAG query endpoints."""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from src.api.auth import VerifiedUserGuard
from src.api.errors import map_external_service_error
from src.config import Settings
from src.dependencies import app_settings, get_rag_pipeline
from src.models.schemas import QueryRequest, QueryResponse, SourceReference
from src.utils.errors import ExternalServiceError

logger = logging.getLogger(__name__)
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
    """Trim source payload sent to clients to reduce response size."""

    return [source.model_copy(update={"chunk_text": source.snippet}) for source in sources]


def normalize_filters(
    filters: QueryFilters | None,
) -> dict[str, list[str]] | None:
    if not filters:
        return None
    return {str(key): list(values) for key, values in filters.items()}


def resolve_query_params(payload: QueryRequest, settings: Settings) -> QueryParams:
    return QueryParams(
        top_k=payload.top_k or settings.retrieval_top_k,
        collection_name=settings.collection_name,
        filters=normalize_filters(payload.filters),
    )


def query_failed_http_error(message: str) -> HTTPException:
    return HTTPException(
        status_code=502,
        detail={"code": "query_failed", "message": message},
    )


@router.post("/query", response_model=QueryResponse)
async def query_documents(
    payload: QueryRequest,
    _auth: VerifiedUserGuard,
    settings: SettingsDep,
) -> QueryResponse:
    """Run retrieval and generation for a user question."""

    pipeline = get_rag_pipeline()
    params = resolve_query_params(payload, settings)
    try:
        answer, sources = await pipeline.answer(
            question=payload.question,
            top_k=params.top_k,
            chat_history=payload.chat_history,
            filters=params.filters,
            collection_name=params.collection_name,
        )
    except ExternalServiceError as exc:
        logger.exception("Query pipeline dependency failure")
        raise map_external_service_error(exc) from exc
    except Exception as exc:
        logger.exception("Query pipeline failed")
        raise query_failed_http_error("Failed to generate answer") from exc
    compacted_sources = compact_sources(sources)
    return QueryResponse(
        answer=answer,
        sources=compacted_sources,
        collection_name=params.collection_name,
    )


@router.post("/query/stream")
async def query_documents_stream(
    payload: QueryRequest,
    _auth: VerifiedUserGuard,
    settings: SettingsDep,
) -> StreamingResponse:
    """Run retrieval/generation and stream token deltas over SSE."""

    pipeline = get_rag_pipeline()
    params = resolve_query_params(payload, settings)

    try:
        sources, stream = await pipeline.answer_stream(
            question=payload.question,
            top_k=params.top_k,
            chat_history=payload.chat_history,
            filters=params.filters,
            collection_name=params.collection_name,
        )
    except ExternalServiceError as exc:
        logger.exception("Query stream dependency failure")
        raise map_external_service_error(exc) from exc
    except Exception as exc:
        logger.exception("Query stream pipeline failed")
        raise query_failed_http_error("Failed to generate answer stream") from exc
    compacted_sources = compact_sources(sources)

    async def _event_stream() -> AsyncIterator[str]:
        chunks: list[str] = []
        try:
            async for piece in stream:
                chunks.append(piece)
                yield f"event: token\ndata: {json.dumps({'delta': piece}, ensure_ascii=True)}\n\n"
        except ExternalServiceError as exc:
            payload_error = {
                "code": "dependency_error",
                "service": exc.service,
                "operation": exc.operation,
                "message": exc.message,
            }
            yield f"event: error\ndata: {json.dumps(payload_error, ensure_ascii=True)}\n\n"
            return

        answer = "".join(chunks).strip()
        final_payload = {
            "answer": answer,
            "sources": [source.model_dump(mode="json") for source in compacted_sources],
            "collection_name": params.collection_name,
        }
        yield f"event: done\ndata: {json.dumps(final_payload, ensure_ascii=True)}\n\n"

    return StreamingResponse(_event_stream(), media_type="text/event-stream")
