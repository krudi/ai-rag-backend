#!/usr/bin/env python3
"""Clear the configured vector store and Redis docstore."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Clear one organization's isolated stores")
    parser.add_argument(
        "--organization-id", required=True, help="Target Better Auth organization ID"
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    from src.ingestion.config import settings
    from src.ingestion.pipeline import reset_stores
    from src.tenancy import tenant_storage

    storage = tenant_storage(args.organization_id, settings.table_name, settings.redis_namespace)
    print(f"Clearing pgvector table: {storage.table_name}")
    print(f"Clearing Redis docstore namespace: {storage.redis_namespace}")

    start = time.perf_counter()
    reset_stores(args.organization_id)
    elapsed = time.perf_counter() - start

    print(f"Done in {elapsed:.1f}s.")


if __name__ == "__main__":
    main()
