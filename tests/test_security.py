from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from src import security


def test_api_key_allows_when_not_configured(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(security, "get_settings", lambda: SimpleNamespace(backend_api_key=None))
    security.require_backend_api_key(None)


def test_api_key_rejects_invalid_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(security, "get_settings", lambda: SimpleNamespace(backend_api_key="secret"))
    with pytest.raises(HTTPException) as exc:
        security.require_backend_api_key("wrong")
    assert exc.value.status_code == 401


def test_api_key_accepts_valid_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(security, "get_settings", lambda: SimpleNamespace(backend_api_key="secret"))
    security.require_backend_api_key("secret")
