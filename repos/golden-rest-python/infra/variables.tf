# Inputs.
#
# Every variable has a description and, where there is a safe one, a default. A
# variable with no description is a variable somebody will guess at.
#
# Note what is *not* here: no passwords, no connection strings, no client secrets.
# If you find yourself adding one, the answer is a managed identity or a Key Vault
# reference -- see docs/01-shared-conventions.md section 6.

variable "name_prefix" {
  description = "Short prefix for every resource name, e.g. 'ordersapi' or a participant's handle."
  type        = string

  validation {
    condition     = can(regex("^[a-z0-9]{3,12}$", var.name_prefix))
    error_message = "name_prefix must be 3-12 lowercase alphanumeric characters (storage account names are unforgiving)."
  }
}

variable "environment" {
  description = "Deployment environment. Drives SKUs, backup retention and purge protection."
  type        = string

  validation {
    condition     = contains(["dev", "test", "prod"], var.environment)
    error_message = "environment must be one of: dev, test, prod."
  }
}

variable "location" {
  description = "Azure region."
  type        = string
  default     = "westeurope"
}

variable "owner_team" {
  description = "Team accountable for this deployment. Tagged on every resource."
  type        = string
  default     = "integration-platform"
}

variable "tags" {
  description = "Extra tags merged into the standard set."
  type        = map(string)
  default     = {}
}

variable "service_version" {
  description = "Version string the service reports; set from the git SHA in CI."
  type        = string
  default     = "0.0.0"
}

# --- observability ---------------------------------------------------------

variable "log_level" {
  description = "Application log level."
  type        = string
  default     = "INFO"

  validation {
    condition     = contains(["DEBUG", "INFO", "WARNING", "ERROR"], var.log_level)
    error_message = "log_level must be one of: DEBUG, INFO, WARNING, ERROR."
  }
}

variable "log_retention_days" {
  description = "Log Analytics retention. 30 days is enough to investigate; longer costs money."
  type        = number
  default     = 30
}

variable "otlp_endpoint" {
  description = "OTLP/HTTP collector base URL. The app refuses to start in dev/prod without one."
  type        = string
}

variable "oncall_emails" {
  description = "Addresses the alert action group notifies. Empty means alerts fire into the void."
  type        = list(string)
  default     = []
}

variable "error_rate_threshold" {
  description = "5xx fraction that fires the error alert. 0.01 is 1%."
  type        = number
  default     = 0.01
}

variable "p95_latency_ms" {
  description = "p95 latency SLO in milliseconds. The same number the k6 script asserts."
  type        = number
  default     = 500
}

# --- auth ------------------------------------------------------------------

variable "api_audience" {
  description = "Expected `aud` claim: the API app registration's Application ID URI."
  type        = string
  default     = "api://orders"
}

variable "allowed_cors_origins" {
  description = "Browser origins allowed to call the API. Empty means none, which is the right default."
  type        = list(string)
  default     = []
}

# --- database --------------------------------------------------------------

variable "postgres_sku" {
  description = "Postgres Flexible Server SKU. B1ms is the cheapest thing that works."
  type        = string
  default     = "B_Standard_B1ms"
}

variable "postgres_storage_mb" {
  description = "Postgres storage in MB. Cannot be reduced later."
  type        = number
  default     = 32768
}

variable "allow_public_database_access" {
  description = <<-DESC
    Whether the database accepts connections from outside a VNet.

    True in the training environment so participants can connect psql from a laptop,
    which is worth the exposure for a week-long throwaway subscription holding seed
    data. **Set it to false for anything real** and use a private endpoint; the
    firewall rule that accompanies it allows Azure services only, not the internet,
    but that is still a far wider surface than a private endpoint.
  DESC
  type        = bool
  default     = true
}
