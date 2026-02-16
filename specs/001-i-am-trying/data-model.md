# Data Model: Azure Container Apps Performance Testing Harness

**Created**: 2025-10-14  
**Purpose**: Define core entities and their relationships

## Core Entities

### Test Configuration
**Purpose**: Represents a complete test setup with deployment and testing parameters

**Attributes**:
- `test_id`: Unique identifier (UUID)
- `name`: Human-readable test name
- `description`: Optional test description
- `created_at`: Timestamp of creation
- `customer_id`: User/organization identifier
- `app_config`: Reference to Application Configuration
- `deployment_config`: Reference to Deployment Configuration (optional if using external URL)
- `load_test_config`: Reference to Load Test Configuration
- `status`: Enum (draft, running, completed, failed, cleanup)

**Validation Rules**:
- Name must be 3-50 characters, alphanumeric with hyphens
- Either `deployment_config` or external URL must be provided
- All referenced configurations must exist and be valid

**State Transitions**:
```
draft → running → completed
draft → running → failed
completed → cleanup → archived
failed → cleanup → archived
```

### Application Configuration
**Purpose**: Defines the application to be tested

**Attributes**:
- `config_id`: Unique identifier
- `app_type`: Enum (container_image, external_url)
- `container_image`: Container image reference (if app_type=container_image)
- `external_url`: Target URL (if app_type=external_url)
- `health_endpoint`: Health check path (default: /health)
- `port`: Application port (default: 80)
- `environment_variables`: Map of env vars
- `secrets`: List of secret references (Azure Key Vault)

**Validation Rules**:
- Container image must be accessible registry URL
- External URL must be valid HTTPS endpoint
- Health endpoint must return 200 OK
- Port must be in range 1-65535

### Deployment Configuration
**Purpose**: Defines Azure Container Apps deployment parameters

**Attributes**:
- `config_id`: Unique identifier
- `compute_type`: Enum (consumption, dedicated)
- `dedicated_type`: Dedicated workload profile type (if compute_type=dedicated)
- `resource_group`: Target resource group name
- `location`: Azure region
- `container_env_name`: Container Apps environment name
- `scaling_config`: Reference to Scaling Configuration
- `network_config`: Reference to Network Configuration

**Validation Rules**:
- Location must be valid Azure region
- Resource group must exist or be creatable
- Dedicated type required if compute_type=dedicated

### Scaling Configuration
**Purpose**: Defines scaling behavior for Container Apps

**Attributes**:
- `config_id`: Unique identifier
- `min_replicas`: Minimum replica count (0-1000)
- `max_replicas`: Maximum replica count (1-1000)
- `scale_rules`: List of scaling rule configurations
- `cpu_limit`: CPU limit per replica
- `memory_limit`: Memory limit per replica

**Scale Rule Types**:
- **HTTP**: Scale based on concurrent requests
- **CPU**: Scale based on CPU utilization percentage
- **Memory**: Scale based on memory utilization percentage
- **Custom**: Scale based on Azure Monitor metrics

**Validation Rules**:
- max_replicas must be >= min_replicas
- CPU/memory limits must follow Azure Container Apps constraints
- Scale rules must have valid thresholds

### Load Test Configuration
**Purpose**: Defines Azure Load Testing parameters and scenarios

**Attributes**:
- `config_id`: Unique identifier
- `test_type`: Enum (baseline, spike, sustained, stress, custom)
- `duration_minutes`: Test duration (1-120)
- `virtual_users`: Number of concurrent users (1-45000)
- `ramp_up_time`: Time to reach target users
- `target_endpoint`: Endpoint to test
- `test_script`: JMeter test plan content or template reference
- `parameters`: Map of test parameters for substitution
- `success_criteria`: Performance thresholds

**Validation Rules**:
- Duration must be within Azure Load Testing limits
- Virtual users must not exceed subscription quotas
- Target endpoint must be accessible
- Success criteria must have measurable thresholds

