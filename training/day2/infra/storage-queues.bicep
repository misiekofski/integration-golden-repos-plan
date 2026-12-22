// Option 1 in the RFC: queues in the Storage account the Function App ALREADY uses.
// No new Azure service, so it should be the cheapest approval. Deploys into an existing
// account; the Function App reaches it with its managed identity (no connection string).
//
// Check:  az bicep build --file storage-queues.bicep
// Deploy: az deployment group create -g <rg> --template-file storage-queues.bicep \
//           --parameters storageAccountName=<name> functionAppPrincipalId=<objectId>

@description('The existing Storage account of the TM Function App.')
param storageAccountName string

@description('Object id of the Function App system-assigned managed identity.')
param functionAppPrincipalId string

@description('One queue per flow. A poison queue <name>-poison is created by the runtime.')
param queueNames array = [
  'tm-parsable-task-events'
  'tm-sap-label-batches'
]

// Built-in role: Storage Queue Data Contributor (read, add, delete messages).
var queueDataContributor = '974c5e8b-45b9-4653-ba55-5f855dd0fb88'

resource storage 'Microsoft.Storage/storageAccounts@2023-05-01' existing = {
  name: storageAccountName
}

resource queueService 'Microsoft.Storage/storageAccounts/queueServices@2023-05-01' = {
  parent: storage
  name: 'default'
}

resource queues 'Microsoft.Storage/storageAccounts/queueServices/queues@2023-05-01' = [
  for name in queueNames: {
    parent: queueService
    name: name
  }
]

// Pre-create the poison queues so alerts on "poison depth > 0" can exist from day one.
resource poisonQueues 'Microsoft.Storage/storageAccounts/queueServices/queues@2023-05-01' = [
  for name in queueNames: {
    parent: queueService
    name: '${name}-poison'
  }
]

// The Function App's identity gets the data-plane role on this account only (not the
// resource group, not the subscription). Lab 5 review question: is even this too wide?
resource queueAccess 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(storage.id, functionAppPrincipalId, queueDataContributor)
  scope: storage
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', queueDataContributor)
    principalId: functionAppPrincipalId
    principalType: 'ServicePrincipal'
  }
}

// App settings the Function App then needs (identity-based connection, no key):
//   TmQueues__queueServiceUri = https://<account>.queue.core.windows.net
// and in host.json: "extensions": { "queues": { "maxDequeueCount": 5, "batchSize": 8 } }
output queueServiceUri string = storage.properties.primaryEndpoints.queue
