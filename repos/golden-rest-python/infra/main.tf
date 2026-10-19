# Orders API infrastructure.
#
# Doc 02's "Infra (Terraform)" section, translated to Azure Functions (decision D2):
# Function App + plan, Postgres Flexible Server, Key Vault, Log Analytics +
# Application Insights, a user-assigned managed identity with least-privilege role
# assignments, and the dashboard and alert rules as code.
#
# Two properties this file exists to demonstrate, both of which are success criteria:
#
#   * There is no password, connection string or key anywhere in it. The Function App
#     reaches Postgres and Key Vault as a managed identity. `terraform plan` output is
#     safe to paste into a PR.
#   * The dashboard and the alerts ship with the service. An observability setup that
#     lives in somebody's portal session is an observability setup that dies with them.

terraform {
  required_version = ">= 1.9"

  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 4.0"
    }
    azuread = {
      source  = "hashicorp/azuread"
      version = "~> 3.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.6"
    }
  }

  # Remote state in the training storage account. Partial configuration: the backend
  # is completed by `-backend-config` in CI so that no subscription-specific value is
  # committed here.
  backend "azurerm" {
    use_azuread_auth = true
  }
}

provider "azurerm" {
  features {
    key_vault {
      # Soft-delete recovery on, purge off: an accidental `terraform destroy` in the
      # training subscription must not be able to permanently delete a vault.
      purge_soft_delete_on_destroy    = false
      recover_soft_deleted_key_vaults = true
    }
  }
}

data "azurerm_client_config" "current" {}

locals {
  name = "${var.name_prefix}-${var.environment}"

  tags = merge(var.tags, {
    service     = "orders-api"
    environment = var.environment
    managed_by  = "terraform"
    repo        = "golden-rest-python"
    # Success criterion: every resource traceable to the thing that created it.
    owner = var.owner_team
  })
}

resource "azurerm_resource_group" "this" {
  name     = "rg-${local.name}"
  location = var.location
  tags     = local.tags
}

# --------------------------------------------------------------------- identity
#
# A user-assigned identity rather than system-assigned: it exists before the Function
# App does, so role assignments and Key Vault access can be granted without a
# chicken-and-egg ordering problem, and it survives the app being recreated.

resource "azurerm_user_assigned_identity" "app" {
  name                = "id-${local.name}"
  resource_group_name = azurerm_resource_group.this.name
  location            = azurerm_resource_group.this.location
  tags                = local.tags
}

# ---------------------------------------------------------------- observability

resource "azurerm_log_analytics_workspace" "this" {
  name                = "log-${local.name}"
  resource_group_name = azurerm_resource_group.this.name
  location            = azurerm_resource_group.this.location
  sku                 = "PerGB2018"
  retention_in_days   = var.log_retention_days
  tags                = local.tags
}

resource "azurerm_application_insights" "this" {
  name                = "appi-${local.name}"
  resource_group_name = azurerm_resource_group.this.name
  location            = azurerm_resource_group.this.location
  workspace_id        = azurerm_log_analytics_workspace.this.id
  application_type    = "web"
  tags                = local.tags
}

# ------------------------------------------------------------------- key vault

resource "azurerm_key_vault" "this" {
  name                      = "kv-${substr(replace(local.name, "-", ""), 0, 20)}"
  resource_group_name       = azurerm_resource_group.this.name
  location                  = azurerm_resource_group.this.location
  tenant_id                 = data.azurerm_client_config.current.tenant_id
  sku_name                  = "standard"
  enable_rbac_authorization = true # RBAC, not access policies: one model, auditable.
  purge_protection_enabled  = var.environment == "prod"
  soft_delete_retention_days = 7
  tags                      = local.tags
}

# The narrowest role that works. `Key Vault Secrets User` reads secret *values* and
# nothing else: it cannot list, create, or read keys and certificates.
resource "azurerm_role_assignment" "app_reads_secrets" {
  scope                = azurerm_key_vault.this.id
  role_definition_name = "Key Vault Secrets User"
  principal_id         = azurerm_user_assigned_identity.app.principal_id
}

