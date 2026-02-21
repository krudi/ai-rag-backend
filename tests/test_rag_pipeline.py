import pytest

from src.retrieval.rag_pipeline import RagPipeline


class DummyRetriever:
    async def retrieve(self, query: str, top_k: int, filters=None, collection_name=None):
        del query, top_k, filters, collection_name
        return [
            {
                "id": "1",
                "score": 0.9,
                "payload": {
                    "chunk_id": "doc-1",
                    "file_name": "Doc.md",
                    "file_path": "/tmp/Doc.md",
                    "headings": ["Intro"],
                    "text": "Important internal information.",
                },
            }
        ]


class DummyChatClient:
    async def chat(self, **kwargs):
        del kwargs
        return {"message": {"content": "Answer without explicit citation"}}


class DummyStreamingChatClient:
    async def chat(self, **kwargs):
        if kwargs.get("stream"):

            async def _iter():
                yield {"message": {"content": "Streamed answer"}}

            return _iter()
        return {"message": {"content": "unused"}}


@pytest.mark.asyncio
async def test_pipeline_appends_citations_when_missing() -> None:
    pipeline = RagPipeline(
        base_url="http://localhost:11434",
        model="qwen2.5:3b",
        retriever=DummyRetriever(),
    )
    pipeline._client = DummyChatClient()  # type: ignore[attr-defined]

    answer, sources = await pipeline.answer("test", top_k=1)
    assert sources
    assert "[1]" in answer
    assert sources[0].citation_label == "Doc.md > Intro"
    assert sources[0].citation_index == 1
    assert sources[0].snippet


@pytest.mark.asyncio
async def test_pipeline_stream_appends_citations_when_missing() -> None:
    pipeline = RagPipeline(
        base_url="http://localhost:11434",
        model="qwen2.5:3b",
        retriever=DummyRetriever(),
    )
    pipeline._client = DummyStreamingChatClient()  # type: ignore[attr-defined]

    sources, stream = await pipeline.answer_stream("test", top_k=1)
    chunks = [chunk async for chunk in stream]
    answer = "".join(chunks)

    assert sources
    assert "Streamed answer" in answer
    assert "[1]" in answer
