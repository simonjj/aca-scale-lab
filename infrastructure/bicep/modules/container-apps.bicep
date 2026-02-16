@description('Azure region for the resources.')
param location string

@description('Managed environment name for Container Apps.')
param environmentName string

@description('Container App name.')
param containerAppName string

@description('Container image to deploy.')
param containerImage string

@description('Target port for ingress.')
param targetPort int = 80

@description('Environment variables to inject.')
param containerEnvs object = {}

@description('Secrets to add to the container app.')
@secure()
param containerSecrets object = {}

@description('Minimum replicas for the container app.')
param minReplicas int = 1

@description('Maximum replicas for the container app.')
param maxReplicas int = 5

@description('Scaling rules for the container app.')
param scaleRules array = []

@description('Workload profile name when using dedicated compute.')
param workloadProfile string = ''

@description('CPU allocation per replica.')
param containerCpu string = '0.5'

@description('Memory allocation per replica.')
param containerMemory string = '1Gi'

@description('Minimum node count for dedicated workload profile.')
param workloadProfileMinNodes int = 3

@description('Maximum node count for dedicated workload profile.')
param workloadProfileMaxNodes int = 10

var logAnalyticsName = '${environmentName}-logs'

var processedSecrets = [
  for secret in items(containerSecrets): {
    name: string(secret.key)
    value: string(secret.value)
  }
]

var processedEnvs = [
  for envVar in items(containerEnvs): {
    name: string(envVar.key)
    value: string(envVar.value)
  }
]

var processedScaleRules = [
  for rule in scaleRules: rule.type == 'http' ? {
    name: string(rule.name)
    http: {
      metadata: rule.metadata
    }
  } : {
    name: string(rule.name)
    custom: {
      type: contains(rule, 'type') ? string(rule.type) : 'custom'
      metadata: rule.metadata
    }
  }
]

var scaleSettingsBase = {
  minReplicas: minReplicas
  maxReplicas: maxReplicas
  rules: processedScaleRules
}

var scaleSettings = scaleSettingsBase

resource logAnalytics 'Microsoft.OperationalInsights/workspaces@2022-10-01' = {
  name: logAnalyticsName
  location: location
  properties: {
    sku: {
      name: 'PerGB2018'
    }
    retentionInDays: 30
    features: {
      searchVersion: 2
    }
  }
}

resource managedEnvironment 'Microsoft.App/managedEnvironments@2023-05-01' = {
  name: environmentName
  location: location
  properties: {
    appLogsConfiguration: {
      destination: 'log-analytics'
      logAnalyticsConfiguration: {
        customerId: logAnalytics.properties.customerId
        sharedKey: logAnalytics.listKeys().primarySharedKey
      }
    }
    workloadProfiles: workloadProfile == '' ? [
      {
        name: 'Consumption'
        workloadProfileType: 'Consumption'
      }
    ] : [
      {
        name: 'Consumption'
        workloadProfileType: 'Consumption'
      }
      {
        name: workloadProfile
        workloadProfileType: workloadProfile
        minimumCount: workloadProfileMinNodes
        maximumCount: workloadProfileMaxNodes
      }
    ]
  }
}

resource containerApp 'Microsoft.App/containerApps@2023-05-01' = {
  name: containerAppName
  location: location
  properties: {
    managedEnvironmentId: managedEnvironment.id
    workloadProfileName: workloadProfile == '' ? 'Consumption' : workloadProfile
    configuration: {
      ingress: {
        external: true
        targetPort: targetPort
      }
      secrets: [
        for secret in processedSecrets: {
          name: secret.name
          value: secret.value
        }
      ]
      registries: []
      activeRevisionsMode: 'single'
    }
    template: {
      containers: [
        {
          name: containerAppName
          image: containerImage
          env: [
            for envVar in processedEnvs: {
              name: envVar.name
              value: envVar.value
            }
          ]
          resources: {
            cpu: json(containerCpu)
            memory: string(containerMemory)
          }
          probes: [
            {
              type: 'liveness'
              httpGet: {
                path: '/health'
                port: targetPort
                scheme: 'HTTP'
              }
              initialDelaySeconds: 10
              periodSeconds: 30
              failureThreshold: 5
              timeoutSeconds: 5
            }
            {
              type: 'readiness'
              httpGet: {
                path: '/ready'
                port: targetPort
                scheme: 'HTTP'
              }
              initialDelaySeconds: 5
              periodSeconds: 30
              failureThreshold: 5
              timeoutSeconds: 5
            }
            {
              type: 'startup'
              httpGet: {
                path: '/health'
                port: targetPort
                scheme: 'HTTP'
              }
              initialDelaySeconds: 2
              periodSeconds: 5
              failureThreshold: 10
              timeoutSeconds: 5
            }
          ]
        }
      ]
      scale: any(scaleSettings)
    }
  }
}

output appUrl string = containerApp.properties.configuration.ingress.fqdn
