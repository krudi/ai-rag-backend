"""SQL helper utilities."""

from __future__ import annotations

import re

_IDENTIFIER_PATTERN = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def safe_identifier(value: str) -> str:
    """Validate SQL identifier (schema/table/column name)."""

    if not _IDENTIFIER_PATTERN.fullmatch(value):
        raise ValueError(
            f"Invalid SQL identifier '{value}'. Use only letters, digits, and underscore."
        )
    return value
