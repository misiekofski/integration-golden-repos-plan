"""OpenAPI document customisation.

FastAPI generates a good document; it does not generate a *governed* one. This
module adds what the Spectral ruleset and the consumers need and FastAPI cannot
know: the OAuth2 security schemes with their scope descriptions, the shared
``Problem`` schema the error responses reference, contact and licence metadata, and
server entries.

The output of this is what ``scripts/export_openapi.py`` writes to
``contracts/openapi.yaml``, and what CI gate 4 diffs. Change this module and the
committed contract changes -- which is the point.
"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI
from fastapi.openapi.utils import get_openapi

from integration_platform.errors import PROBLEM_CONTENT_TYPE, ErrorCode
from orders_api.config import Settings

PROBLEM_SCHEMA: dict[str, Any] = {
    "type": "object",
    "title": "Problem",
    "description": (
        "RFC 9457 Problem Details. Every non-2xx response in this API has this "
        f"shape and the media type `{PROBLEM_CONTENT_TYPE}`."
    ),
    "required": ["type", "title", "status", "code"],
    "properties": {
        "type": {
            "type": "string",
            "format": "uri",
            "description": "URI identifying the problem kind. Dereferenceable.",
        },
        "title": {
            "type": "string",
            "description": "Short human-readable summary, stable for a given `type`.",
        },
        "status": {
            "type": "integer",
            "description": "HTTP status code, repeated for readers that lost it.",
        },
        "detail": {
            "type": "string",
            "description": (
                "This occurrence, in prose. Never present on 5xx responses -- "
                "internal detail is logged, not returned."
            ),
        },
        "instance": {
            "type": "string",
            "description": "Path of the request that produced this problem.",
        },
        "code": {
            "type": "string",
            "enum": [code.value for code in ErrorCode],
            "description": (
                "Stable machine-readable code from the shared taxonomy. Branch on "
                "this, never on `title` or `detail`."
            ),
        },
        "correlationId": {
            "type": "string",
            "description": (
                "Correlation ID for the request. Also returned in the "
                "`X-Correlation-Id` header. Quote it in a support request."
            ),
        },
        "violations": {
            "type": "array",
            "description": "Field-level detail, present on `VALIDATION_FAILED`.",
            "items": {
                "type": "object",
                "required": ["field", "message"],
                "properties": {
                    "field": {"type": "string", "description": "Path to the field."},
                    "message": {"type": "string", "description": "What is wrong with it."},
                    "code": {"type": "string", "description": "Validator that rejected it."},
                },
            },
        },
    },
}


def _security_schemes(settings: Settings) -> dict[str, Any]:
    """Return the OAuth2 schemes, with every scope described.

    An undescribed scope is one nobody can decide whether to grant, which is how
    over-scoped clients happen.
    """
    token_url = f"{settings.auth_issuer.rstrip('/')}/oauth2/v2.0/token"
    authorize_url = f"{settings.auth_issuer.rstrip('/')}/oauth2/v2.0/authorize"
    scopes = {
        settings.scope_read: "Read customers, products and orders.",
        settings.scope_write: "Create and modify customers, products and orders.",
    }
    return {
        "oauth2ClientCredentials": {
            "type": "oauth2",
            "description": (
                "Machine-to-machine access. Request a token with the client "
                "credentials grant and send it as `Authorization: Bearer <token>`."
            ),
            "flows": {"clientCredentials": {"tokenUrl": token_url, "scopes": scopes}},
        },
        "oauth2AuthorizationCode": {
            "type": "oauth2",
            "description": "Delegated access on behalf of a signed-in user. PKCE required.",
            "flows": {
                "authorizationCode": {
                    "authorizationUrl": authorize_url,
                    "tokenUrl": token_url,
                    "scopes": scopes,
                }
            },
        },
    }


def customise_openapi(app: FastAPI, settings: Settings) -> None:
    """Install a generator that produces the governed document."""

    def generate() -> dict[str, Any]:
        if app.openapi_schema:
            return app.openapi_schema

        schema = get_openapi(
            title=app.title,
            version=app.version,
            summary=app.summary,
            description=app.description,
            routes=app.routes,
        )

        schema["openapi"] = "3.1.0"
        schema["info"]["contact"] = {
            "name": "Integration Platform Team",
            "email": "integration-platform@example.com",
            "url": "https://example.com/teams/integration-platform",
        }
        schema["info"]["license"] = {"name": "Proprietary", "identifier": "LicenseRef-Internal"}
        schema["servers"] = [
            {"url": settings.public_base_url, "description": "This deployment"},
            {"url": "http://localhost:8000", "description": "Local development"},
        ]
        schema["tags"] = [
            {"name": "customers", "description": "People who place orders."},
            {"name": "products", "description": "Things that can be ordered."},
            {"name": "orders", "description": "Orders and their lines, exports included."},
            {"name": "webhooks", "description": "Outbound event delivery registration."},
            {"name": "orders (v2)", "description": "The v2 order representation."},
        ]

        components = schema.setdefault("components", {})
        components.setdefault("schemas", {})["Problem"] = PROBLEM_SCHEMA
        components["securitySchemes"] = _security_schemes(settings)

        # Applied globally rather than per-operation: every operation in this API
        # requires a token, and a default that must be opted out of is safer than
        # one that must be opted in to.
        schema["security"] = [
            {"oauth2ClientCredentials": [settings.scope_read, settings.scope_write]},
            {"oauth2AuthorizationCode": [settings.scope_read, settings.scope_write]},
        ]

        _add_correlation_header(schema)

        app.openapi_schema = schema
        return schema

    app.openapi = generate  # type: ignore[method-assign]


def _add_correlation_header(schema: dict[str, Any]) -> None:
    """Document ``X-Correlation-Id`` on every operation, request and response.

    It is on every response the service can emit, so it belongs in the contract --
    a header a consumer discovers by reading our source is not part of the contract.
    """
    header = {
        "name": "X-Correlation-Id",
        "in": "header",
        "required": False,
        "description": (
            "Correlation ID to propagate. Generated if absent, and always echoed "
            "on the response. Accepts `[A-Za-z0-9._:-]{1,128}`; anything else is "
            "replaced."
        ),
        "schema": {"type": "string", "maxLength": 128},
    }
    response_header = {
        "description": "Correlation ID for this request. Quote it in support requests.",
        "schema": {"type": "string"},
    }
    for operations in schema.get("paths", {}).values():
        for operation in operations.values():
            if not isinstance(operation, dict):
                continue
            operation.setdefault("parameters", []).append(header)
            for response in operation.get("responses", {}).values():
                response.setdefault("headers", {})["X-Correlation-Id"] = response_header
