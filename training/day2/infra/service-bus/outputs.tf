# App setting for identity-based connections:
#   TmServiceBus__fullyQualifiedNamespace = <namespace>.servicebus.windows.net
output "fully_qualified_namespace" {
  value = "${azurerm_servicebus_namespace.tm.name}.servicebus.windows.net"
}
