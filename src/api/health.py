"""Health endpoints."""

from typing import Annotated

from fastapi import APIRouter
from fastapi import Depends

from src.api.health_checks import get_dependency_checks
from src.config import Settings
from src.dependencies import app_settings
from src.models.schemas import HealthResponse

router = APIRouter()
SettingsDep = Annotated[Settings, Depends(app_settings)]


async def _build_ready_response(settings: Settings) -> HealthResponse:
    checks = await get_dependency_checks(settings)
    statuses = [checks.postgres.status, checks.redis.status, checks.provider.status]
    overall_status = "ok" if all(value == "ok" for value in statuses) else "degraded"
    return HealthResponse(
        status=overall_status,
        dependencies={
            "postgres": {"status": checks.postgres.status, "message": checks.postgres.message},
            "redis": {"status": checks.redis.status, "message": checks.redis.message},
            "provider": {"status": checks.provider.status, "message": checks.provider.message},
        },
    )


@router.get("/health", response_model=HealthResponse)
async def health(settings: SettingsDep) -> HealthResponse:
    return await _build_ready_response(settings)


@router.get("/health/live", response_model=HealthResponse)
async def health_live() -> HealthResponse:
    """Liveness probe: process is up."""
    return HealthResponse(status="ok")


@router.get("/health/ready", response_model=HealthResponse)
async def health_ready(settings: SettingsDep) -> HealthResponse:
    """Readiness probe: dependencies are reachable."""
    return await _build_ready_response(settings)


@router.get("/health/deps", response_model=HealthResponse)
async def health_dependencies(settings: SettingsDep) -> HealthResponse:
    return await _build_ready_response(settings)
