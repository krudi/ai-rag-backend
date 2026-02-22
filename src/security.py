"""JWT auth dependency for backend API access."""

from __future__ import annotations

import logging
from functools import lru_cache
from typing import Any

import jwt
from fastapi import Header, HTTPException
from jwt import InvalidTokenError, PyJWKClient

from src.config import get_settings

logger = logging.getLogger(__name__)


@lru_cache(maxsize=4)
def _jwks_client(jwks_url: str) -> PyJWKClient:
    return PyJWKClient(jwks_url)


def _is_verified_claim(payload: dict[str, Any]) -> bool:
    value = payload.get("email_verified")
    if value is None:
        value = payload.get("emailVerified")

    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() == "true"
    if isinstance(value, (int, float)):
        return value == 1
    return False


def _decode_verified_payload(token: str) -> dict[str, Any]:
    settings = get_settings()
    signing_key = _jwks_client(settings.auth_jwks_url).get_signing_key_from_jwt(token)
    payload = jwt.decode(
        token,
        signing_key.key,
        algorithms=["EdDSA", "ES256", "PS256", "RS256", "ES512"],
        audience=settings.auth_audience,
        issuer=settings.auth_issuer,
    )
    if not _is_verified_claim(payload):
        raise HTTPException(
            status_code=403,
            detail={"code": "forbidden", "message": "Email is not verified"},
        )
    return payload


def _unauthorized(message: str) -> HTTPException:
    return HTTPException(
        status_code=401,
        detail={"code": "unauthorized", "message": message},
    )


def _extract_bearer_token(authorization: str | None) -> str:
    header = (authorization or "").strip()
    if not header.lower().startswith("bearer "):
        raise _unauthorized("Missing Bearer token")
    token = header[7:].strip()
    if not token:
        raise _unauthorized("Missing Bearer token")
    return token


def require_verified_user_jwt(authorization: str | None = Header(default=None)) -> None:
    """Validate Bearer JWT issued by Better Auth and require verified email."""

    token = _extract_bearer_token(authorization)
    try:
        _decode_verified_payload(token)
    except HTTPException:
        raise
    except InvalidTokenError:
        logger.warning("JWT validation failed: invalid token")
        raise _unauthorized("Invalid token") from None
    except Exception:
        logger.exception("JWT validation failed: unexpected verification error")
        raise _unauthorized("Token verification failed") from None
