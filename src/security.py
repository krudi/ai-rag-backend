"""Backend API key auth dependency."""

from __future__ import annotations

import secrets

from fastapi import Header, HTTPException

from src.config import get_settings


def require_backend_api_key(x_api_key: str | None = Header(default=None)) -> None:
    """Validate optional backend API key when configured."""

    configured_key = get_settings().backend_api_key
    if not configured_key:
        return
    provided_key = x_api_key or ""
    if not secrets.compare_digest(provided_key, configured_key):
        raise HTTPException(
            status_code=401,
            detail={"code": "unauthorized", "message": "Missing or invalid API key"},
        )
