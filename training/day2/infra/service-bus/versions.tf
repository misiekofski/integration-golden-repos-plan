terraform {
  required_version = ">= 1.9"

  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 4.0"
    }
  }
}

# Subscription comes from ARM_SUBSCRIPTION_ID (the pipeline's service connection).
provider "azurerm" {
  features {}
}
