"""Worker task wrappers around ingestion pipeline functions."""

import time
from pathlib import Path

from src.ingestion.pipeline import process_pdf


def process_pdf_task(pdf_path_str: str, organization_id: str) -> int:
    pdf_path = Path(pdf_path_str)
    start = time.perf_counter()
    node_count = process_pdf(pdf_path, organization_id)
    elapsed = time.perf_counter() - start
    print(f"Finished task for {pdf_path} in {elapsed:.1f}s ({node_count} node(s)).")
    return node_count
