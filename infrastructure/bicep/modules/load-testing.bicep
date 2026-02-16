@description('Azure region for the Load Testing resource.')
param location string

@description('Name of the Azure Load Testing resource.')
param resourceName string

resource loadTesting 'Microsoft.LoadTestService/loadtests@2022-12-01' = {
  name: resourceName
  location: location
  identity: {
    type: 'SystemAssigned'
  }
}

output resourceId string = loadTesting.id
