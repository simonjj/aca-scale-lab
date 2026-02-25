@description('Azure region for all resources.')
param location string

@description('Base name for all resources. Used to generate unique names.')
param environmentName string

@description('Container image for the simulation app. Defaults to the public helloworld image.')
param containerImage string = 'simon.azurecr.io/simulation-app:latest'

@description('Target port exposed by the simulation app container.')
param targetPort int = 8080

@description('CPU allocation per replica (e.g., 0.5, 1, 2).')
param containerCpu string = '0.5'

@description('Memory allocation per replica (e.g., 1Gi, 2Gi).')
param containerMemory string = '1Gi'

@description('Minimum replica count for the container app.')
param minReplicas int = 1

@description('Maximum replica count for the container app.')
param maxReplicas int = 10

@description('Deploy Azure Load Testing resource.')
param deployLoadTesting bool = true

@description('Simulated response delay in milliseconds.')
param responseDelayMs string = '15'

@description('Simulated delay variance in milliseconds.')
param delayVarianceMs string = '10'

@description('Simulated CPU burn time in milliseconds.')
param cpuBurnMs string = '2'

@description('Simulated error rate (0.0 to 1.0).')
param errorRate string = '0.005'

@description('Response body size in bytes.')
param responseSizeBytes string = '512'

@description('Number of uvicorn workers.')
param workers string = '4'

// ---- Derived names ----
var containerAppName = '${environmentName}-app'
var containerEnvName = '${environmentName}-env'
var loadTestingName = '${environmentName}-alt'
var logAnalyticsName = '${environmentName}-logs'
var acrName = toLower('${replace(environmentName, '-', '')}${uniqueString(resourceGroup().id)}')
var toolingAppName = '${environmentName}-ui'

// ---- Log Analytics ----
resource logAnalytics 'Microsoft.OperationalInsights/workspaces@2022-10-01' = {
  name: logAnalyticsName
  location: location
  properties: {
    sku: { name: 'PerGB2018' }
    retentionInDays: 90
  }
}

// ---- Container Apps Environment ----
resource managedEnvironment 'Microsoft.App/managedEnvironments@2023-05-01' = {
  name: containerEnvName
  location: location
  properties: {
    appLogsConfiguration: {
      destination: 'log-analytics'
      logAnalyticsConfiguration: {
        customerId: logAnalytics.properties.customerId
        sharedKey: logAnalytics.listKeys().primarySharedKey
      }
    }
    workloadProfiles: [
      { name: 'Consumption', workloadProfileType: 'Consumption' }
    ]
  }
}

// ---- Container App (Simulation App) ----
resource containerApp 'Microsoft.App/containerApps@2023-05-01' = {
  name: containerAppName
  location: location
  properties: {
    managedEnvironmentId: managedEnvironment.id
    workloadProfileName: 'Consumption'
    configuration: {
      ingress: {
        external: true
        targetPort: targetPort
      }
      activeRevisionsMode: 'single'
    }
    template: {
      containers: [
        {
          name: containerAppName
          image: containerImage
          env: [
            { name: 'RESPONSE_DELAY_MS', value: responseDelayMs }
            { name: 'DELAY_VARIANCE_MS', value: delayVarianceMs }
            { name: 'CPU_BURN_MS', value: cpuBurnMs }
            { name: 'ERROR_RATE', value: errorRate }
            { name: 'RESPONSE_SIZE_BYTES', value: responseSizeBytes }
            { name: 'WORKERS', value: workers }
            { name: 'PORT', value: string(targetPort) }
          ]
          resources: {
            cpu: json(containerCpu)
            memory: containerMemory
          }
          probes: [
            {
              type: 'liveness'
              httpGet: { path: '/health', port: targetPort, scheme: 'HTTP' }
              initialDelaySeconds: 10
              periodSeconds: 30
              failureThreshold: 5
              timeoutSeconds: 5
            }
            {
              type: 'readiness'
              httpGet: { path: '/ready', port: targetPort, scheme: 'HTTP' }
              initialDelaySeconds: 5
              periodSeconds: 30
              failureThreshold: 5
              timeoutSeconds: 5
            }
            {
              type: 'startup'
              httpGet: { path: '/health', port: targetPort, scheme: 'HTTP' }
              initialDelaySeconds: 2
              periodSeconds: 5
              failureThreshold: 10
              timeoutSeconds: 5
            }
          ]
        }
      ]
      scale: {
        minReplicas: minReplicas
        maxReplicas: maxReplicas
        rules: [
          {
            name: 'http-scaling'
            http: { metadata: { concurrentRequests: '10' } }
          }
        ]
      }
    }
  }
}

