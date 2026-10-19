"""Service configuration.

Extends the shared :class:`~integration_platform.config.BaseServiceSettings`, which
already refuses to start half-authenticated or unobservable. Everything added here
is specific to this service.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Self

from pydantic import Field, model_validator
from pydantic_settings import SettingsConfigDict

from integration_platform.config import BaseServiceSettings, Environment


class Settings(BaseServiceSettings):
    """Configuration for the orders API."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
        env_prefix="",
    )

    service_name: str = "orders-api"

    database_url: str = Field(
        default="",
        description=(
            "SQLAlchemy async URL, e.g. postgresql+asyncpg://user@host/db. Empty "
            "selects the in-memory repositories -- local dev and tests only."
        ),
    )
    database_pool_size: int = Field(default=5, ge=1, le=50)
    database_echo: bool = Field(default=False, description="Log every statement. Noisy.")

    cursor_secret: str = Field(
        default="local-dev-cursor-secret-change-me",
        min_length=16,
        description="HMAC key for pagination cursors. Key Vault in Azure.",
    )

    public_base_url: str = Field(
        default="http://localhost:8000",
        description="How callers reach this service; used to build Location headers.",
    )

    webhook_timeout_seconds: float = Field(default=5.0, gt=0, le=30)
    webhook_max_attempts: int = Field(default=5, ge=1, le=10)

    scope_read: str = Field(default="Orders.Read", description="Scope required to read.")
    scope_write: str = Field(default="Orders.Write", description="Scope required to write.")

    @property
    def use_in_memory_repositories(self) -> bool:
        """Return whether the service runs without a database."""
        return not self.database_url

    @model_validator(mode="after")
    def _check_persistence(self) -> Self:
        """A deployed service with no database is a demo, not a deployment."""
        if self.env.is_production_like and self.use_in_memory_repositories:
            raise ValueError(
                f"database_url must be set in env={self.env.value}; the in-memory "
                "repositories exist for local dev and tests only."
            )
        if self.env.is_production_like and self.cursor_secret.startswith("local-dev-"):
            raise ValueError(
                "cursor_secret still holds its local default. Resolve it from Key Vault."
            )
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the process-wide settings, built once.

    Cached because reading and validating the environment on every request is
    wasted work, and because a mid-process config change would be worse than
    useless. Tests clear the cache via ``get_settings.cache_clear()``.
    """
    return Settings()


def local_settings(**overrides: object) -> Settings:
    """Build settings for a test or a local script, auth off by default."""
    defaults: dict[str, object] = {
        "env": Environment.LOCAL,
        "auth_enabled": False,
        "log_json": False,
        "service_version": "0.0.0-test",
    }
    return Settings(**{**defaults, **overrides})  # type: ignore[arg-type]
