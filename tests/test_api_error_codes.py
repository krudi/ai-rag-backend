from pathlib import Path

from fastapi.testclient import TestClient

import src.api.documents as documents_api
import src.api.query as query_api
from src.main import app
from src.security import require_verified_user_jwt


def _auth_bypass() -> None:
    return None


def test_query_returns_provider_auth_failed_code(monkeypatch) -> None:
    class FailingEngine:
        def query(self, _question: str) -> object:
            raise RuntimeError("OpenAI API key is invalid")

    monkeypatch.setattr(query_api, "build_query_engine", lambda **kwargs: FailingEngine())

    app.dependency_overrides[require_verified_user_jwt] = _auth_bypass
    try:
        client = TestClient(app)
        response = client.post("/query", json={"question": "What is this?"})
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 502
    assert response.json()["detail"]["code"] == "provider_auth_failed"


def test_query_returns_empty_corpus_code(monkeypatch) -> None:
    class FailingEngine:
        def query(self, _question: str) -> object:
            raise RuntimeError("index is empty")

    monkeypatch.setattr(query_api, "build_query_engine", lambda **kwargs: FailingEngine())

    app.dependency_overrides[require_verified_user_jwt] = _auth_bypass
    try:
        client = TestClient(app)
        response = client.post("/query", json={"question": "What is this?"})
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "empty_corpus"


def test_ingest_returns_embedding_dimension_mismatch_code(monkeypatch, tmp_path: Path) -> None:
    (tmp_path / "doc.pdf").write_bytes(b"%PDF-1.4\n%%EOF")

    def _failing_run(*args, **kwargs) -> int:
        raise RuntimeError("embedding dimension mismatch: expected 1024 got 768")

    monkeypatch.setattr(documents_api, "run", _failing_run)

    app.dependency_overrides[require_verified_user_jwt] = _auth_bypass
    try:
        client = TestClient(app)
        response = client.post("/ingest", json={"folder_path": str(tmp_path)})
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "embedding_dimension_mismatch"
