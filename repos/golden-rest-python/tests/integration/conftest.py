"""Integration fixtures: a real Postgres in a throwaway container.

CI gate 7. These run the *same behavioural assertions* as the unit suite, against
the SQLAlchemy repositories instead of the in-memory ones. That is the point: the
in-memory implementations are only trustworthy as test doubles for as long as
something proves they behave like the real thing.

Skipped automatically when Docker is unavailable, so ``pytest`` on a laptop without
Docker Desktop running still does something useful instead of erroring.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from orders_api.config import local_settings
from orders_api.main import create_app

pytestmark = pytest.mark.integration

SCHEMA = Path(__file__).resolve().parents[2] / "scripts" / "schema.sql"


def _docker_is_available() -> bool:
    try:
        import docker
    except ImportError:
        return False
    try:
        docker.from_env().ping()
    except Exception:
        return False
    return True


@pytest.fixture(scope="session")
def postgres_url() -> Iterator[str]:
    """Start a Postgres container for the session and return an asyncpg URL."""
    if not _docker_is_available():
        pytest.skip("Docker is not available; integration tests need testcontainers")

    from testcontainers.community.postgres import PostgresContainer

    with PostgresContainer("postgres:16-alpine", driver="asyncpg") as container:
        yield container.get_connection_url()


@pytest.fixture(scope="session")
def schema_sql() -> str:
    """The generated bootstrap schema -- the same file compose applies."""
    return SCHEMA.read_text(encoding="utf-8")


@pytest.fixture
async def fresh_schema(postgres_url: str, schema_sql: str) -> None:
    """Drop and recreate the schema, so every test starts from empty tables.

    Dropping and recreating rather than truncating: a test that passes only because
    a previous test left an index warm is a test that lies.
    """
    engine = create_async_engine(postgres_url)
    async with engine.begin() as connection:
        from sqlalchemy import text

        # asyncpg runs one statement per call, so these are two calls.
        await connection.execute(text("DROP SCHEMA public CASCADE"))
        await connection.execute(text("CREATE SCHEMA public"))
        # Drop comment lines first: a ";" inside a comment would split a statement.
        code = "\n".join(
            line for line in schema_sql.splitlines() if not line.lstrip().startswith("--")
        )
        for statement in filter(None, (s.strip() for s in code.split(";"))):
            await connection.execute(text(statement))
    await engine.dispose()


@pytest.fixture
async def pg_app(postgres_url: str, fresh_schema: None) -> AsyncIterator[FastAPI]:
    """An app wired to the container, with a freshly-created schema per test."""
    settings = local_settings(
        database_url=postgres_url,
        cursor_secret="integration-cursor-secret-0123456789",
    )
    app = create_app(settings)
    async with app.router.lifespan_context(app):
        yield app


@pytest.fixture
async def pg_client(pg_app: FastAPI) -> AsyncIterator[AsyncClient]:
    """An HTTP client driving the Postgres-backed app."""
    transport = ASGITransport(app=pg_app)
    async with AsyncClient(transport=transport, base_url="http://test") as http:
        yield http


@pytest.fixture
async def pg_session_factory(
    postgres_url: str, fresh_schema: None
) -> AsyncIterator[async_sessionmaker]:
    """A session factory on a fresh schema, for tests that drive the repositories directly."""
    engine = create_async_engine(postgres_url)
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()
