"""End-to-end Retrieval-Augmented Generation pipeline."""

from __future__ import annotations

import logging
import re
from collections.abc import AsyncIterator
from typing import Any

from ollama import AsyncClient

from src.models.schemas import ChatMessage, SourceReference
from src.retrieval.reranker import OllamaReranker
from src.retrieval.retriever import Retriever
from src.utils.errors import ExternalServiceError
from src.utils.resilience import retry_async

logger = logging.getLogger(__name__)


class RagPipeline:
    """Retrieve context chunks and generate answer with Ollama."""

    def __init__(
        self,
        base_url: str,
        model: str,
        retriever: Retriever,
        *,
        retrieval_candidate_multiplier: int = 3,
        retrieval_min_score: float = 0.15,
        reranker: OllamaReranker | None = None,
        max_context_chars: int = 12000,
        history_max_turns: int = 6,
        timeout_seconds: float = 60.0,
        max_retries: int = 2,
        retry_base_delay_ms: int = 250,
    ) -> None:
        self.model = model
        self.retriever = retriever
        self.retrieval_candidate_multiplier = max(1, retrieval_candidate_multiplier)
        self.retrieval_min_score = retrieval_min_score
        self.reranker = reranker
        self.max_context_chars = max(1000, max_context_chars)
        self.history_max_turns = max(0, history_max_turns)
        self.max_retries = max_retries
        self.retry_base_delay_ms = retry_base_delay_ms
        self._client = AsyncClient(host=base_url, timeout=timeout_seconds)

    async def search(
        self,
        question: str,
        top_k: int,
        filters: dict[str, list[str]] | None = None,
        collection_name: str | None = None,
    ) -> list[SourceReference]:
        """Retrieve and rerank sources without generating an answer."""

        candidate_k = max(top_k, top_k * self.retrieval_candidate_multiplier)
        hits = await self.retriever.retrieve(
            question,
            top_k=candidate_k,
            filters=filters,
            collection_name=collection_name,
        )
        if self.reranker is not None:
            hits = await self.reranker.rerank(question, hits, top_k=top_k)
        return self._build_sources(hits, top_k=top_k)

    async def answer(
        self,
        question: str,
        top_k: int,
        chat_history: list[ChatMessage] | None = None,
        filters: dict[str, list[str]] | None = None,
        collection_name: str | None = None,
    ) -> tuple[str, list[SourceReference]]:
        """Generate answer with source references."""

        sources, system_prompt, user_prompt = await self._prepare_generation_prompts(
            question=question,
            top_k=top_k,
            chat_history=chat_history or [],
            filters=filters,
            collection_name=collection_name,
        )
        response = await self._chat(system_prompt, user_prompt)
        answer = str(response["message"]["content"]).strip()
        if not answer:
            answer = "I don't know based on the indexed internal documentation."
        answer = self._append_citations_if_missing(answer, sources=sources, top_k=top_k)

        return answer, sources

    async def answer_stream(
        self,
        question: str,
        top_k: int,
        chat_history: list[ChatMessage] | None = None,
        filters: dict[str, list[str]] | None = None,
        collection_name: str | None = None,
    ) -> tuple[list[SourceReference], AsyncIterator[str]]:
        """Stream answer deltas and return resolved source metadata."""

        sources, system_prompt, user_prompt = await self._prepare_generation_prompts(
            question=question,
            top_k=top_k,
            chat_history=chat_history or [],
            filters=filters,
            collection_name=collection_name,
        )
        stream = await self._chat_stream(system_prompt, user_prompt)

        async def _consume_stream() -> AsyncIterator[str]:
            chunks: list[str] = []
            try:
                async for event in stream:
                    part = str(event.get("message", {}).get("content", ""))
                    if not part:
                        continue
                    chunks.append(part)
                    yield part
                answer_text = "".join(chunks).strip()
                suffix = self._citation_suffix(answer_text, sources=sources, top_k=top_k)
                if suffix:
                    yield suffix
            except Exception as exc:
                logger.exception("Streaming generation failed for model=%s", self.model)
                raise ExternalServiceError(
                    service="ollama",
                    operation="chat_stream",
                    message=f"Completion stream failed using model '{self.model}': {exc}",
                ) from exc

        return sources, _consume_stream()

    async def _prepare_generation_prompts(
        self,
        *,
        question: str,
        top_k: int,
        chat_history: list[ChatMessage],
        filters: dict[str, list[str]] | None,
        collection_name: str | None,
    ) -> tuple[list[SourceReference], str, str]:
        sources, history_block, context = await self._prepare_context(
            question=question,
            top_k=top_k,
            chat_history=chat_history,
            filters=filters,
            collection_name=collection_name,
        )
        if not sources:
            raise ExternalServiceError(
                service="retrieval",
                operation="prepare_context",
                message="No relevant sources found for the question",
                retryable=False,
            )
        if not context.strip():
            raise ExternalServiceError(
                service="retrieval",
                operation="prepare_context",
                message="Retrieved sources produced empty context",
                retryable=False,
            )
        system_prompt, user_prompt = self._build_prompts(
            question=question,
            history_block=history_block,
            context=context,
        )
        return sources, system_prompt, user_prompt

    async def _chat(self, system_prompt: str, user_prompt: str) -> Any:
        try:
            return await retry_async(
                lambda: self._client.chat(
                    model=self.model,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    options={"temperature": 0.1},
                ),
                retries=self.max_retries,
                base_delay_ms=self.retry_base_delay_ms,
            )
        except Exception as exc:
            logger.exception("Generation failed for model=%s", self.model)
            raise ExternalServiceError(
                service="ollama",
                operation="chat",
                message=f"Failed to generate completion using model '{self.model}': {exc}",
            ) from exc

    async def _chat_stream(self, system_prompt: str, user_prompt: str) -> AsyncIterator[Any]:
        try:
            return await retry_async(
                lambda: self._client.chat(
                    model=self.model,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    options={"temperature": 0.1},
                    stream=True,
                ),
                retries=self.max_retries,
                base_delay_ms=self.retry_base_delay_ms,
            )
        except Exception as exc:
            logger.exception("Streaming generation setup failed for model=%s", self.model)
            raise ExternalServiceError(
                service="ollama",
                operation="chat_stream",
                message=f"Failed to create completion stream using model '{self.model}': {exc}",
            ) from exc

    async def _prepare_context(
        self,
        question: str,
        top_k: int,
        chat_history: list[ChatMessage],
        filters: dict[str, list[str]] | None,
        collection_name: str | None,
    ) -> tuple[list[SourceReference], str, str]:
        sources = await self.search(
            question=question,
            top_k=top_k,
            filters=filters,
            collection_name=collection_name,
        )
        context = self._build_context(sources)
        history_block = self._build_history_block(chat_history)
        return sources, history_block, context

    @staticmethod
    def _build_prompts(question: str, history_block: str, context: str) -> tuple[str, str]:
        system_prompt = (
            "You are an internal assistant. Use only the provided context. "
            "If context is insufficient, say you do not know. "
            "Cite supporting snippets as [1], [2], etc."
        )
        user_prompt = (
            f"Conversation:\n{history_block}\n\nQuestion:\n{question}\n\nContext:\n{context}"
        )
        return system_prompt, user_prompt

    def _build_sources(self, hits: list[dict], top_k: int) -> list[SourceReference]:
        sources: list[SourceReference] = []
        seen_chunk_ids: set[str] = set()
        for hit in hits:
            payload = hit.get("payload", {})
            chunk_id = str(payload.get("chunk_id", ""))
            score = float(hit["score"])

            if score < self.retrieval_min_score:
                continue
            if chunk_id and chunk_id in seen_chunk_ids:
                continue

            headings = list(payload.get("headings", []))
            file_name = str(payload.get("file_name", ""))
            citation_path = " > ".join(headings) if headings else "(root)"
            citation_label = f"{file_name} > {citation_path}" if file_name else citation_path
            chunk_text = str(payload.get("text", ""))
            sources.append(
                SourceReference(
                    source_id=hit["id"],
                    citation_index=len(sources) + 1,
                    citation_label=citation_label,
                    citation_path=citation_path,
                    file_name=file_name,
                    file_path=str(payload.get("file_path", "")),
                    headings=headings,
                    score=score,
                    snippet=self._snippet(chunk_text),
                    chunk_text=chunk_text,
                )
            )
            if chunk_id:
                seen_chunk_ids.add(chunk_id)
            if len(sources) >= top_k:
                break
        return sources

    def _build_context(self, sources: list[SourceReference]) -> str:
        lines: list[str] = []
        current_chars = 0
        for idx, source in enumerate(sources, start=1):
            title = " > ".join(source.headings) if source.headings else "(root)"
            line = f"[{idx}] file={source.file_name} heading={title}\n{source.chunk_text}"
            line_chars = len(line) + 2
            if current_chars + line_chars > self.max_context_chars:
                break
            lines.append(line)
            current_chars += line_chars
        return "\n\n".join(lines)

    def _build_history_block(self, chat_history: list[ChatMessage]) -> str:
        if self.history_max_turns == 0 or not chat_history:
            return "(no prior conversation)"
        recent = chat_history[-self.history_max_turns :]
        return "\n".join(f"{msg.role}: {msg.content}" for msg in recent)

    def _append_citations_if_missing(
        self, answer: str, *, sources: list[SourceReference], top_k: int
    ) -> str:
        suffix = self._citation_suffix(answer, sources=sources, top_k=top_k)
        if not suffix:
            return answer
        return f"{answer}{suffix}"

    @staticmethod
    def _citation_suffix(answer: str, *, sources: list[SourceReference], top_k: int) -> str:
        if not sources or re.search(r"\[\d+\]", answer):
            return ""
        citations = " ".join(f"[{idx}]" for idx in range(1, min(len(sources), top_k) + 1))
        return f"\n\nSources: {citations}"

    @staticmethod
    def _snippet(text: str, max_chars: int = 220) -> str:
        compact = " ".join(text.split())
        if len(compact) <= max_chars:
            return compact
        return f"{compact[:max_chars].rstrip()}..."
