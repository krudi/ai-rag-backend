"""Embedding client backed by LlamaIndex Ollama embeddings."""

from __future__ import annotations

from llama_index.embeddings.ollama import OllamaEmbedding

from src.utils.errors import ExternalServiceError


class OllamaEmbedder:
    """Small adapter exposing the existing embedding interface."""

    def __init__(
        self,
        base_url: str,
        model: str,
        batch_size: int = 32,
        **_: object,
    ) -> None:
        self.model = model
        self.batch_size = batch_size
        self._embedder = OllamaEmbedding(
            model_name=model,
            base_url=base_url,
            embed_batch_size=batch_size,
        )

    @property
    def model_client(self) -> OllamaEmbedding:
        return self._embedder

    async def embed_query(self, query: str) -> list[float]:
        """Embed a single query."""

        try:
            return self._embedder.get_query_embedding(query)
        except Exception as exc:  # pragma: no cover - depends on external service
            raise ExternalServiceError(
                service="ollama",
                operation="embed_query",
                message=f"Failed to embed query using model '{self.model}': {exc}",
            ) from exc
