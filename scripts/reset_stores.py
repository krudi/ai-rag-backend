#!/usr/bin/env python3
"""Clear the configured vector store and Redis docstore."""

from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main() -> None:
    from src.ingestion.config import settings
    from src.ingestion.pipeline import reset_stores, resolve_docstore_namespace

    namespace = resolve_docstore_namespace()
    print(f"Clearing pgvector table: {settings.table_name}")
    print(f"Clearing Redis docstore namespace: {namespace}")

    start = time.perf_counter()
    reset_stores()
    elapsed = time.perf_counter() - start

    print(f"Done in {elapsed:.1f}s.")


if __name__ == "__main__":
    main()
