"""External service clients exposed as stable import surface."""

from src.embeddings.embedder import OllamaEmbedder
from src.vectorstore.postgres_client import PostgresVectorStore

__all__ = ["OllamaEmbedder", "PostgresVectorStore"]
