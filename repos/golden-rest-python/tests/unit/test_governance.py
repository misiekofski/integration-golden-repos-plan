"""The governance gates, tested as code rather than asserted as policy.

Doc 02 calls the deprecation rule "the clearest example in the whole programme of
governance implemented as a build gate instead of a policy document". A build gate
that is not itself tested is a policy document with extra steps.
"""

from __future__ import annotations

from datetime import date

import pytest
import yaml

from integration_platform.config import Environment
from orders_api.config import Settings
from orders_api.deprecation import (
    DeprecationEntry,
    DeprecationRegister,
    check_deprecations,
)

SPEC_PATH = "contracts/openapi.yaml"


def _spec_with(operation: dict) -> dict:
    return {"paths": {"/things": {"get": operation}}}


def _entry(**overrides) -> DeprecationEntry:
    defaults = {
        "operation_id": "getThing",
        "deprecated_on": date(2026, 1, 1),
        "sunset_on": date(2027, 1, 1),
        "replacement": "listThings",
        "reason": "Superseded.",
    }
    return DeprecationEntry(**{**defaults, **overrides})


class TestDeprecationGate:
    def test_passes_when_spec_and_register_agree(self):
        spec = _spec_with({"operationId": "getThing", "deprecated": True})
        register = DeprecationRegister(deprecations=[_entry()])
        assert check_deprecations(spec, register, today=date(2026, 6, 1)) == []

    def test_fails_when_deprecated_operation_has_no_entry(self):
        spec = _spec_with({"operationId": "getThing", "deprecated": True})
        problems = check_deprecations(spec, DeprecationRegister(), today=date(2026, 6, 1))
        assert len(problems) == 1
        assert "no entry in contracts/deprecations.yaml" in problems[0]

    def test_fails_when_entry_has_no_deprecated_operation(self):
        spec = _spec_with({"operationId": "getThing"})
        register = DeprecationRegister(deprecations=[_entry()])
        problems = check_deprecations(spec, register, today=date(2026, 6, 1))
        assert "is not marked 'deprecated: true'" in problems[0]

    def test_fails_when_the_sunset_date_has_passed(self):
        """The date is a commitment: the build starts failing on the day."""
        spec = _spec_with({"operationId": "getThing", "deprecated": True})
        register = DeprecationRegister(deprecations=[_entry(sunset_on=date(2026, 1, 2))])
        problems = check_deprecations(spec, register, today=date(2026, 6, 1))
        assert "passed its sunset date" in problems[0]

    def test_fails_when_an_operation_has_no_operation_id(self):
        problems = check_deprecations(
            _spec_with({"summary": "nameless"}), DeprecationRegister(), today=date(2026, 6, 1)
        )
        assert "has no operationId" in problems[0]

    def test_flags_a_register_entry_for_a_removed_operation(self):
        spec = {"paths": {}}
        register = DeprecationRegister(deprecations=[_entry()])
        problems = check_deprecations(spec, register, today=date(2026, 6, 1))
        assert "no longer exists in the spec" in problems[0]


class TestTheCommittedContract:
    """These run against the real contracts/ files, which is the point."""

    @pytest.fixture
    def spec(self, repo_root):
        return yaml.safe_load((repo_root / SPEC_PATH).read_text(encoding="utf-8"))

    @pytest.fixture
    def register(self, repo_root):
        raw = yaml.safe_load((repo_root / "contracts/deprecations.yaml").read_text("utf-8"))
        return DeprecationRegister.model_validate(raw)

    def test_the_real_register_is_consistent(self, spec, register):
        assert check_deprecations(spec, register) == []

    def test_every_operation_has_an_operation_id(self, spec):
        """Spectral enforces this too; asserting it here fails faster and locally."""
        for path, operations in spec["paths"].items():
            for method, operation in operations.items():
                assert operation.get("operationId"), f"{method.upper()} {path}"

    def test_every_operation_has_a_summary(self, spec):
        for path, operations in spec["paths"].items():
            for method, operation in operations.items():
                assert operation.get("summary"), f"{method.upper()} {path}"

    def test_deprecated_operations_are_documented_as_such(self, spec):
        operation = spec["paths"]["/v1/products/by-sku/{sku}"]["get"]
        assert operation["deprecated"] is True
        assert "deprecated" in operation["description"].lower()


class TestDeprecationHeaders:
    async def test_deprecated_operation_emits_sunset_and_link(self, client, seeded):
        response = await client.get("/v1/products/by-sku/WIDGET-1")
        assert response.status_code == 200
        assert response.headers["deprecation"] == "true"
        assert "2027" in response.headers["sunset"]
        assert 'rel="successor-version"' in response.headers["link"]

    async def test_current_operations_emit_no_deprecation_headers(self, client, seeded):
        response = await client.get(f"/v1/products/{seeded['product_id']}")
        assert "deprecation" not in response.headers


class TestAuthCannotBeQuietlyDisabled:
    """Doc 01 section 6: the one setting that must never be relaxed outside local."""

    @pytest.mark.parametrize("env", [Environment.DEV, Environment.PROD])
    def test_auth_disabled_is_refused_outside_local(self, env):
        with pytest.raises(ValueError, match="not permitted"):
            Settings(
                env=env,
                auth_enabled=False,
                database_url="postgresql+asyncpg://x/y",
                otlp_endpoint="http://collector:4318",
            )

    def test_auth_enabled_without_configuration_is_refused(self):
        with pytest.raises(ValueError, match="auth_issuer"):
            Settings(env=Environment.LOCAL, auth_enabled=True)

    def test_deployed_service_must_have_a_database(self):
        with pytest.raises(ValueError, match="database_url must be set"):
            Settings(
                env=Environment.PROD,
                auth_enabled=True,
                auth_issuer="https://issuer",
                auth_audience="api://orders",
                auth_jwks_url="https://issuer/keys",
                otlp_endpoint="http://collector:4318",
            )

    def test_deployed_service_must_export_telemetry(self):
        with pytest.raises(ValueError, match="otlp_endpoint must be set"):
            Settings(
                env=Environment.PROD,
                auth_enabled=True,
                auth_issuer="https://issuer",
                auth_audience="api://orders",
                auth_jwks_url="https://issuer/keys",
                database_url="postgresql+asyncpg://x/y",
            )

    def test_local_cursor_secret_is_refused_in_production(self):
        with pytest.raises(ValueError, match="cursor_secret"):
            Settings(
                env=Environment.PROD,
                auth_enabled=True,
                auth_issuer="https://issuer",
                auth_audience="api://orders",
                auth_jwks_url="https://issuer/keys",
                database_url="postgresql+asyncpg://x/y",
                otlp_endpoint="http://collector:4318",
                cursor_secret="local-dev-cursor-secret-change-me",
            )
