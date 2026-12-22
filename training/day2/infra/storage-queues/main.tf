# Option 1 in the RFC: queues in the Storage account the Function App ALREADY uses.
# No new Azure service. Deploys into an existing account; the Function App reaches it with
# its managed identity (no connection string).
#
# Check:  terraform init -backend=false && terraform validate
# Plan:   terraform plan -var resource_group_name=<rg> -var storage_account_name=<name> \
#           -var function_app_principal_id=<objectId>

locals {
  # Built-in role: Storage Queue Data Contributor (read, add, delete messages).
  queue_data_contributor = "974c5e8b-45b9-4653-ba55-5f855dd0fb88"
}

data "azurerm_subscription" "current" {}

data "azurerm_storage_account" "tm" {
  name                = var.storage_account_name
  resource_group_name = var.resource_group_name
}

resource "azurerm_storage_queue" "flow" {
  for_each           = toset(var.queue_names)
  name               = each.value
  storage_account_id = data.azurerm_storage_account.tm.id
}

# Pre-create the poison queues so alerts on "poison depth > 0" can exist from day one.
resource "azurerm_storage_queue" "poison" {
  for_each           = toset(var.queue_names)
  name               = "${each.value}-poison"
  storage_account_id = data.azurerm_storage_account.tm.id
}

# The Function App's identity gets the data-plane role on this account only (not the
# resource group, not the subscription). Lab 5 review question: is even this too wide?
resource "azurerm_role_assignment" "queue_access" {
  scope              = data.azurerm_storage_account.tm.id
  role_definition_id = "${data.azurerm_subscription.current.id}/providers/Microsoft.Authorization/roleDefinitions/${local.queue_data_contributor}"
  principal_id       = var.function_app_principal_id
  principal_type     = "ServicePrincipal"
}
