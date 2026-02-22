"""Planning and filtering helpers for ingestion workflows."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from llama_index.core.schema import TextNode

from src.ingestion.loader import DocumentLoader
from src.ingestion.state import IngestionStateStore, compute_file_hash

ProgressCallback = Callable[[str], None]


@dataclass(slots=True)
class FolderIngestPlan:
    all_paths: list[Path]
    current_hashes: dict[str, str]
    changed_paths: list[Path]
    removed_paths: list[str]


def plan_folder_ingestion(loader: DocumentLoader, max_files_per_job: int) -> FolderIngestPlan:
    all_paths = loader.load_paths()
    if len(all_paths) > max_files_per_job:
        raise ValueError(f"Too many files for one ingest job ({len(all_paths)} > {max_files_per_job})")
    return FolderIngestPlan(
        all_paths=all_paths,
        current_hashes={},
        changed_paths=[],
        removed_paths=[],
    )


async def build_plan_from_state(
    *,
    plan: FolderIngestPlan,
    callback: ProgressCallback,
    state_store: IngestionStateStore,
    max_file_size_mb: int,
) -> FolderIngestPlan:
    previous_state = await state_store.load()
    max_bytes = max_file_size_mb * 1024 * 1024

    current_hashes: dict[str, str] = {}
    changed_paths: list[Path] = []
    for path in plan.all_paths:
        file_size = path.stat().st_size
        if file_size > max_bytes:
            callback(f"Skipping oversized file: {path.name} ({file_size} bytes)")
            continue

        absolute_path = str(path.resolve())
        current_hash = compute_file_hash(path)
        current_hashes[absolute_path] = current_hash
        if previous_state.get(absolute_path) != current_hash:
            changed_paths.append(path)

    removed_paths = sorted(set(previous_state) - set(current_hashes))
    return FolderIngestPlan(
        all_paths=plan.all_paths,
        current_hashes=current_hashes,
        changed_paths=changed_paths,
        removed_paths=removed_paths,
    )


def is_high_signal_text(text: str, min_chars: int, min_alpha_ratio: float) -> bool:
    stripped = text.strip()
    if len(stripped) < min_chars:
        return False
    letters = sum(1 for ch in stripped if ch.isalpha())
    chars = sum(1 for ch in stripped if not ch.isspace())
    if chars == 0:
        return False
    return (letters / chars) >= min_alpha_ratio


def filter_high_signal_nodes(
    nodes: list[TextNode], *, min_chars: int, min_alpha_ratio: float
) -> list[TextNode]:
    return [
        node
        for node in nodes
        if is_high_signal_text(
            node.get_content(),
            min_chars=min_chars,
            min_alpha_ratio=min_alpha_ratio,
        )
    ]
