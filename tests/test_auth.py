from fastapi import FastAPI
from fastapi.testclient import TestClient
from jwt import InvalidTokenError

from src.auth import TenantAssertionMiddleware, TenantClaims
from src.tenancy import get_current_organization_id


class StubVerifier:
    def verify(self, token: str) -> TenantClaims:
        if token != "signed-token":
            raise InvalidTokenError("invalid")
        return TenantClaims(
            organization_id="organization-1",
            session_id="session-1",
            user_id="user-1",
        )


def build_client(configured: bool = True) -> TestClient:
    app = FastAPI()
    verifier = StubVerifier() if configured else None
    app.add_middleware(TenantAssertionMiddleware, verifier=verifier)

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/private")
    async def private() -> dict[str, str]:
        return {"organization_id": get_current_organization_id()}

    return TestClient(app)


def test_health_is_public() -> None:
    response = build_client().get("/health")

    assert response.status_code == 200


def test_private_routes_require_valid_signed_assertion() -> None:
    client = build_client()

    assert client.get("/private").status_code == 401
    assert client.get("/private", headers={"Authorization": "Bearer wrong"}).status_code == 401
    response = client.get(
        "/private",
        headers={
            "Authorization": "Bearer signed-token",
            "X-Organization-ID": "attacker-selected-organization",
        },
    )

    assert response.status_code == 200
    assert response.json() == {"organization_id": "organization-1"}


def test_private_routes_fail_closed_without_configuration() -> None:
    response = build_client(configured=False).get("/private")

    assert response.status_code == 503
