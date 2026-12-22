variable "resource_group_name" {
  description = "Resource group for the namespace (TM's resource group)."
  type        = string
}

variable "location" {
  description = "Azure region. Defaults to the resource group's region."
  type        = string
  default     = null
}

variable "namespace_name" {
  description = "Globally unique namespace name, per AEP naming rules."
  type        = string
}

variable "function_app_principal_id" {
  description = "Object id of the Function App's system-assigned managed identity."
  type        = string
}

variable "sku" {
  description = "Standard, or Premium only if private endpoints are required."
  type        = string
  default     = "Standard"

  validation {
    condition     = contains(["Standard", "Premium"], var.sku)
    error_message = "sku must be Standard or Premium."
  }
}
