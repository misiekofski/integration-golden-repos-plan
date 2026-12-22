variable "resource_group_name" {
  description = "Resource group of the existing Storage account."
  type        = string
}

variable "storage_account_name" {
  description = "The existing Storage account of the TM Function App."
  type        = string
}

variable "function_app_principal_id" {
  description = "Object id of the Function App's system-assigned managed identity."
  type        = string
}

variable "queue_names" {
  description = "One queue per flow. A poison queue <name>-poison is created next to each."
  type        = list(string)
  default = [
    "tm-parsable-task-events",
    "tm-sap-label-batches",
  ]
}
