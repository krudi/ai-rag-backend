"""Auth dependency aliases for API handlers."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends

from src.security import require_verified_user_jwt

VerifiedUserGuard = Annotated[None, Depends(require_verified_user_jwt)]
