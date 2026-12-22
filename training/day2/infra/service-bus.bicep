// Option 3 in the RFC: Azure Service Bus. A new service, so a real approval, but it brings
// a dead-letter queue with reasons, scheduled (delayed) retries, duplicate detection and
// sessions (FIFO per key, e.g. per shipment) out of the box.
//
// Check:  az bicep build --file service-bus.bicep

@description('Globally unique namespace name, per AEP naming rules.')
param namespaceName string

param location string = resourceGroup().location

@description('Object id of the Function App system-assigned managed identity.')
param functionAppPrincipalId string

@allowed(['Standard', 'Premium'])
param sku string = 'Standard'   // Premium only if AEP requires private endpoints

var receiver = '4f6d3b9b-027b-4f4c-9142-0e5a2a2247e0'   // Azure Service Bus Data Receiver
var sender = '69a216fc-b8fb-44d8-bc22-1f3c2cd27a39'     // Azure Service Bus Data Sender

resource ns 'Microsoft.ServiceBus/namespaces@2022-10-01-preview' = {
  name: namespaceName
  location: location
  sku: {
    name: sku
    tier: sku
  }
  properties: {
    disableLocalAuth: true      // managed identity only: no SAS keys to leak or rotate
    minimumTlsVersion: '1.2'
  }
}

resource parsableEvents 'Microsoft.ServiceBus/namespaces/queues@2022-10-01-preview' = {
  parent: ns
  name: 'tm-parsable-task-events'
  properties: {
    maxDeliveryCount: 10                       // then dead-letter, with a reason
    lockDuration: 'PT1M'                       // > the processor's worst-case run time
    deadLetteringOnMessageExpiration: true
    defaultMessageTimeToLive: 'P14D'
    requiresDuplicateDetection: true           // MessageId = Parsable task id + revision
    duplicateDetectionHistoryTimeWindow: 'PT1H'
  }
}

resource shipments 'Microsoft.ServiceBus/namespaces/queues@2022-10-01-preview' = {
  parent: ns
  name: 'tm-shipments'
  properties: {
    requiresSession: true                      // SessionId = production order: FIFO per shipment
    maxDeliveryCount: 10
    lockDuration: 'PT1M'
    deadLetteringOnMessageExpiration: true
    defaultMessageTimeToLive: 'P14D'
  }
}

resource canReceive 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(ns.id, functionAppPrincipalId, receiver)
  scope: ns
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', receiver)
    principalId: functionAppPrincipalId
    principalType: 'ServicePrincipal'
  }
}

resource canSend 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(ns.id, functionAppPrincipalId, sender)
  scope: ns
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', sender)
    principalId: functionAppPrincipalId
    principalType: 'ServicePrincipal'
  }
}

// App setting for identity-based connections:
//   TmServiceBus__fullyQualifiedNamespace = <namespace>.servicebus.windows.net
output fullyQualifiedNamespace string = '${ns.name}.servicebus.windows.net'
