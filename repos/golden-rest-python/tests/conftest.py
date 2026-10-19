"""Shared fixtures.

The app under test is built by the same factory production uses, with in-memory
repositories and auth disabled. Nothing here monkeypatches the application --
if a test needs different behaviour it passes different settings, which keeps the
tests honest about what is actually configurable.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from orders_api.config import Settings, local_settings
from orders_api.domain.models import Customer, Product
from orders_api.exports import ExportService, set_export_service
from orders_api.main import create_app


@pytest.fixture
def settings() -> Settings:
    """Settings for a test app: local, no auth, no database, no telemetry export."""
    return local_settings(cursor_secret="test-cursor-secret-0123456789")


@pytest.fixture
def app(settings: Settings) -> FastAPI:
    """A fully-wired application backed by the in-memory repositories."""
    return create_app(settings)


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[AsyncClient]:
    """An HTTP client driving the app in-process.

    ``ASGITransport`` rather than a live server: real routing, real middleware,
    real serialisation, no socket. Everything short of the network is exercised,
    and the suite stays fast enough that nobody skips it.
    """
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as http:
            yield http


@pytest.fixture
def exports() -> ExportService:
    """A fresh export service, so webhook state does not leak between tests."""
    service = ExportService(timeout_seconds=1.0, max_attempts=2)
    set_export_service(service)
    return service


@pytest.fixture
async def seeded(client: AsyncClient) -> dict[str, str]:
    """Create one customer and one product, returning their IDs."""
    customer = await client.post(
        "/v1/customers",
        json={"email": "ada@example.com", "displayName": "Ada Lovelace"},
    )
    product = await client.post(
        "/v1/products",
        json={"sku": "widget-1", "name": "Widget", "unitPrice": "19.99"},
    )
    return {"customer_id": customer.json()["id"], "product_id": product.json()["id"]}


@pytest.fixture
def a_customer() -> Customer:
    """A domain customer, for tests that do not need HTTP."""
    return Customer.create(email="grace@example.com", display_name="Grace Hopper")


@pytest.fixture
def a_product() -> Product:
    """A domain product, for tests that do not need HTTP."""
    return Product.create(sku="widget-1", name="Widget", unit_price=Decimal("19.99"))


@pytest.fixture(scope="session")
def repo_root() -> Path:
    """Path to the repo root, for the tests that read contracts/ off disk."""
    return Path(__file__).resolve().parents[1]
