"""Settings base that fails loudly on missing configuration.

Doc 02 calls for exactly this: a service that cannot start correctly should not
start at all, with a message naming the variable. The failure mode we are designing
against is a service that boots happily with auth disabled because an env var was
misspelled.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Literal, Self

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Environment(StrEnum):
    """Deployment environments. ``local`` is the only one allowed to cut corners."""

    LOCAL = "local"
    DEV = "dev"
    TEST = "test"
    PROD = "prod"

    @property
    def is_production_like(self) -> bool:
        """Return whether this environment must enforce the full security posture."""
        return self in (Environment.DEV, Environment.PROD)


class BaseServiceSettings(BaseSettings):
    """Configuration every golden service shares.

    Values come from the environment (and ``.env`` locally -- never a committed
    ``.env``; see ``.env.example``). Secrets are *not* settings: they are Key Vault
    references resolved at startup through ``DefaultAzureCredential``.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
        validate_default=True,
    )

    service_name: str = Field(description="Logical service name; appears in every log line.")
    env: Environment = Field(default=Environment.LOCAL, description="Deployment environment.")
    service_version: str = Field(default="0.0.0", description="Set from the git SHA in CI.")

    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    log_json: bool = Field(default=True, description="False gives a readable console log.")

    otlp_endpoint: str | None = Field(
        default=None, description="OTLP/HTTP collector base URL, e.g. http://localhost:4318"
    )

    auth_enabled: bool = Field(default=True, description="Only ever False locally.")
    auth_issuer: str = Field(default="", description="Expected ``iss``.")
    auth_audience: str = Field(default="", description="Expected ``aud`` -- the API app ID URI.")
    auth_jwks_url: str = Field(default="", description="JWKS endpoint of the issuer.")

    key_vault_uri: str | None = Field(default=None, description="https://<name>.vault.azure.net")

    @field_validator("auth_issuer", "auth_audience", "auth_jwks_url", mode="before")
    @classmethod
    def _strip(cls, value: str | None) -> str:
        """Treat whitespace-only configuration as absent."""
        return (value or "").strip()

    @model_validator(mode="after")
    def _check_auth_is_configured(self) -> Self:
        """Refuse to start half-authenticated.

        Two separate rules, because they catch two different mistakes:
        auth on but unconfigured (typo in a variable name), and auth off in an
        environment where that is never acceptable (a bad deploy).
        """
        if self.auth_enabled:
            missing = [
                name
                for name in ("auth_issuer", "auth_audience", "auth_jwks_url")
                if not getattr(self, name)
            ]
            if missing:
                raise ValueError(
                    "auth_enabled is true but these settings are unset: "
                    + ", ".join(sorted(missing))
                    + ". Set them, or set AUTH_ENABLED=false (local only)."
                )
        elif self.env.is_production_like:
            raise ValueError(
                f"auth_enabled=false is not permitted in env={self.env.value}. "
                "This is the one setting that must never be relaxed outside local dev."
            )
        return self

    @model_validator(mode="after")
    def _check_telemetry_in_azure(self) -> Self:
        """A deployed service with nowhere to send traces is invisible; say so early."""
        if self.env.is_production_like and not self.otlp_endpoint:
            raise ValueError(
                f"otlp_endpoint must be set in env={self.env.value}; "
                "an unobservable deployment fails the definition of done."
            )
        return self
