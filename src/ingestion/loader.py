"""Utilities for discovering ingestible files on disk."""

from __future__ import annotations

from pathlib import Path


class DocumentLoader:
    """Recursively load ingestible files from a directory."""

    def __init__(
        self, root: str | Path, patterns: tuple[str, ...] = ("*.md", "*.markdown", "*.pdf")
    ) -> None:
        self.root = Path(root).expanduser().resolve()
        self.patterns = patterns

    def load_paths(self) -> list[Path]:
        """Return file paths sorted for deterministic ingestion."""

        if not self.root.exists() or not self.root.is_dir():
            raise FileNotFoundError(f"Folder not found or not a directory: {self.root}")
        discovered: list[Path] = []
        for pattern in self.patterns:
            discovered.extend(path for path in self.root.rglob(pattern) if path.is_file())
        return sorted(set(discovered))
