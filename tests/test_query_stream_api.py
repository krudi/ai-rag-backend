from fastapi.testclient import TestClient
from llama_index.core.base.response.schema import AsyncStreamingResponse as LlamaAsyncStreamingResponse

import src.api.query as query_api
from src.main import app
from src.security import require_verified_user_jwt


def _auth_bypass() -> None:
    return None


class _FakeEngine:
    def __init__(self) -> None:
        self.last_question = ""

    async def aquery(self, question: str):
        self.last_question = question
        async def _gen():
            for token in ["Hello", " ", "world"]:
                yield token

        return LlamaAsyncStreamingResponse(response_gen=_gen(), source_nodes=[])


def test_query_stream_emits_multiple_token_events_and_uses_history(monkeypatch) -> None:
    fake_engine = _FakeEngine()
    captured_kwargs: dict[str, object] = {}

    def _build_query_engine(**kwargs):
        captured_kwargs.update(kwargs)
        return fake_engine

    monkeypatch.setattr(query_api, "build_query_engine", _build_query_engine)

    app.dependency_overrides[require_verified_user_jwt] = _auth_bypass
    try:
        client = TestClient(app)
        response = client.post(
            "/query/stream",
            json={
                "question": "current",
                "chat_history": [
                    {"role": "user", "content": "previous user"},
                    {"role": "assistant", "content": "previous assistant"},
                ],
            },
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert captured_kwargs["streaming"] is True
    assert captured_kwargs["use_async"] is True
    assert "previous user" in fake_engine.last_question
    assert "event: token" in response.text
    assert "\"delta\": \"Hello\"" in response.text
    assert "\"delta\": \" \"" in response.text
    assert "\"delta\": \"world\"" in response.text
    assert "event: done" in response.text
    assert "\"answer\": \"Hello world\\n\\nNo confident sources found.\"" in response.text
