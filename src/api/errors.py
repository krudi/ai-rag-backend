"""Shared API error mappers."""

from __future__ import annotations

from fastapi import HTTPException

from src.utils.errors import ExternalServiceError


def map_external_service_error(exc: ExternalServiceError) -> HTTPException:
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
