"""Document ingestion and ingestion-job endpoints."""

from __future__ import annotations

from typing import Annotated, Literal, cast

from fastapi import APIRouter, Depends, HTTPException, Query

from src.api.auth import VerifiedUserGuard
from src.api.errors import map_external_service_error
from src.config import Settings
from src.dependencies import (
    app_settings,
    get_ingestion_job_manager,
    get_ingestion_service,
)
from src.models.schemas import (
    HealthResponse,
    IngestJobCreatedResponse,
    IngestJobStatusResponse,
    IngestRequest,
    PdfIngestRequest,
    PdfIngestResponse,
)
from src.utils.errors import ExternalServiceError

router = APIRouter()

SettingsDep = Annotated[Settings, Depends(app_settings)]
IngestCreatedState = Literal["queued", "running"]


@router.post("/ingest", response_model=IngestJobCreatedResponse)
async def ingest_documents(
    payload: IngestRequest,
    _auth: VerifiedUserGuard,
    settings: SettingsDep,
) -> IngestJobCreatedResponse:
    """Queue an asynchronous ingestion job and return its id."""

    manager = get_ingestion_job_manager()
    target_collection = settings.collection_name
    try:
        job, reused = await manager.submit(
            folder_path=payload.folder_path,
            collection_name=target_collection,
        )
    except ExternalServiceError as exc:
        raise map_external_service_error(exc) from exc
    if job.status not in {"queued", "running"}:
        raise HTTPException(
            status_code=500,
            detail={"code": "invalid_job_state", "message": f"Unexpected ingest job state: {job.status}"},
        )
    return IngestJobCreatedResponse(
        job_id=job.job_id,
        status=cast(IngestCreatedState, job.status),
        reused_existing_job=reused,
        collection_name=job.collection_name,
    )


@router.post("/ingest/pdf", response_model=PdfIngestResponse)
async def ingest_pdf(
    payload: PdfIngestRequest,
    _auth: VerifiedUserGuard,
    settings: SettingsDep,
) -> PdfIngestResponse:
    """Ingest a single PDF payload into vector index."""

    service = get_ingestion_service()
    try:
        return await service.ingest_pdf(
            file_name=payload.file_name,
            file_content_base64=payload.file_content_base64,
            collection_name=settings.collection_name,
        )
    except ExternalServiceError as exc:
        raise map_external_service_error(exc) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail={"code": "invalid_pdf_payload", "message": str(exc)},
        ) from exc


@router.get("/ingest/{job_id}", response_model=IngestJobStatusResponse)
async def get_ingest_job_status(
    job_id: str,
    _auth: VerifiedUserGuard,
) -> IngestJobStatusResponse:
    """Get ingestion job status/result."""

    manager = get_ingestion_job_manager()
    response = await manager.to_response(job_id)
    if response is None:
        raise HTTPException(
            status_code=404, detail={"code": "job_not_found", "message": "Ingest job not found"}
        )
    return response


@router.get("/ingest", response_model=list[IngestJobStatusResponse])
async def list_ingest_jobs(
    _auth: VerifiedUserGuard,
    limit: int = Query(default=20, ge=1, le=100),
) -> list[IngestJobStatusResponse]:
    """List recent ingestion jobs."""

    manager = get_ingestion_job_manager()
    return await manager.list_responses(limit=limit)


@router.post("/ingest/{job_id}/cancel", response_model=HealthResponse)
async def cancel_ingest_job(
    job_id: str,
    _auth: VerifiedUserGuard,
) -> HealthResponse:
    """Cancel queued/running ingestion job."""

    manager = get_ingestion_job_manager()
    cancelled = await manager.cancel(job_id)
    if not cancelled:
        raise HTTPException(
            status_code=409,
            detail={"code": "job_not_cancelable", "message": "Job is not cancelable"},
        )
    return HealthResponse(status="cancelled")
