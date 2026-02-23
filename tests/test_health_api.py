from types import SimpleNamespace

from fastapi.testclient import TestClient

import src.api.health as health_api
from src.main import app


def test_health_reports_ok_when_all_dependencies_are_ok(monkeypatch) -> None:
    checks = SimpleNamespace(
        postgres=SimpleNamespace(status="ok", message="ok"),
        redis=SimpleNamespace(status="ok", message="ok"),
        provider=SimpleNamespace(status="ok", message="ok"),
    )
    async def _fake_checks(_settings):
        return checks

    monkeypatch.setattr(health_api, "get_dependency_checks", _fake_checks)

    client = TestClient(app)
    response = client.get("/health")

    payload = response.json()
    assert response.status_code == 200
    assert payload["status"] == "ok"
    assert payload["dependencies"]["postgres"]["status"] == "ok"
    assert payload["dependencies"]["redis"]["status"] == "ok"
    assert payload["dependencies"]["provider"]["status"] == "ok"


def test_health_deps_reports_degraded_when_dependency_fails(monkeypatch) -> None:
    checks = SimpleNamespace(
        postgres=SimpleNamespace(status="ok", message="ok"),
        redis=SimpleNamespace(status="error", message="connection refused"),
        provider=SimpleNamespace(status="ok", message="ok"),
    )
    async def _fake_checks(_settings):
        return checks

    monkeypatch.setattr(health_api, "get_dependency_checks", _fake_checks)

    client = TestClient(app)
    response = client.get("/health/deps")

    payload = response.json()
    assert response.status_code == 200
    assert payload["status"] == "degraded"
    assert payload["dependencies"]["redis"]["status"] == "error"
    assert payload["dependencies"]["redis"]["message"] == "connection refused"


def test_health_live_returns_ok_without_dependencies() -> None:
    client = TestClient(app)
    response = client.get("/health/live")

    payload = response.json()
    assert response.status_code == 200
    assert payload["status"] == "ok"
    assert payload.get("dependencies") is None


def test_health_ready_returns_dependency_payload(monkeypatch) -> None:
    checks = SimpleNamespace(
        postgres=SimpleNamespace(status="ok", message="ok"),
        redis=SimpleNamespace(status="ok", message="ok"),
        provider=SimpleNamespace(status="ok", message="ok"),
    )

    async def _fake_checks(_settings):
        return checks

    monkeypatch.setattr(health_api, "get_dependency_checks", _fake_checks)

    client = TestClient(app)
    response = client.get("/health/ready")

    payload = response.json()
    assert response.status_code == 200
    assert payload["status"] == "ok"
    assert payload["dependencies"]["provider"]["status"] == "ok"
