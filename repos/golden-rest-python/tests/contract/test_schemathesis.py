"""CI gate 8: property-based testing driven by the committed contract.

Schemathesis reads ``contracts/openapi.yaml`` -- the file, not the live app's
``/openapi.json`` -- and generates requests from it. That choice is the whole
value: it tests the service against *what we published*, so a service that quietly
drifts from its own contract fails here rather than in a consumer's integration.

What it checks, per request: the status code is one the spec documents, the
response body matches the declared schema, the content type matches, and the
service does not return a 500.

Deselected from the default run (``-m "not contract"``) because it is slow and
needs the heavy extra. CI runs it as its own job.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from hypothesis import HealthCheck, settings

from orders_api.config import local_settings
from orders_api.main import create_app

pytestmark = pytest.mark.contract

schemathesis = pytest.importorskip("schemathesis", reason="install the 'heavy' extra")

SPEC = Path(__file__).resolve().parents[2] / "contracts" / "openapi.yaml"


@pytest.fixture(scope="module")
def spec() -> dict:
    """The committed contract, parsed."""
    import yaml

    return yaml.safe_load(SPEC.read_text(encoding="utf-8"))


# Auth off: schemathesis cannot mint a valid token, and 401-ing every generated
# request would test nothing. The auth path has its own tests in tests/unit.
app = create_app(
    local_settings(cursor_secret="contract-cursor-secret-0123456789", log_level="WARNING")
)

# Loaded from the file, then pointed at the in-process app. Deliberately not
# `from_asgi`, which would read the schema back out of the app -- that tests the
# service against itself and can never detect drift from the published contract.
schema = schemathesis.openapi.from_path(SPEC)
schema.app = app
schema.config.update(base_url="http://testserver")

# `positive_data_acceptance` asserts that schema-valid input is not rejected. 422
# is added to the statuses it tolerates, and that is a real admission rather than a
# convenience: **OpenAPI cannot express everything this service validates.**
#
# Two concrete cases in this API:
#
# 1. `cursor` and `offset` are mutually exclusive. JSON Schema has no vocabulary for
#    "these two query parameters may not both be present", so the constraint lives
#    in the parameter descriptions and in `PageParams`, and a generator that reads
#    only the schema will produce the forbidden combination.
# 2. `format: email` (and the rest of the string formats) is an annotation, not a
#    constraint, in JSON Schema. Pydantic enforces it; a generator that does not
#    implement the format emits a non-conforming string.
#
# Widening the tolerance here keeps the gate meaningful for everything it *can*
# check -- undocumented status codes, non-conforming response bodies, wrong content
# types, 500s -- instead of being switched off wholesale the first time it goes red.
# The narrower the exception, the better; 422 with a Problem body is as narrow as
# this gets, and the `TestTheSpecIsSelfConsistent` cases below cover the rest.
schema.config.checks.positive_data_acceptance.expected_statuses = [
    "2xx",
    401,
    403,
    404,
    409,
    422,
    429,
]


@schema.parametrize()
@settings(max_examples=25, deadline=None, suppress_health_check=list(HealthCheck))
def case_matches_the_contract(case: object) -> None:
    """Every generated request must produce a documented, schema-valid response.

    ``case.call_and_validate()`` runs the built-in checks: status code documented,
    body conforms, content type matches, no 500. A failure here means one of two
    things, and both are worth knowing:

    * the service does something the contract does not describe, or
    * the contract describes something the service does not do.
    """
    case.call_and_validate()  # type: ignore[attr-defined]


class TestTheSpecIsSelfConsistent:
    """Cheap structural checks that do not need the app running.

    These duplicate part of what Spectral enforces (gate 5). The duplication is
    deliberate -- Spectral needs Node, and a contributor without it should still
    get these failures locally rather than discovering them in CI.
    """

    def test_every_operation_id_is_unique(self, spec):
        """Duplicates silently break every client generator."""
        seen: list[str] = [
            operation["operationId"]
            for operations in spec["paths"].values()
            for operation in operations.values()
            if isinstance(operation, dict) and "operationId" in operation
        ]
        assert len(seen) == len(set(seen)), (
            f"duplicates: {sorted({x for x in seen if seen.count(x) > 1})}"
        )

    def test_no_operation_returns_an_undocumented_success(self, spec):
        for path, operations in spec["paths"].items():
            for method, operation in operations.items():
                codes = {str(code) for code in operation.get("responses", {})}
                assert any(code.startswith("2") for code in codes), f"{method.upper()} {path}"

    def test_every_schema_property_is_described(self, spec):
        """Doc 01 section 3: the shared ruleset requires a description on every property.

        A property nobody can describe is a property nobody should have added.
        """
        undescribed: list[str] = []
        for name, schema_def in spec["components"]["schemas"].items():
            for prop, definition in (schema_def.get("properties") or {}).items():
                if not isinstance(definition, dict):
                    continue
                if "description" not in definition and "$ref" not in definition:
                    # allOf/anyOf wrappers carry the description on the wrapper.
                    if any(key in definition for key in ("allOf", "anyOf")):
                        continue
                    undescribed.append(f"{name}.{prop}")
        assert not undescribed, f"undescribed properties: {undescribed}"

    def test_error_responses_use_the_problem_media_type(self, spec):
        for path, operations in spec["paths"].items():
            for method, operation in operations.items():
                for code, response in operation.get("responses", {}).items():
                    if not str(code).startswith(("4", "5")):
                        continue
                    content = response.get("content", {})
                    assert "application/problem+json" in content, (
                        f"{method.upper()} {path} {code} does not use Problem Details"
                    )
