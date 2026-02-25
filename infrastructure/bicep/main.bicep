@description('Azure region for all resources.')
param location string

@description('Name for the Container Apps managed environment.')
param environmentName string

@description('Name of the Container App to deploy.')
param containerAppName string

@description('Container image to deploy.')
param containerImage string

@description('Target port exposed by the container image.')
param targetPort int = 80

@description('Environment variables to inject into the container.')
param containerEnvs object = {}

@description('Secret values for the container app (Key Vault references).')
@secure()
param containerSecrets object = {}

@description('Minimum replica count for the container app.')
param minReplicas int = 1

@description('Maximum replica count for the container app.')
param maxReplicas int = 10

@description('Scaling rules in KEDA format.')
param scaleRules array = []

@description('Workload profile name (required for dedicated compute).')
param workloadProfile string = ''

@description('All workload profiles to provision on the environment (supports multi-fabric).')
param allWorkloadProfiles array = []

@description('Minimum node count for dedicated workload profile.')
param workloadProfileMinNodes int = 3

@description('Maximum node count for dedicated workload profile.')
param workloadProfileMaxNodes int = 10

@description('CPU allocation per replica.')
param containerCpu string = '0.5'

@description('Memory allocation per replica.')
param containerMemory string = '1Gi'

@description('Azure Load Testing resource name (optional).')
param loadTestingResourceName string = ''

@description('When true, reference an existing managed environment instead of creating one.')
param useExistingEnvironment bool = false

module containerApp 'modules/container-apps.bicep' = {
  name: '${containerAppName}-deployment'
  params: {
    location: location
    environmentName: environmentName
    containerAppName: containerAppName
    containerImage: containerImage
    targetPort: targetPort
    containerEnvs: containerEnvs
    containerSecrets: containerSecrets
    minReplicas: minReplicas
    maxReplicas: maxReplicas
    scaleRules: scaleRules
    workloadProfile: workloadProfile
    allWorkloadProfiles: allWorkloadProfiles
    workloadProfileMinNodes: workloadProfileMinNodes
    workloadProfileMaxNodes: workloadProfileMaxNodes
    containerCpu: containerCpu
    containerMemory: containerMemory
    useExistingEnvironment: useExistingEnvironment
  }
}

module loadTesting 'modules/load-testing.bicep' = if (!empty(loadTestingResourceName)) {
  name: '${loadTestingResourceName}-deployment'
  params: {
    location: location
    resourceName: loadTestingResourceName
  }
}

var loadTestingResourceIdValue = empty(loadTestingResourceName) ? '' : loadTesting.outputs.resourceId

output containerAppUrl string = containerApp.outputs.appUrl
output loadTestingResourceId string = loadTestingResourceIdValue
