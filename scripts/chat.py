#!/usr/bin/env python3
"""Interactive terminal chat client (direct mode, no HTTP/JWT)."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.ingestion.config import settings
from src.query.engine import build_query_engine


def direct_query(engine: Any, question: str) -> dict[str, Any]:
    response = engine.query(question)
    answer = str(response)
    return {
        "answer": answer,
        "sources": [
            {
                "score": float(node_with_score.get_score() or 0.0),
                "file_name": str(node_with_score.node.metadata.get("file_name") or "unknown"),
            }
            for node_with_score in getattr(response, "source_nodes", [])
        ],
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Direct terminal chat with backend query engine")
    parser.add_argument(
        "--top-k",
        type=int,
        default=None,
        help="Override retrieval top_k",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    print("Chat mode: direct (no JWT)")
    namespace = f"{settings.redis_namespace}:{settings.table_name}"
    print("Building query engine...")
    direct_engine = build_query_engine(
        similarity_top_k=args.top_k,
        table_name=settings.table_name,
        redis_namespace=namespace,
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
            result = direct_query(direct_engine, question)
            elapsed = time.perf_counter() - start
        except Exception as exc:
            print(f"error> {exc}", file=sys.stderr)
            continue

        answer = result.get("answer", "")
        print(f"bot> {answer}")
        sources = result.get("sources", [])
        if sources:
            print("sources>")
            for idx, source in enumerate(sources[:5], start=1):
                file_name = source.get("file_name", "unknown")
                score = source.get("score", 0)
                print(f"  {idx}. {file_name} (score={score:.4f})")
        print(f"\n[{elapsed:.1f}s]")


if __name__ == "__main__":
    main()
