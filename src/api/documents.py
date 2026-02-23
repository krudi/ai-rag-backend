"""Document ingestion endpoints."""

from __future__ import annotations

import asyncio
import base64
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from src.api.auth import VerifiedUserGuard
from src.api.errors import map_backend_error
from src.config import Settings
from src.dependencies import app_settings
from src.ingestion.pipeline import run
from src.models.schemas import IngestRequest, IngestResponse, PdfIngestRequest, PdfIngestResponse

router = APIRouter()
SettingsDep = Annotated[Settings, Depends(app_settings)]


@router.post("/ingest", response_model=IngestResponse)
async def ingest_documents(
    payload: IngestRequest,
    _auth: VerifiedUserGuard,
    settings: SettingsDep,
) -> IngestResponse:
    folder = Path(payload.folder_path).expanduser().resolve()
    if not folder.exists() or not folder.is_dir():
        raise HTTPException(status_code=404, detail={"code": "not_found", "message": "Folder not found"})
    pdf_files = list(folder.rglob("*.pdf"))
    if not pdf_files:
        raise HTTPException(status_code=404, detail={"code": "not_found", "message": "No PDF files found"})

    namespace = f"{settings.redis_namespace}:{settings.collection_name}"
    try:
        node_count = await asyncio.to_thread(run, folder, settings.collection_name, namespace)
    except Exception as exc:
        mapped = map_backend_error(exc, operation="ingest")
        raise HTTPException(status_code=mapped.status_code, detail={"code": mapped.code, "message": mapped.message}) from exc
    return IngestResponse(
        files_discovered=len(pdf_files),
        files_changed_or_new=len(pdf_files),
        files_deleted_from_index=0,
        files_skipped_unchanged=0,
        sections_parsed=len(pdf_files),
        chunks_created=node_count,
        chunks_filtered_out=0,
        points_upserted=node_count,
    )


@router.post("/ingest/pdf", response_model=PdfIngestResponse)
async def ingest_pdf(
    payload: PdfIngestRequest,
    _auth: VerifiedUserGuard,
    settings: SettingsDep,
) -> PdfIngestResponse:
    try:
        raw = base64.b64decode(payload.file_content_base64, validate=True)
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail={"code": "invalid_pdf_payload", "message": "file_content_base64 is not valid base64"},
        ) from exc
    max_size = settings.pdf_ingest_max_size_mb * 1024 * 1024
    if len(raw) > max_size:
        raise HTTPException(status_code=422, detail={"code": "invalid_pdf_payload", "message": "PDF file too large"})

    normalized_name = Path(payload.file_name).name.strip()
    if not normalized_name.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=422,
            detail={"code": "invalid_pdf_payload", "message": "PDF ingest requires file_name ending with .pdf"},
        )

    with TemporaryDirectory() as tmp:
        pdf_path = Path(tmp) / normalized_name
        pdf_path.write_bytes(raw)
        namespace = f"{settings.redis_namespace}:{settings.collection_name}"
        try:
            node_count = await asyncio.to_thread(run, Path(tmp), settings.collection_name, namespace)
        except Exception as exc:
            mapped = map_backend_error(exc, operation="ingest")
            raise HTTPException(status_code=mapped.status_code, detail={"code": mapped.code, "message": mapped.message}) from exc

    return PdfIngestResponse(
        file_name=normalized_name,
        doc_hash=hashlib.sha256(raw).hexdigest(),
        total_chunks=node_count,
        new_chunks_indexed=node_count,
        collection_name=settings.collection_name,
    )