### Performance Metrics
**Purpose**: Stores collected performance data

**Attributes**:
- `metric_id`: Unique identifier
- `test_execution_id`: Reference to test execution
- `timestamp`: Metric collection time
- `metric_type`: Enum (response_time, throughput, error_rate, cpu_usage, memory_usage)
- `value`: Numeric metric value
- `unit`: Measurement unit
- `source`: Data source (azure_monitor, load_testing, custom)
- `tags`: Additional metadata

**Aggregation Support**:
- Time-series aggregation (avg, min, max, p50, p95, p99)
- Dimensional aggregation by endpoint, replica, region
- Custom aggregation windows (1min, 5min, 15min, 1hour)

### Test Report
**Purpose**: Generated analysis and recommendations

**Attributes**:
- `report_id`: Unique identifier
- `test_execution_id`: Reference to test execution
- `generated_at`: Report generation timestamp
- `summary`: Executive summary of results
- `metrics_analysis`: Performance metrics breakdown
- `recommendations`: List of optimization suggestions
- `cost_analysis`: Resource cost breakdown
- `comparison_data`: Previous test comparisons (if available)
- `export_formats`: Available export formats (html, pdf, json, csv)

**Recommendation Types**:
- **Scaling**: Adjust min/max replicas or scaling rules
- **Compute**: Switch between consumption/dedicated
- **Application**: Code or configuration optimizations
- **Infrastructure**: Network or storage optimizations

### Test Execution
**Purpose**: Tracks a running or completed test

**Attributes**:
- `execution_id`: Unique identifier
- `test_config_id`: Reference to test configuration
- `started_at`: Execution start time
- `completed_at`: Execution completion time
- `status`: Enum (deploying, testing, analyzing, completed, failed)
- `deployment_status`: Azure Container Apps deployment status
- `load_test_status`: Azure Load Testing execution status
- `error_details`: Error information if failed
- `resource_ids`: Created Azure resource identifiers
- `cleanup_status`: Resource cleanup status

**Status Transitions**:
```
deploying → testing → analyzing → completed
deploying → failed (deployment error)
testing → failed (load test error)
analyzing → failed (analysis error)
```

## Entity Relationships

```mermaid
graph TB
    TC[Test Configuration] --> AC[Application Configuration]
    TC --> DC[Deployment Configuration]
    TC --> LTC[Load Test Configuration]
    DC --> SC[Scaling Configuration]
    DC --> NC[Network Configuration]
    TC --> TE[Test Execution]
    TE --> PM[Performance Metrics]
    TE --> TR[Test Report]
    TR --> RC[Recommendations]
```

## Storage Strategy

### Configuration Storage
- **Format**: YAML files with JSON Schema validation
- **Location**: Local file system with Git version control
- **Backup**: Automatic backup to Azure Storage (optional)

### Metrics Storage
- **Primary**: Azure Log Analytics workspace
- **Export**: Azure Storage Account (CSV, JSON formats)
- **Retention**: Configurable (default 90 days)

### Report Storage
- **Format**: HTML with embedded data, JSON for API access
- **Location**: Local file system + Azure Storage
- **Sharing**: Signed URLs for secure sharing

## Data Validation

### Schema Validation
- JSON Schema for all configuration entities
- Runtime validation before Azure operations
- Schema versioning for backward compatibility

### Business Rules
- Resource quota validation before deployment
- Cost estimation and approval thresholds
- Security compliance checks (network access, secrets)

### Data Integrity
- Referential integrity between entities
- Audit trail for all configuration changes
- Backup and recovery procedures

## Performance Considerations

### Data Volume Estimates
- Test configurations: <1KB each
- Performance metrics: 100MB per hour-long test
- Reports: 1-10MB each depending on visualization

### Query Optimization
- Indexed queries for test history
- Efficient aggregation for metrics analysis
- Caching for frequently accessed reports

### Scalability
- Partitioned storage by customer/organization
- Async processing for large metric datasets
- Incremental report generation