"""RAG query endpoints."""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from src.api.auth import BackendApiKeyGuard
from src.config import Settings
from src.dependencies import app_settings, get_rag_pipeline
from src.models.schemas import QueryRequest, QueryResponse, SourceReference
from src.utils.errors import ExternalServiceError

logger = logging.getLogger(__name__)
router = APIRouter()

SettingsDep = Annotated[Settings, Depends(app_settings)]


def map_service_error(exc: ExternalServiceError) -> HTTPException:
    """Map service-layer failures to API HTTP errors."""

    status_code = 503 if exc.retryable else 502
    return HTTPException(
        status_code=status_code,
        detail={
            "code": "dependency_error",
            "service": exc.service,
            "operation": exc.operation,
            "message": exc.message,
            "retryable": exc.retryable,
        },
    )


def compact_sources(sources: list[SourceReference]) -> list[SourceReference]:
    """Trim source payload sent to clients to reduce response size."""

    return [source.model_copy(update={"chunk_text": source.snippet}) for source in sources]


@router.post("/query", response_model=QueryResponse)
async def query_documents(
    payload: QueryRequest,
    _auth: BackendApiKeyGuard,
    settings: SettingsDep,
) -> QueryResponse:
    """Run retrieval and generation for a user question."""

    pipeline = get_rag_pipeline()
    top_k = payload.top_k or settings.retrieval_top_k
    target_collection = settings.collection_name
    try:
        answer, sources = await pipeline.answer(
            question=payload.question,
            top_k=top_k,
            chat_history=payload.chat_history,
            filters=payload.filters,
            collection_name=target_collection,
        )
    except ExternalServiceError as exc:
        logger.exception("Query pipeline dependency failure")
        raise map_service_error(exc) from exc
    except Exception as exc:
        logger.exception("Query pipeline failed")
        raise HTTPException(
            status_code=502,
            detail={"code": "query_failed", "message": "Failed to generate answer"},
        ) from exc
    compacted_sources = compact_sources(sources)
    return QueryResponse(
        answer=answer,
        sources=compacted_sources,
        collection_name=target_collection,
    )


@router.post("/query/stream")
async def query_documents_stream(
    payload: QueryRequest,
    _auth: BackendApiKeyGuard,
    settings: SettingsDep,
) -> StreamingResponse:
    """Run retrieval/generation and stream token deltas over SSE."""

    pipeline = get_rag_pipeline()
    top_k = payload.top_k or settings.retrieval_top_k
    target_collection = settings.collection_name

    try:
        sources, stream = await pipeline.answer_stream(
            question=payload.question,
            top_k=top_k,
            chat_history=payload.chat_history,
            filters=payload.filters,
            collection_name=target_collection,
        )
    except ExternalServiceError as exc:
        logger.exception("Query stream dependency failure")
        raise map_service_error(exc) from exc
    except Exception as exc:
        logger.exception("Query stream pipeline failed")
        raise HTTPException(
            status_code=502,
            detail={"code": "query_failed", "message": "Failed to generate answer stream"},
        ) from exc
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
            "collection_name": target_collection,
        }
        yield f"event: done\ndata: {json.dumps(final_payload, ensure_ascii=True)}\n\n"

    return StreamingResponse(_event_stream(), media_type="text/event-stream")
