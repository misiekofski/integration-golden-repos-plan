"""REFERENCE ONLY (not run in the lab): the Lab 8 flow code on real Azure Functions.

The point: ``tm_flow`` (intake, processor) doesn't change. Only this thin adapter knows about
Azure. It builds the same ``ctx`` ports from the Storage SDKs with the Function App's managed
identity, and maps the runtime signals:

    RetryLater(seconds, body)  ->  send a new message with visibility_timeout=seconds
    any other exception        ->  the queue trigger retries; after maxDequeueCount: <queue>-poison

Needs: azure-functions, azure-identity, azure-storage-blob, azure-storage-queue,
azure-data-tables. App setting ``TmQueues__queueServiceUri`` (identity-based connection) and
``TM_STORAGE_ACCOUNT``. Every name and setting here: verify before the first deploy.
"""

from __future__ import annotations

import json
import logging
import os
import time
from types import SimpleNamespace

import azure.functions as func
from azure.data.tables import TableServiceClient, UpdateMode
from azure.identity import DefaultAzureCredential
from azure.storage.blob import BlobServiceClient
from azure.storage.queue import QueueClient, TextBase64EncodePolicy
from flowlab_api import RetryLater
from tm_flow import intake, processor

ACCOUNT = os.environ.get("TM_STORAGE_ACCOUNT", "")
QUEUE = "tm-parsable-task-events"
CRED = DefaultAzureCredential()
log = logging.getLogger("tm")

app = func.FunctionApp(http_auth_level=func.AuthLevel.FUNCTION)


def _ctx() -> SimpleNamespace:
    blobs = BlobServiceClient(f"https://{ACCOUNT}.blob.core.windows.net", credential=CRED)
    table = TableServiceClient(
        f"https://{ACCOUNT}.table.core.windows.net", credential=CRED
    ).get_table_client("tmledger")
    queue = QueueClient(
        f"https://{ACCOUNT}.queue.core.windows.net",
        QUEUE,
        credential=CRED,
        message_encode_policy=TextBase64EncodePolicy(),  # the queue trigger expects base64
    )

    class Blob:
        def put(self, name: str, data: bytes) -> None:
            blobs.get_blob_client("tm-payloads", name).upload_blob(data, overwrite=True)

        def get(self, name: str) -> bytes:
            return blobs.get_blob_client("tm-payloads", name).download_blob().readall()

    class Queue:
        def send(self, body: dict[str, object], delay_s: int = 0) -> None:
            queue.send_message(json.dumps(body), visibility_timeout=delay_s or None)

    class Ledger:
        def get(self, key: str) -> dict[str, object] | None:
            rows = list(table.query_entities("RowKey eq @k", parameters={"k": key}))
            return dict(rows[0]) if rows else None

        def insert_if_absent(self, key: str, row: dict[str, object]) -> bool:
            try:
                table.create_entity({"PartitionKey": "tm", "RowKey": key, **row})
            except Exception:
                return False
            return True

        def update(self, key: str, **fields: object) -> None:
            table.upsert_entity(
                {"PartitionKey": "tm", "RowKey": key, **fields}, mode=UpdateMode.MERGE
            )

    class Sap:
        def post(self, doc: dict[str, object]) -> str:
            raise NotImplementedError("publish to Solace here; raise SapUnavailable when it fails")

    return SimpleNamespace(
        blob=Blob(),
        queue=Queue(),
        ledger=Ledger(),
        sap=Sap(),
        parsable=None,
        now=lambda: int(time.time()),
        log=lambda message, **fields: log.info(message, extra={"fields": fields}),
    )


@app.route(route="parsable/task-events", methods=["POST"])
def parsable_task_event(req: func.HttpRequest) -> func.HttpResponse:
    """Accept → store → enqueue. Answers in milliseconds."""
    status = intake.accept(req.get_json(), _ctx())
    return func.HttpResponse(status_code=status)


@app.queue_trigger(arg_name="msg", queue_name=QUEUE, connection="TmQueues")
def process_task_event(msg: func.QueueMessage) -> None:
    """Queue-triggered processor; retries and poison handling come from the runtime."""
    ctx = _ctx()
    body = json.loads(msg.get_body())
    try:
        processor.process({"body": body, "dequeue_count": msg.dequeue_count}, ctx)
    except RetryLater as later:
        ctx.queue.send(later.body, later.seconds)  # this message completes; the new one waits
