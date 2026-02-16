# Quick Start Guide: Azure Container Apps Performance Testing Harness

**Target Audience**: Developers and DevOps engineers who want to performance test their containerized applications on Azure Container Apps

**Prerequisites**: 
- Azure subscription with appropriate permissions
- Azure CLI installed and authenticated
- Python 3.11+ installed
- Docker installed (for sample applications)

## Installation

### 1. Clone and Setup
```bash
git clone https://github.com/your-org/aca-perf-harness.git
cd aca-perf-harness

# Create virtual environment
python -m venv .venv

# Activate virtual environment
# On Linux/Mac:
source .venv/bin/activate
# On Windows:
.venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### 2. Verify Azure Authentication
```bash
az login
az account show

# Set subscription if needed
az account set --subscription "your-subscription-id"
```

## Quick Test with Sample Application

### Option 1: Using Sample Container (Fastest)

```bash
# Initialize new test configuration
python -m aca_perf init my-first-test \
  --app-type container_image \
  --container-image "mcr.microsoft.com/azuredocs/containerapps-helloworld:latest" \
  --resource-group "rg-aca-perf-test" \
  --location "eastus"

# Deploy and test in one command
python -m aca_perf run my-first-test

# View results
python -m aca_perf report my-first-test --open
```

**Expected Duration**: 10-15 minutes  
**What happens**: Deploys the sample app to Azure Container Apps, runs a 5-minute baseline test, generates an HTML report

### Option 2: Using Your Own Container

```bash
# Initialize with your container
python -m aca_perf init my-app-test \
  --app-type container_image \
  --container-image "your-registry.azurecr.io/your-app:latest" \
  --resource-group "rg-aca-perf-test" \
  --location "eastus"

# Customize scaling (optional)
python -m aca_perf config my-app-test \
  --min-replicas 2 \
  --max-replicas 20 \
  --cpu-limit "1.0" \
  --memory-limit "2Gi"

# Run the test
python -m aca_perf run my-app-test

# View results
python -m aca_perf report my-app-test --open
```

### Option 3: Testing Pre-deployed Application

```bash
# Initialize with external URL
python -m aca_perf init existing-app-test \
  --app-type external_url \
  --external-url "https://your-app.azurecontainerapps.io"

# Run load test only (no deployment)
python -m aca_perf test existing-app-test

# View results
python -m aca_perf report existing-app-test --open
```

## Understanding the Output

### Console Output
```
✅ Deploying to Azure Container Apps...
   └── Resource Group: rg-aca-perf-test
   └── Container Environment: aca-env-abc123
   └── Container App: my-first-test-app

⚡ Starting load test...
   └── Test Type: baseline
   └── Duration: 5 minutes
   └── Virtual Users: 50
   └── Target: https://my-first-test-app.politewater-12345678.eastus.azurecontainerapps.io

📊 Test Progress: [████████████████████████████████] 100% (5:00/5:00)

✅ Test completed successfully!
   └── Average Response Time: 245ms
   └── Throughput: 187 req/s
   └── Error Rate: 0.12%
   └── Peak CPU Usage: 45%

📈 Report generated: ./reports/my-first-test/2025-10-14_143022/index.html
```

### Report Contents
- **Executive Summary**: Key metrics and pass/fail status
- **Performance Charts**: Response time, throughput, and error rate over time
- **Resource Utilization**: CPU, memory, and network usage
- **Cost Analysis**: Estimated monthly costs based on test results
- **Recommendations**: Specific suggestions for optimization

## Configuration Examples

### Custom Test Scenarios

Create a configuration file `my-test-config.yaml`:

```yaml
version: v1.0
metadata:
  name: comprehensive-test
  description: Multi-scenario performance test

application:
  type: container_image
  container_image: mcr.microsoft.com/azuredocs/containerapps-helloworld:latest
  health_endpoint: /health
  port: 80

deployment:
  azure:
    resource_group: rg-aca-perf-test
    location: eastus
  container_apps:
    environment_name: aca-env-perf-test
    compute_type: consumption
    scaling:
      min_replicas: 1
      max_replicas: 15
      rules:
        - name: http-rule
          type: http
          metadata:
            concurrentRequests: 10

