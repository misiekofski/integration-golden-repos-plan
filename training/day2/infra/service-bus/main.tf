# Option 3 in the RFC: Azure Service Bus. A new service, but it brings a dead-letter queue
# with reasons, scheduled (delayed) retries, duplicate detection and sessions (FIFO per key,
# e.g. per shipment) out of the box.
#
# Check:  terraform init -backend=false && terraform validate

locals {
  receiver = "4f6d3b9b-027b-4f4c-9142-0e5a2a2247e0" # Azure Service Bus Data Receiver
  sender   = "69a216fc-b8fb-44d8-bc22-1f3c2cd27a39" # Azure Service Bus Data Sender
  roles    = { receive = local.receiver, send = local.sender }
}

data "azurerm_subscription" "current" {}

data "azurerm_resource_group" "tm" {
  name = var.resource_group_name
}

resource "azurerm_servicebus_namespace" "tm" {
  name                = var.namespace_name
  resource_group_name = data.azurerm_resource_group.tm.name
  location            = coalesce(var.location, data.azurerm_resource_group.tm.location)
  sku                 = var.sku

  # Premium needs capacity and partitions; Standard must leave them at 0.
  capacity                     = var.sku == "Premium" ? 1 : 0
  premium_messaging_partitions = var.sku == "Premium" ? 1 : 0

  local_auth_enabled  = false # managed identity only: no SAS keys to leak or rotate
  minimum_tls_version = "1.2"
}

resource "azurerm_servicebus_queue" "parsable_events" {
  name         = "tm-parsable-task-events"
  namespace_id = azurerm_servicebus_namespace.tm.id

  max_delivery_count                      = 10     # then dead-letter, with a reason
  lock_duration                           = "PT1M" # > the processor's worst-case run time
  dead_lettering_on_message_expiration    = true
  default_message_ttl                     = "P14D"
  requires_duplicate_detection            = true # MessageId = Parsable task id + revision
  duplicate_detection_history_time_window = "PT1H"
}

resource "azurerm_servicebus_queue" "shipments" {
  name         = "tm-shipments"
  namespace_id = azurerm_servicebus_namespace.tm.id

  requires_session                     = true # SessionId = production order: FIFO per shipment
  max_delivery_count                   = 10
  lock_duration                        = "PT1M"
  dead_lettering_on_message_expiration = true
  default_message_ttl                  = "P14D"
}

resource "azurerm_role_assignment" "function_app" {
  for_each           = local.roles
  scope              = azurerm_servicebus_namespace.tm.id
  role_definition_id = "${data.azurerm_subscription.current.id}/providers/Microsoft.Authorization/roleDefinitions/${each.value}"
  principal_id       = var.function_app_principal_id
  principal_type     = "ServicePrincipal"
}
