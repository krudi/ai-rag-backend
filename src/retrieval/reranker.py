"""Reranking utilities for retrieved chunks."""

from __future__ import annotations

import json
import logging
import re

from ollama import AsyncClient

logger = logging.getLogger(__name__)


class OllamaReranker:
    """Rerank retrieval hits using Ollama JSON ranking."""

    def __init__(
        self,
        base_url: str,
        model: str,
        *,
        enabled: bool = True,
        top_n: int = 8,
        timeout_seconds: float = 20.0,
    ) -> None:
        self.enabled = enabled
        self.top_n = max(1, top_n)
        self._client = AsyncClient(host=base_url, timeout=timeout_seconds)
        self._model = model

    async def rerank(self, query: str, hits: list[dict], top_k: int) -> list[dict]:
        if not hits:
            return []
        candidate_count = min(len(hits), max(top_k, self.top_n))
        candidates = hits[:candidate_count]
        if not self.enabled:
            return candidates[:top_k]

        ranking = await self._rank_with_llm(query, candidates)
        ranked = [candidates[idx] for idx in ranking if 0 <= idx < len(candidates)]
        seen = {id(item) for item in ranked}
        ranked.extend(item for item in candidates if id(item) not in seen)
        return ranked[:top_k]

    async def _rank_with_llm(self, query: str, candidates: list[dict]) -> list[int]:
        chunks = []
        for idx, hit in enumerate(candidates):
            payload = hit.get("payload", {})
            text = str(payload.get("text", ""))
            chunks.append({"idx": idx, "text": text[:1200]})

        system_prompt = (
            "Rank document chunks by relevance to the query. "
            'Return strict JSON object: {"ranking":[indices...]}.'
        )
        user_prompt = json.dumps(
            {
                "query": query,
                "chunks": chunks,
                "instructions": "Most relevant first. Include each index at most once.",
            },
            ensure_ascii=False,
        )

        response = await self._client.chat(
            model=self._model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            format="json",
            options={"temperature": 0.0},
        )
        content = str(response.get("message", {}).get("content", "")).strip()
        parsed = json.loads(self._strip_code_fences(content))
        ranking = parsed.get("ranking", [])
        if not isinstance(ranking, list):
            raise ValueError("Invalid rerank response shape")

        cleaned: list[int] = []
        for item in ranking:
            if isinstance(item, int):
                cleaned.append(item)
            elif isinstance(item, str) and item.isdigit():
                cleaned.append(int(item))
        if not cleaned:
            raise ValueError("Empty rerank ranking")
        return cleaned

    @staticmethod
    def _strip_code_fences(text: str) -> str:
        if text.startswith("```"):
            text = re.sub(r"^```(?:json)?\s*", "", text)
            text = re.sub(r"\s*```$", "", text)
        return text.strip()
