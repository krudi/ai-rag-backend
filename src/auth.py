"""Signed tenant authentication boundary for private MCP transports."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any, Protocol

import jwt
from jwt import InvalidTokenError, PyJWKClient
from starlette.types import ASGIApp, Receive, Scope, Send

from src.tenancy import (
    reset_current_organization_id,
    set_current_organization_id,
    validate_organization_id,
)


@dataclass(frozen=True, slots=True)
class TenantClaims:
    """The minimum signed identity context accepted by the RAG service."""

    organization_id: str
    session_id: str
    user_id: str


class TenantAssertionVerifier:
    """Verify short-lived Better Auth assertions against its rotating JWKS."""

    def __init__(self, *, jwks_url: str, issuer: str, audience: str) -> None:
        self.issuer = issuer
        self.audience = audience
        self.jwks_client = PyJWKClient(jwks_url, cache_keys=True, lifespan=300)

    def verify(self, token: str) -> TenantClaims:
        if not token or len(token) > 8192:
            raise InvalidTokenError("Invalid bearer token")

        signing_key = self.jwks_client.get_signing_key_from_jwt(token)
        payload: dict[str, Any] = jwt.decode(
            token,
            signing_key.key,
            algorithms=["ES256"],
            audience=self.audience,
            issuer=self.issuer,
            leeway=10,
            options={
                "require": ["aud", "exp", "iat", "iss", "jti", "nbf", "sub"],
            },
        )

        if "rag:query" not in str(payload.get("scope", "")).split():
            raise InvalidTokenError("Required scope is missing")

        organization_id = validate_organization_id(str(payload.get("organization_id", "")))
        session_id = str(payload.get("session_id", "")).strip()
        user_id = str(payload.get("sub", "")).strip()
        if not session_id or len(session_id) > 256 or not user_id or len(user_id) > 256:
            raise InvalidTokenError("Required identity claim is missing")

        return TenantClaims(
            organization_id=organization_id,
            session_id=session_id,
            user_id=user_id,
        )


class TenantVerifier(Protocol):
    def verify(self, token: str) -> TenantClaims: ...


class TenantAssertionMiddleware:
    """Bind tenant context exclusively from a verified, audience-bound JWT."""

    def __init__(self, app: ASGIApp, verifier: TenantVerifier | None) -> None:
        self.app = app
        self.verifier = verifier

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope.get("path") in {"/health", "/ready"}:
            await self.app(scope, receive, send)
            return

        if self.verifier is None:
            await self._respond(send, 503, b"Backend authentication is not configured")
            return

        authorization = self._header(scope, b"authorization")
        scheme, separator, bearer = authorization.partition(" ")
        if separator != " " or scheme.lower() != "bearer" or not bearer:
            await self._respond(send, 401, b"Unauthorized", authenticate=True)
            return

        try:
            claims = await asyncio.to_thread(self.verifier.verify, bearer)
        except (InvalidTokenError, ValueError):
            await self._respond(send, 401, b"Unauthorized", authenticate=True)
            return

        token = set_current_organization_id(claims.organization_id)
        try:
            await self.app(scope, receive, send)
        finally:
            reset_current_organization_id(token)

    @staticmethod
    def _header(scope: Scope, name: bytes) -> str:
        return next(
            (
                value.decode("latin-1")
                for key, value in scope.get("headers", [])
                if key.lower() == name
            ),
            "",
        )

    @staticmethod
    async def _respond(
        send: Send,
        status_code: int,
        body: bytes,
        *,
        authenticate: bool = False,
    ) -> None:
        headers = [(b"content-type", b"text/plain; charset=utf-8")]
        if authenticate:
            headers.append((b"www-authenticate", b"Bearer"))
        await send({"type": "http.response.start", "status": status_code, "headers": headers})
        await send({"type": "http.response.body", "body": body})
