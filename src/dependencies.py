"""Dependency wiring for FastAPI handlers."""

from src.config import Settings, get_settings


def app_settings() -> Settings:
    return get_settings()
