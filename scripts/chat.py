#!/usr/bin/env python3
"""Interactive terminal chat client (direct mode, no HTTP/JWT)."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.query.engine import KnowledgeRetriever, build_retriever


def direct_query(retriever: KnowledgeRetriever, question: str) -> dict[str, object]:
    return retriever.search(question).model_dump()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Direct terminal chat with backend query engine")
    parser.add_argument(
        "--organization-id",
        required=True,
        help="Organization whose isolated knowledge base should be queried",
    )
    parser.add_argument(
        "--top-k",
        type=int,
        default=None,
        help="Override retrieval top_k",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    print("Retrieval mode: direct (no LLM, no JWT)")
    print("Building retriever...")
    retriever = build_retriever(
        organization_id=args.organization_id,
        similarity_top_k=args.top_k,
    )
    print("Ready.")

    while True:
        try:
            question = input("you> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nbye")
            return

        if not question:
            continue
        if question.lower() in {"/q", "/quit", "quit", "exit"}:
            print("bye")
            return

        try:
            start = time.perf_counter()
            result = direct_query(retriever, question)
            elapsed = time.perf_counter() - start
        except Exception as exc:
            print(f"error> {exc}", file=sys.stderr)
            continue

        results = result.get("results", [])
        if isinstance(results, list) and results:
            print("results>")
            for idx, item in enumerate(results[:5], start=1):
                if not isinstance(item, dict):
                    continue
                file_name = item.get("file_name", "unknown")
                score = float(item.get("score", 0.0))
                page_number = item.get("page_number")
                page_suffix = f", page={page_number}" if page_number else ""
                print(f"  {idx}. {file_name} (score={score:.4f}{page_suffix})")
                print(f"     {str(item.get('text', ''))[:300]}")
        else:
            print("No matching evidence found.")
        print(f"\n[{elapsed:.1f}s]")


if __name__ == "__main__":
    main()
