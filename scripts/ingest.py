#!/usr/bin/env python3
"""Ingest all PDFs from the local data/ directory."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Ingest PDFs into an organization's knowledge base"
    )
    parser.add_argument(
        "--organization-id", required=True, help="Target Better Auth organization ID"
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    data_dir = Path(__file__).resolve().parents[1] / "data"

    if not data_dir.exists():
        print(f"Error: data directory not found at {data_dir.resolve()}", file=sys.stderr)
        sys.exit(1)

    pdf_files = list(data_dir.rglob("*.pdf"))
    if not pdf_files:
        print(f"No PDF files found in {data_dir.resolve()}")
        print("Drop your PDFs into the data/ folder and re-run.")
        sys.exit(0)

    print(f"Found {len(pdf_files)} PDF file(s):")
    for file_path in pdf_files:
        print(f"  - {file_path.relative_to(data_dir.parent)}")
    print()

    from src.ingestion.pipeline import run

    start = time.perf_counter()
    node_count = run(data_dir, organization_id=args.organization_id)
    elapsed = time.perf_counter() - start
    print(f"\nDone in {elapsed:.1f}s - {node_count} node(s) stored.")


if __name__ == "__main__":
    main()
