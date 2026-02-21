"""Typed service errors for consistent API error mapping."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class ExternalServiceError(Exception):
    """Raised when an external dependency call fails."""

    service: str
    operation: str
    message: str
    retryable: bool = True

    def __str__(self) -> str:
        return f"{self.service}:{self.operation}: {self.message}"