// ---- Azure Load Testing (optional) ----
resource loadTesting 'Microsoft.LoadTestService/loadtests@2022-12-01' = if (deployLoadTesting) {
  name: loadTestingName
  location: location
  identity: { type: 'SystemAssigned' }
}

// ---- Azure Container Registry (for tooling container) ----
resource acr 'Microsoft.ContainerRegistry/registries@2023-07-01' = {
  name: acrName
  location: location
  sku: { name: 'Basic' }
  properties: { adminUserEnabled: true }
}

// ---- Tooling Container App (Scale Lab UI + CLI harness) ----
resource toolingIdentity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: '${toolingAppName}-identity'
  location: location
}

// Contributor role on the resource group so the tooling container can deploy ACA resources
resource toolingRoleAssignment 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(resourceGroup().id, toolingIdentity.id, 'b24988ac-6180-42a0-ab88-20f7382dd24c')
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', 'b24988ac-6180-42a0-ab88-20f7382dd24c')
    principalId: toolingIdentity.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

// AcrPull role so the environment can pull images
resource acrPullRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(resourceGroup().id, toolingIdentity.id, '7f951dda-4ed3-4680-a7ca-43fe172d538d')
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', '7f951dda-4ed3-4680-a7ca-43fe172d538d')
    principalId: toolingIdentity.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource toolingApp 'Microsoft.App/containerApps@2023-05-01' = {
  name: toolingAppName
  location: location
  tags: {
    'azd-service-name': 'scale-lab-ui'
  }
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: { '${toolingIdentity.id}': {} }
  }
  properties: {
    managedEnvironmentId: managedEnvironment.id
    workloadProfileName: 'Consumption'
    configuration: {
      ingress: {
        external: true
        targetPort: 8080
      }
      registries: [
        {
          server: acr.properties.loginServer
          identity: toolingIdentity.id
        }
      ]
      activeRevisionsMode: 'single'
    }
    template: {
      containers: [
        {
          name: toolingAppName
          // Placeholder image for initial provision; AZD replaces it during deploy
          image: 'mcr.microsoft.com/k8se/quickstart:latest'
          env: [
            { name: 'AZURE_CLIENT_ID', value: toolingIdentity.properties.clientId }
            { name: 'AZURE_RESOURCE_GROUP', value: resourceGroup().name }
            { name: 'AZURE_LOCATION', value: location }
            { name: 'AZURE_LOAD_TESTING_NAME', value: deployLoadTesting ? loadTesting.name : '' }
            { name: 'AZURE_CONTAINER_ENV_NAME', value: managedEnvironment.name }
          ]
          resources: {
            cpu: json('1')
            memory: '2Gi'
          }
        }
      ]
      scale: {
        minReplicas: 1
        maxReplicas: 1
      }
    }
  }
}

// ---- Outputs ----
output AZURE_CONTAINER_APP_URL string = 'https://${containerApp.properties.configuration.ingress.fqdn}'
output AZURE_CONTAINER_APP_NAME string = containerApp.name
output AZURE_CONTAINER_ENVIRONMENT_NAME string = managedEnvironment.name
output AZURE_LOAD_TESTING_NAME string = deployLoadTesting ? loadTesting.name : ''
output AZURE_LOG_ANALYTICS_NAME string = logAnalytics.name
output AZURE_RESOURCE_GROUP_NAME string = resourceGroup().name
output AZURE_CONTAINER_REGISTRY_ENDPOINT string = acr.properties.loginServer
output AZURE_CONTAINER_REGISTRY_NAME string = acr.name
output AZURE_TOOLING_APP_URL string = 'https://${toolingApp.properties.configuration.ingress.fqdn}'
output AZURE_TOOLING_APP_NAME string = toolingApp.name

// AZD service mapping: tells azd which container app corresponds to the "scale-lab-ui" service
output SERVICE_SCALE_LAB_UI_NAME string = toolingApp.name