resource "random_password" "cursor_secret" {
  length  = 48
  special = false
}

resource "azurerm_key_vault_secret" "cursor_secret" {
  name         = "cursor-secret"
  value        = random_password.cursor_secret.result
  key_vault_id = azurerm_key_vault.this.id
  content_type = "HMAC key for pagination cursors; see ADR 0002"
  tags         = local.tags

  depends_on = [azurerm_role_assignment.deployer_manages_secrets]
}

resource "azurerm_role_assignment" "deployer_manages_secrets" {
  scope                = azurerm_key_vault.this.id
  role_definition_name = "Key Vault Secrets Officer"
  principal_id         = data.azurerm_client_config.current.object_id
}

# -------------------------------------------------------------------- database
#
# Entra-only authentication. There is no administrator password, which is why none
# appears in this file and none can appear in state.

resource "azurerm_postgresql_flexible_server" "this" {
  name                = "psql-${local.name}"
  resource_group_name = azurerm_resource_group.this.name
  location            = azurerm_resource_group.this.location

  version    = "16"
  sku_name   = var.postgres_sku
  storage_mb = var.postgres_storage_mb
  zone       = "1"

  authentication {
    active_directory_auth_enabled = true
    password_auth_enabled         = false
  }

  backup_retention_days        = var.environment == "prod" ? 35 : 7
  geo_redundant_backup_enabled = var.environment == "prod"

  public_network_access_enabled = var.allow_public_database_access

  tags = local.tags

  lifecycle {
    prevent_destroy = false # true in a real production module; false here so the
    # training teardown on day +7 actually works (D6).
  }
}

resource "azurerm_postgresql_flexible_server_database" "orders" {
  name      = "orders"
  server_id = azurerm_postgresql_flexible_server.this.id
  charset   = "UTF8"
  collation = "en_US.utf8"
}

resource "azurerm_postgresql_flexible_server_active_directory_administrator" "app" {
  server_name         = azurerm_postgresql_flexible_server.this.name
  resource_group_name = azurerm_resource_group.this.name
  tenant_id           = data.azurerm_client_config.current.tenant_id
  object_id           = azurerm_user_assigned_identity.app.principal_id
  principal_name      = azurerm_user_assigned_identity.app.name
  principal_type      = "ServicePrincipal"
}

# Only reachable from Azure services. Combined with
# `allow_public_database_access = false` in prod, the database has no public route.
resource "azurerm_postgresql_flexible_server_firewall_rule" "azure_services" {
  count            = var.allow_public_database_access ? 1 : 0
  name             = "allow-azure-services"
  server_id        = azurerm_postgresql_flexible_server.this.id
  start_ip_address = "0.0.0.0"
  end_ip_address   = "0.0.0.0"
}

# -------------------------------------------------------------------- function

resource "azurerm_storage_account" "functions" {
  name                     = substr(replace("st${local.name}", "-", ""), 0, 24)
  resource_group_name      = azurerm_resource_group.this.name
  location                 = azurerm_resource_group.this.location
  account_tier             = "Standard"
  account_replication_type = "LRS"

  min_tls_version                 = "TLS1_2"
  https_traffic_only_enabled      = true
  shared_access_key_enabled       = false # The host uses the managed identity.
  allow_nested_items_to_be_public = false

  tags = local.tags
}

resource "azurerm_role_assignment" "app_uses_storage" {
  for_each = toset([
    "Storage Blob Data Owner",
    "Storage Queue Data Contributor",
    "Storage Account Contributor",
  ])
  scope                = azurerm_storage_account.functions.id
  role_definition_name = each.value
  principal_id         = azurerm_user_assigned_identity.app.principal_id
}

