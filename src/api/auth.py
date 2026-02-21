"""Auth utilities and API dependency types."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends

from src.security import require_backend_api_key

BackendApiKeyGuard = Annotated[None, Depends(require_backend_api_key)]
