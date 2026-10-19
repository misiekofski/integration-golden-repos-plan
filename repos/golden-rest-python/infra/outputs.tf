# Outputs.
#
# What CI needs for the deploy and the smoke test, plus what a human needs to find
# the thing in the portal. No secrets: an output is stored in state and printed by
# `terraform output`, so anything sensitive here would be a leak with extra steps.

output "function_app_name" {
  description = "Function App name; CI deploys the package to it."
  value       = azurerm_linux_function_app.this.name
}

output "function_app_url" {
  description = "Public base URL. The smoke test curls this."
  value       = "https://${azurerm_linux_function_app.this.default_hostname}"
}

output "resource_group_name" {
  description = "Resource group holding everything for this deployment."
  value       = azurerm_resource_group.this.name
}

output "managed_identity_client_id" {
  description = "Client ID of the app's user-assigned identity, for granting it access elsewhere."
  value       = azurerm_user_assigned_identity.app.client_id
}

output "managed_identity_principal_id" {
  description = "Principal (object) ID of the app's identity, for role assignments."
  value       = azurerm_user_assigned_identity.app.principal_id
}

output "key_vault_uri" {
  description = "Key Vault URI. The vault holds secrets; this URI is not one."
  value       = azurerm_key_vault.this.vault_uri
}

output "postgres_fqdn" {
  description = "Database hostname. There is no password to go with it -- auth is Entra-only."
  value       = azurerm_postgresql_flexible_server.this.fqdn
}

output "application_insights_name" {
  description = "App Insights resource holding traces, logs and the alert queries."
  value       = azurerm_application_insights.this.name
}

output "dashboard_name" {
  description = "Portal dashboard created by monitoring.tf."
  value       = azurerm_portal_dashboard.this.name
}
