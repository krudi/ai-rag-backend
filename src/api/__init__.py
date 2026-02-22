"""API package and router composition."""

from __future__ import annotations

from fastapi import APIRouter

from src.api.documents import router as documents_router
from src.api.health import router as health_router
from src.api.query import router as query_router

router = APIRouter()
router.include_router(health_router)
router.include_router(documents_router)
router.include_router(query_router)

__all__ = ["router"]