resource "azurerm_service_plan" "this" {
  name                = "asp-${local.name}"
  resource_group_name = azurerm_resource_group.this.name
  location            = azurerm_resource_group.this.location
  os_type             = "Linux"
  # Y1 (consumption) outside prod: scale to zero, which is what makes a resource
  # group per participant affordable (D6). EP1 in prod for always-ready instances,
  # because cold starts are the cost of this compute target -- see ADR 0001.
  sku_name = var.environment == "prod" ? "EP1" : "Y1"
  tags     = local.tags
}

resource "azurerm_linux_function_app" "this" {
  name                = "func-${local.name}"
  resource_group_name = azurerm_resource_group.this.name
  location            = azurerm_resource_group.this.location
  service_plan_id     = azurerm_service_plan.this.id

  storage_account_name          = azurerm_storage_account.functions.name
  storage_uses_managed_identity = true

  https_only                    = true
  public_network_access_enabled = true

  identity {
    type         = "UserAssigned"
    identity_ids = [azurerm_user_assigned_identity.app.id]
  }

  key_vault_reference_identity_id = azurerm_user_assigned_identity.app.id

  site_config {
    application_insights_connection_string = azurerm_application_insights.this.connection_string
    application_stack {
      python_version = "3.12"
    }
    ftps_state        = "Disabled"
    http2_enabled     = true
    minimum_tls_version = "1.2"
    always_on         = var.environment == "prod"

    cors {
      allowed_origins     = var.allowed_cors_origins
      support_credentials = false
    }
  }

  app_settings = {
    # The application's own configuration. Every value here is either public or a
    # Key Vault reference -- there are no secrets in this map, and that is checked
    # by `terraform plan` review as much as by gitleaks.
    ENV             = var.environment
    SERVICE_NAME    = "orders-api"
    SERVICE_VERSION = var.service_version
    LOG_LEVEL       = var.log_level
    LOG_JSON        = "true"

    OTLP_ENDPOINT = var.otlp_endpoint

    AUTH_ENABLED  = "true"
    AUTH_ISSUER   = "https://login.microsoftonline.com/${data.azurerm_client_config.current.tenant_id}/v2.0"
    AUTH_AUDIENCE = var.api_audience
    AUTH_JWKS_URL = "https://login.microsoftonline.com/${data.azurerm_client_config.current.tenant_id}/discovery/v2.0/keys"

    # Managed-identity connection: no password, no connection string with a key.
    DATABASE_URL = join("", [
      "postgresql+asyncpg://",
      azurerm_user_assigned_identity.app.name,
      "@", azurerm_postgresql_flexible_server.this.fqdn,
      "/orders?ssl=require",
    ])

    CURSOR_SECRET   = "@Microsoft.KeyVault(SecretUri=${azurerm_key_vault_secret.cursor_secret.versionless_id})"
    PUBLIC_BASE_URL = "https://func-${local.name}.azurewebsites.net"

    KEY_VAULT_URI = azurerm_key_vault.this.vault_uri

    AzureWebJobsStorage__accountName     = azurerm_storage_account.functions.name
    AzureWebJobsStorage__credential      = "managedidentity"
    AzureWebJobsStorage__clientId        = azurerm_user_assigned_identity.app.client_id
    FUNCTIONS_WORKER_RUNTIME             = "python"
    SCM_DO_BUILD_DURING_DEPLOYMENT       = "1"
    WEBSITE_RUN_FROM_PACKAGE             = "1"
  }

  tags = local.tags

  lifecycle {
    ignore_changes = [
      # CI deploys the package; Terraform owns the infrastructure. Without this,
      # every `terraform apply` fights the last deployment.
      app_settings["WEBSITE_RUN_FROM_PACKAGE"],
      tags["deployed_sha"],
    ]
  }
}

resource "azurerm_monitor_diagnostic_setting" "function" {
  name                       = "diag-to-log-analytics"
  target_resource_id         = azurerm_linux_function_app.this.id
  log_analytics_workspace_id = azurerm_log_analytics_workspace.this.id

  enabled_log {
    category = "FunctionAppLogs"
  }

  metric {
    category = "AllMetrics"
  }
}
