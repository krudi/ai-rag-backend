import pytest
from fastapi import HTTPException

from src import security


def test_verified_claim_snake_case_true() -> None:
    assert security._is_verified_claim({"email_verified": True}) is True


def test_verified_claim_camel_case_true() -> None:
    assert security._is_verified_claim({"emailVerified": True}) is True


def test_verified_claim_string_true() -> None:
    assert security._is_verified_claim({"email_verified": "true"}) is True


def test_verified_claim_false_when_missing() -> None:
    assert security._is_verified_claim({}) is False


def test_jwt_rejects_missing_bearer() -> None:
    with pytest.raises(HTTPException) as exc:
        security.require_verified_user_jwt(None)
    assert exc.value.status_code == 401


def test_jwt_rejects_invalid_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(security, "_decode_verified_payload", lambda _token: (_ for _ in ()).throw(Exception("bad")))
    with pytest.raises(HTTPException) as exc:
        security.require_verified_user_jwt("Bearer wrong")
    assert exc.value.status_code == 401


def test_jwt_accepts_valid_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        security,
        "_decode_verified_payload",
        lambda _token: {"sub": "u1", "email_verified": True},
    )
    security.require_verified_user_jwt("Bearer valid-token")
