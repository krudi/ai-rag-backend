"""Language detection and metadata extraction for ingested documents."""

from __future__ import annotations

import langid  # type: ignore[import-untyped]
from pydantic import BaseModel, Field
from pydantic_ai import Agent
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.output import PromptedOutput
from pydantic_ai.providers.ollama import OllamaProvider

_SUPPORTED_LANGS = {"en", "de", "pl"}


class ExtractedMetadata(BaseModel):
    language: str
    keywords: list[str]
    document_type: str
    author: str | None
    department: str | None
    confidentiality: str


class LLMMetadataPayload(BaseModel):
    language: str = Field(default="unknown")
    keywords: list[str] = Field(default_factory=list)
    document_type: str = Field(default="unknown")
    author: str | None = None
    department: str | None = None
    confidentiality: str = Field(default="unspecified")


class MetadataExtractor:
    """Strict PydanticAI metadata extraction (no heuristic fallback)."""

    def __init__(self, base_url: str, model: str) -> None:
        ollama_base = self._normalize_ollama_base_url(base_url)
        pydantic_model = OpenAIChatModel(
            model,
            provider=OllamaProvider(base_url=ollama_base),
        )
        self._agent = Agent(
            model=pydantic_model,
            output_type=PromptedOutput(LLMMetadataPayload),
            instructions=(
                "Extract metadata from internal documents. "
                "Supported languages are English (en), German (de), and Polish (pl). "
                "Return structured output only. "
                "language must be en/de/pl/unknown. "
                "keywords must have at most 12 entries. "
                "document_type should be one of invoice/contract/policy/manual/report/"
                "letter/unknown. "
                "department should be Finance/HR/Legal/IT/Operations when present, "
                "otherwise null. "
                "confidentiality should be restricted/confidential/internal/public/"
                "unspecified."
            ),
            retries=1,
        )

    async def extract(self, text: str) -> ExtractedMetadata:
        if not text.strip():
            raise ValueError("Metadata extraction requires non-empty text")

        language_hint = self.detect_language(text)
        sample = text[:12000]
        prompt = (
            f"Detected language hint: {language_hint}\n"
            "Extract metadata for this internal document text:\n"
            f"{sample}"
        )

        result = await self._agent.run(prompt)
        payload = result.output
        return self._normalize_payload(payload)

    @staticmethod
    def detect_language(text: str) -> str:
        if not text.strip():
            return "unknown"
        detected, _score = langid.classify(text)
        return detected if detected in _SUPPORTED_LANGS else "unknown"

    @staticmethod
    def _normalize_ollama_base_url(base_url: str) -> str:
        trimmed = base_url.rstrip("/")
        if trimmed.endswith("/v1"):
            return trimmed
        return f"{trimmed}/v1"

    @staticmethod
    def _normalize_payload(payload: LLMMetadataPayload) -> ExtractedMetadata:
        language = payload.language if payload.language in _SUPPORTED_LANGS else "unknown"
        keywords = [kw.strip() for kw in payload.keywords if kw and kw.strip()][:12]

        author = payload.author.strip() if isinstance(payload.author, str) else None
        department = payload.department.strip() if isinstance(payload.department, str) else None

        return ExtractedMetadata(
            language=language,
            keywords=keywords,
            document_type=payload.document_type.strip() or "unknown",
            author=author or None,
            department=department or None,
            confidentiality=payload.confidentiality.strip() or "unspecified",
        )