load_testing:
  scenarios:
    - name: baseline
      type: baseline
      duration_minutes: 5
      virtual_users: 50
      ramp_up_time: 30
      
    - name: spike-test
      type: spike
      duration_minutes: 10
      virtual_users: 200
      ramp_up_time: 60
      
    - name: sustained-load
      type: sustained
      duration_minutes: 15
      virtual_users: 100
      
  success_criteria:
    - metric: response_time
      operator: less_than
      threshold: 500
      percentile: 95
    - metric: error_rate
      operator: less_than
      threshold: 1.0

monitoring:
  application_insights:
    enabled: true
  log_analytics:
    retention_days: 90

cleanup:
  auto_cleanup: true
  retention_hours: 2
```

Run with custom configuration:
```bash
python -m aca_perf run --config my-test-config.yaml
```

## Advanced Usage

### Compare Multiple Configurations

```bash
# Test with different scaling settings
python -m aca_perf init test-config-1 --max-replicas 10
python -m aca_perf init test-config-2 --max-replicas 20
python -m aca_perf init test-config-3 --max-replicas 50

# Run all tests
python -m aca_perf run test-config-1
python -m aca_perf run test-config-2
python -m aca_perf run test-config-3

# Generate comparison report
python -m aca_perf compare test-config-1 test-config-2 test-config-3
```

### Iterative Optimization

```bash
# Run initial test
python -m aca_perf run my-app --scenario baseline

# View recommendations
python -m aca_perf recommendations my-app

# Apply recommended changes
python -m aca_perf config my-app --max-replicas 25 --cpu-limit "1.5"

# Re-test with changes
python -m aca_perf run my-app --scenario sustained

# Compare results
python -m aca_perf compare my-app --show-history
```

### Automated CI/CD Integration

```yaml
# .github/workflows/performance-test.yml
name: Performance Test
on: [push]

jobs:
  perf-test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3
      - name: Setup Python
        uses: actions/setup-python@v3
        with:
          python-version: '3.11'
      
      - name: Install ACA Perf Harness
        run: |
          pip install -r requirements.txt
      
      - name: Azure Login
        uses: azure/login@v1
        with:
          creds: ${{ secrets.AZURE_CREDENTIALS }}
      
      - name: Run Performance Test
        run: |
          python -m aca_perf run ci-test \
            --app-type container_image \
            --container-image "${{ env.REGISTRY_URL }}/myapp:${{ github.sha }}" \
            --scenario baseline \
            --fail-on-regression
      
      - name: Upload Report
        uses: actions/upload-artifact@v3
        with:
          name: performance-report
          path: reports/
```

## Troubleshooting

### Common Issues

**"Container image not accessible"**
- Verify image exists and is accessible
- Check Azure Container Registry authentication
- Ensure image has a health endpoint

**"Deployment failed"**
- Check Azure subscription permissions
- Verify resource group exists
- Check region availability for Container Apps

**"Load test timeout"**
- Check application health endpoint
- Verify network connectivity
- Review scaling configuration

**"High costs reported"**
- Review compute type selection (Consumption vs Dedicated)
- Check scaling rules configuration
- Consider shorter test duration

### Getting Help

```bash
# Show help for any command
python -m aca_perf --help
python -m aca_perf run --help

# Validate configuration
python -m aca_perf validate my-config.yaml

# Show detailed logs
python -m aca_perf run my-test --verbose

# Dry run (no actual deployment)
python -m aca_perf run my-test --dry-run
```

## Next Steps

1. **Explore Sample Applications**: Check the `sample-apps/` directory for reference implementations
2. **Custom Test Scripts**: Learn how to create custom JMeter test plans in `load-tests/scenarios/`
3. **Integration Patterns**: Review the `docs/` directory for advanced integration scenarios
4. **Cost Optimization**: Use the recommendation engine to optimize your application configuration

## Cleanup

```bash
# Clean up specific test resources
python -m aca_perf cleanup my-test

# Clean up all test resources
python -m aca_perf cleanup --all

# List all active resources
python -m aca_perf list --active
```

Resources are automatically cleaned up after 2 hours by default, but manual cleanup ensures immediate cost savings.