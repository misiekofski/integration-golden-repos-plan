"""``/v1/webhooks`` -- outbound webhook registration.

The delivery mechanics live in :mod:`orders_api.exports`; this is only the
registration surface. One rule is worth the extra five lines it costs: the signing
secret is returned exactly once, in the 201 response, and there is no endpoint that
reveals it again. A "show me my secret" endpoint is a credential-exfiltration
primitive, and the lab should say so out loud.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Path, Response, status

from integration_platform.errors import NotFound, ValidationFailed
from orders_api.api.deps import RequireRead, RequireWrite, SettingsDep
from orders_api.errors import PROBLEM_RESPONSES
from orders_api.exports import get_export_service
from orders_api.schemas.v1 import WebhookCreate, WebhookRead

router = APIRouter(prefix="/webhooks", tags=["webhooks"])

KNOWN_EVENTS = frozenset({"order.placed", "order.cancelled", "order.exported"})

WebhookId = Annotated[str, Path(description="Subscription identifier.", max_length=36)]


@router.post(
    "",
    operation_id="registerWebhook",
    summary="Register a webhook endpoint",
    description=(
        "Registers an HTTPS endpoint to receive signed event deliveries. The "
        "response contains the signing secret; it is shown **once** and cannot be "
        "retrieved later. Verify deliveries with the `X-Signature` header "
        '(`t=<unix>,v1=<hmac-sha256 of "{t}.{body}">`) and reject any delivery '
        "whose timestamp is more than five minutes old."
    ),
    status_code=status.HTTP_201_CREATED,
    response_model=WebhookRead,
    responses=PROBLEM_RESPONSES,
)
async def register_webhook(
    _principal: RequireWrite,
    settings: SettingsDep,
    body: WebhookCreate,
    response: Response,
) -> WebhookRead:
    """Register an endpoint and return its secret, once."""
    if not body.url.startswith("https://"):
        raise ValidationFailed("url must be an HTTPS endpoint")
    unknown = sorted(set(body.events) - KNOWN_EVENTS)
    if unknown:
        raise ValidationFailed(
            f"Unknown event type(s): {', '.join(unknown)}. "
            f"Supported: {', '.join(sorted(KNOWN_EVENTS))}"
        )

    subscription = get_export_service().subscribe(url=body.url, events=body.events)
    response.headers["Location"] = f"{settings.public_base_url}/v1/webhooks/{subscription.id}"
    return WebhookRead(
        id=subscription.id,
        url=subscription.url,
        events=list(subscription.events),
        created_at=subscription.created_at,
        secret=subscription.secret,
    )


@router.get(
    "",
    operation_id="listWebhooks",
    summary="List registered webhooks",
    description="Returns registered endpoints. Signing secrets are never included.",
    response_model=list[WebhookRead],
    responses=PROBLEM_RESPONSES,
)
async def list_webhooks(_principal: RequireRead) -> list[WebhookRead]:
    """Return every registered subscription, without secrets."""
    return [
        WebhookRead(
            id=subscription.id,
            url=subscription.url,
            events=list(subscription.events),
            created_at=subscription.created_at,
            secret=None,
        )
        for subscription in get_export_service().subscriptions()
    ]


@router.delete(
    "/{webhook_id}",
    operation_id="deleteWebhook",
    summary="Remove a webhook endpoint",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=PROBLEM_RESPONSES,
)
async def delete_webhook(_principal: RequireWrite, webhook_id: WebhookId) -> Response:
    """Remove a subscription."""
    if not get_export_service().unsubscribe(webhook_id):
        raise NotFound(f"No webhook subscription with id {webhook_id}")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
