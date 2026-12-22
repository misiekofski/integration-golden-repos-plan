# App settings the Function App then needs (identity-based connection, no key):
#   TmQueues__queueServiceUri = https://<account>.queue.core.windows.net
# and in host.json: "extensions": { "queues": { "maxDequeueCount": 5, "batchSize": 8 } }
output "queue_service_uri" {
  value = data.azurerm_storage_account.tm.primary_queue_endpoint
}
