#!/usr/bin/env python3
"""Ingest all PDFs from a folder, then wipe ingested data (pgvector + Redis namespace)."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import redis
from sqlalchemy import create_engine, text

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.ingestion.config import settings
from src.ingestion.pipeline import run

_IDENTIFIER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def _quoted_table_name(table_name: str) -> str:
    parts = table_name.split(".")
    if not parts:
        raise ValueError("table_name cannot be empty")
    for part in parts:
        if not _IDENTIFIER_RE.match(part):
            raise ValueError(f"Unsafe table identifier: {table_name!r}")
    return ".".join(f'"{part}"' for part in parts)


def ingest_all_pdfs(folder: Path) -> int:
    if not folder.exists() or not folder.is_dir():
        raise FileNotFoundError(f"Folder does not exist: {folder}")

    pdf_count = sum(1 for _ in folder.rglob("*.pdf"))
    if pdf_count == 0:
        print(f"No PDFs found under: {folder}")
        return 0

    print(f"Discovered PDFs: {pdf_count}")
    default_namespace = f"{settings.redis_namespace}:{settings.table_name}"
    nodes = run(folder, table_name=settings.table_name, redis_namespace=default_namespace)
    print(f"Ingested nodes: {nodes}")
    return nodes


def wipe_ingest() -> tuple[int, int]:
    quoted_table = _quoted_table_name(settings.table_name)

    engine = create_engine(settings.database_url)
    deleted_rows = 0
    with engine.begin() as conn:
        deleted_rows = conn.execute(text(f"DELETE FROM {quoted_table}")) .rowcount or 0

    client = redis.Redis(host=settings.redis_host, port=settings.redis_port, decode_responses=False)
    redis_deleted = 0
    redis_namespace = f"{settings.redis_namespace}:{settings.table_name}"
    scan_patterns = [
        f"{redis_namespace}*",
        f"*{redis_namespace}*",
    ]
    seen: set[bytes] = set()
    for pattern in scan_patterns:
        for key in client.scan_iter(match=pattern, count=1000):
            if key in seen:
                continue
            seen.add(key)
            redis_deleted += client.delete(key)

    return deleted_rows, redis_deleted


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Ingest all PDFs and then wipe ingested data completely"
    )
    parser.add_argument(
        "folder",
        nargs="?",
        default="data",
        help="Folder containing PDF files (default: data)",
    )
    parser.add_argument(
        "--no-wipe",
        action="store_true",
        help="Only ingest, do not wipe",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    folder = Path(args.folder).expanduser().resolve()

    ingest_all_pdfs(folder)

    if args.no_wipe:
        print("Skipping wipe (--no-wipe set).")
        return

    deleted_rows, redis_deleted = wipe_ingest()
    print(f"Wipe complete. Deleted pg rows: {deleted_rows}, deleted redis keys: {redis_deleted}")


if __name__ == "__main__":
    main()
