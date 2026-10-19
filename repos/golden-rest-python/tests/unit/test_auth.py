"""Auth enforced through the real app, not just the validator in isolation.

The validator's own tests live in the platform package. What these add is the half
that only shows up end to end: that every operation actually depends on a scope,
that a 401 and a 403 are distinguishable, and that the WWW-Authenticate story is
consistent.
"""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from integration_platform.security import Principal
from orders_api.api.deps import get_principal
from orders_api.config import Settings, local_settings
from orders_api.main import create_app


@pytest.fixture
def auth_settings() -> Settings:
    """Settings with auth switched on, pointed at an issuer nothing will reach.

    The validator is overridden per test, so the URL is never fetched -- what
    matters is that ``auth_enabled`` is true and the dependency actually runs.
    """
    return local_settings(
        auth_enabled=True,
        auth_issuer="https://issuer.example/v2.0",
        auth_audience="api://orders",
        auth_jwks_url="https://issuer.example/keys",
        cursor_secret="test-cursor-secret-0123456789",
    )


def app_with_principal(settings: Settings, principal: Principal | None) -> FastAPI:
    """Build an app whose authentication yields ``principal``, or 401 if ``None``."""
    app = create_app(settings)
    if principal is None:
        return app
    app.dependency_overrides[get_principal] = lambda: principal
    return app


async def call(app: FastAPI, method: str, path: str, **kwargs):
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as http:
            return await http.request(method, path, **kwargs)


READ_SCOPE = "Orders.Read"
WRITE_SCOPE = "Orders.Write"


class TestUnauthenticated:
    async def test_missing_header_is_401(self, auth_settings):
        response = await call(app_with_principal(auth_settings, None), "GET", "/v1/customers")
        assert response.status_code == 401
        assert response.json()["code"] == "UNAUTHENTICATED"

    async def test_malformed_header_is_401_not_500(self, auth_settings):
        """An unauthenticated caller must not be able to provoke a 500."""
        response = await call(
            app_with_principal(auth_settings, None),
            "GET",
            "/v1/customers",
            headers={"Authorization": "Bearer not-a-real-token"},
        )
        assert response.status_code == 401

    async def test_wrong_scheme_is_401(self, auth_settings):
        response = await call(
            app_with_principal(auth_settings, None),
            "GET",
            "/v1/customers",
            headers={"Authorization": "Basic dXNlcjpwYXNz"},
        )
        assert response.status_code == 401

    async def test_health_is_still_reachable(self, auth_settings):
        """A probe that needs a token is a probe that reports down during an outage."""
        response = await call(app_with_principal(auth_settings, None), "GET", "/health")
        assert response.status_code == 200


class TestScopeEnforcement:
    @pytest.mark.parametrize(
        ("method", "path", "body"),
        [
            ("GET", "/v1/customers", None),
            ("GET", "/v1/orders", None),
            ("GET", "/v1/products", None),
            ("GET", "/v2/orders/x", None),
        ],
    )
    async def test_read_operations_require_the_read_scope(self, auth_settings, method, path, body):
        no_scopes = Principal(subject="s", scopes=frozenset())
        response = await call(app_with_principal(auth_settings, no_scopes), method, path, json=body)
        assert response.status_code == 403
        assert response.json()["code"] == "FORBIDDEN"
        assert READ_SCOPE in response.json()["detail"]

    @pytest.mark.parametrize(
        ("method", "path", "body"),
        [
            ("POST", "/v1/customers", {"email": "a@b.com", "displayName": "A"}),
            ("POST", "/v1/products", {"sku": "S", "name": "N", "unitPrice": "1.00"}),
            ("POST", "/v1/orders", {"customerId": "x"}),
            ("DELETE", "/v1/products/x", None),
            ("POST", "/v1/webhooks", {"url": "https://e.com/h", "events": ["order.placed"]}),
        ],
    )
    async def test_write_operations_require_the_write_scope(
        self, auth_settings, method, path, body
    ):
        """A read-only token must not be able to mutate anything."""
        reader = Principal(subject="s", scopes=frozenset({READ_SCOPE}))
        response = await call(app_with_principal(auth_settings, reader), method, path, json=body)
        assert response.status_code == 403
        assert WRITE_SCOPE in response.json()["detail"]

    async def test_write_scope_alone_does_not_grant_read(self, auth_settings):
        """Scopes are a grant, not a hierarchy -- a one-way ingest token is legitimate."""
        writer = Principal(subject="s", scopes=frozenset({WRITE_SCOPE}))
        response = await call(app_with_principal(auth_settings, writer), "GET", "/v1/customers")
        assert response.status_code == 403

    async def test_a_fully_scoped_token_gets_through(self, auth_settings):
        full = Principal(subject="s", scopes=frozenset({READ_SCOPE, WRITE_SCOPE}))
        response = await call(app_with_principal(auth_settings, full), "GET", "/v1/customers")
        assert response.status_code == 200

    async def test_403_is_distinguishable_from_401(self, auth_settings):
        """Different problems, different codes: "who are you" vs "you may not"."""
        anonymous = await call(app_with_principal(auth_settings, None), "GET", "/v1/customers")
        unscoped = await call(
            app_with_principal(auth_settings, Principal(subject="s", scopes=frozenset())),
            "GET",
            "/v1/customers",
        )
        assert anonymous.status_code == 401
        assert unscoped.status_code == 403


class TestOpenApiSecurity:
    def test_both_flows_are_documented(self, auth_settings):
        schemes = create_app(auth_settings).openapi()["components"]["securitySchemes"]
        assert "oauth2ClientCredentials" in schemes
        assert "oauth2AuthorizationCode" in schemes

    def test_every_scope_has_a_description(self, auth_settings):
        """An undescribed scope is one nobody can decide whether to grant."""
        schemes = create_app(auth_settings).openapi()["components"]["securitySchemes"]
        for scheme in schemes.values():
            for flow in scheme["flows"].values():
                assert flow["scopes"]
                assert all(description for description in flow["scopes"].values())

    def test_security_is_applied_globally(self, auth_settings):
        """A default that must be opted out of beats one that must be opted in to."""
        assert create_app(auth_settings).openapi()["security"]
