"""Tenant context and deterministic storage names for organization isolation."""

from __future__ import annotations

import hashlib
import re
from contextvars import ContextVar, Token
from dataclasses import dataclass

_organization_id: ContextVar[str | None] = ContextVar("organization_id", default=None)


@dataclass(frozen=True, slots=True)
class TenantStorage:
    """Physical storage names derived from an opaque organization identifier."""

    table_name: str
    redis_namespace: str


def validate_organization_id(value: str) -> str:
    """Validate a trusted organization identifier before binding request context."""
    normalized = value.strip()
    if (
        not normalized
        or len(normalized) > 128
        or any(ord(character) < 32 for character in normalized)
    ):
        raise ValueError("Organization ID must contain between 1 and 128 printable characters")
    return normalized


def set_current_organization_id(value: str) -> Token[str | None]:
    return _organization_id.set(validate_organization_id(value))


def reset_current_organization_id(token: Token[str | None]) -> None:
    _organization_id.reset(token)


def get_current_organization_id() -> str:
    organization_id = _organization_id.get()
    if organization_id is None:
        raise RuntimeError("Organization context is unavailable")
    return organization_id


def tenant_storage(organization_id: str, table_name: str, redis_namespace: str) -> TenantStorage:
    """Return collision-resistant names without exposing the raw organization ID."""
    normalized_id = validate_organization_id(organization_id)
    digest = hashlib.sha256(normalized_id.encode("utf-8")).hexdigest()[:20]
    normalized_table = re.sub(r"[^a-zA-Z0-9_]", "_", table_name).strip("_") or "documents"
    normalized_table = normalized_table[:36]
    normalized_namespace = redis_namespace.strip(":") or "rag"
    return TenantStorage(
        table_name=f"{normalized_table}_{digest}",
        redis_namespace=f"{normalized_namespace}:organization:{digest}",
    )
