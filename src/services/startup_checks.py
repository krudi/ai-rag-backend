"""Startup dependency checks for external services."""

from __future__ import annotations

import logging

from src.config import Settings
from src.dependencies import get_embedder, get_vector_store

logger = logging.getLogger(__name__)


async def log_dependency_status(settings: Settings) -> None:
    """Log readiness hints for PostgreSQL and Ollama at startup."""

    await get_vector_store().ensure_collection(vector_size=settings.embedding_dimensions)
    logger.info(
        "PostgreSQL dependency ready at %s:%s", settings.postgres_host, settings.postgres_port
    )

    vector = await get_embedder().embed_query("startup-check")
    actual_dim = len(vector)
    if actual_dim != settings.embedding_dimensions:
        raise RuntimeError(
            "Embedding dimension mismatch: "
            f"configured={settings.embedding_dimensions} actual={actual_dim} "
            f"(model={settings.ollama_embed_model}). "
            f"Set EMBEDDING_DIMENSIONS to {actual_dim}."
        )
    logger.info(
        "Ollama dependency ready at %s (embed model=%s)",
        settings.ollama_base_url,
        settings.ollama_embed_model,
    )
