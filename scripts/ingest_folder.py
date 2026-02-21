"""CLI script for ingesting Markdown/PDF files into PostgreSQL pgvector."""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.config import get_settings
from src.dependencies import get_vector_store
from src.ingestion.service import IngestionService


async def ingest(folder_path: str) -> None:
    """Execute ingestion pipeline from CLI."""

    settings = get_settings()
    logging.basicConfig(level=getattr(logging, settings.log_level.upper(), logging.INFO))

    vector_store = get_vector_store()
    service = IngestionService(settings=settings, vector_store=vector_store)
    result = await service.ingest_folder(
        folder_path,
        progress=lambda message: logging.info(message),
    )

    print(f"Discovered files: {result.files_discovered}")
    print(f"Changed/new files: {result.files_changed_or_new}")
    print(f"Deleted from index: {result.files_deleted_from_index}")
    print(f"Skipped unchanged files: {result.files_skipped_unchanged}")
    print(f"Parsed sections: {result.sections_parsed}")
    print(f"Created chunks: {result.chunks_created}")
    print(f"Filtered chunks: {result.chunks_filtered_out}")
    print(f"Upserted points: {result.points_upserted}")

    await vector_store.close()


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""

    parser = argparse.ArgumentParser(
        description="Ingest Markdown/PDF folder into PostgreSQL pgvector"
    )
    parser.add_argument("folder_path", help="Path to folder containing .md/.markdown/.pdf files")
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    asyncio.run(ingest(args.folder_path))
