"""Today's design: Parsable calls the Function, the Function calls SAP, Parsable waits."""

from __future__ import annotations


def event_key(event: dict[str, object]) -> str:
    """Business key: Parsable task id + revision. The same event always gets the same key."""
    return f"parsable:{event['taskId']}:{event['revision']}"


def handle_direct(event: dict[str, object], ctx: object) -> int:
    """Post to SAP inside the HTTP call. Any failure becomes an HTTP 500 for Parsable."""
    doc = ctx.sap.post(  # type: ignore[attr-defined]
        {"key": event_key(event), "plant": event["plantCode"], "status": event["status"]}
    )
    ctx.log("posted to SAP", key=event_key(event), doc=doc)  # type: ignore[attr-defined]
    return 200
