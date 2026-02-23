"""Simple exception -> API error mapping for ingest/query endpoints."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ApiError:
    status_code: int
    code: str
    message: str


def map_backend_error(exc: Exception, *, operation: str) -> ApiError:
    """Return a stable API error shape from backend exceptions."""
    text = str(exc).strip()
    lower = text.lower()

    # Upstream provider auth/config issues.
    if any(token in lower for token in ("api key", "unauthorized", "authentication", "invalid token", "401")):
        return ApiError(502, "provider_auth_failed", text or "Provider authentication failed")

    # Infra/dependency connectivity issues.
    if any(token in lower for token in ("connection refused", "timed out", "timeout", "name or service not known", "dns")):
        return ApiError(502, "backend_unavailable", text or "Backend dependency unavailable")

    # Common vector schema mismatch issue.
    if any(token in lower for token in ("dimension", "embed_dim", "vector size", "embedding size")):
        return ApiError(422, "embedding_dimension_mismatch", text or "Embedding dimension mismatch")

    # Query against empty indexes/docstores.
    if any(token in lower for token in ("empty", "no documents", "no nodes", "index is empty")):
        return ApiError(404, "empty_corpus", text or "No indexed documents available")

    fallback_code = "query_failed" if operation == "query" else "ingest_failed"
    fallback_message = text or f"{operation.capitalize()} failed"
    return ApiError(502, fallback_code, fallback_message)
