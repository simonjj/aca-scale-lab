# ACA Performance Harness — User Manual

## Overview

The **ACA Performance Harness** is a Python CLI that orchestrates end-to-end performance testing of Azure Container Apps. The workflow is **schema-driven**: you write a YAML config file (validated against `schemas/config-schema.json`), and the harness automatically syncs your app configuration with Azure Load Testing and executes the full pipeline:

```
Config YAML ──► Deploy ACA (or skip) ──► Health Check ──► Create/Update ALT Test ──► Run Load Test ──► Collect Metrics ──► HTML Report
```

---

## Prerequisites

| Requirement | Version | Notes |
|---|---|---|
| Python | 3.11+ | On ARM64 Windows, use x64 Python (cryptography wheels) |
| Azure CLI | 2.x | Must be logged in (`az login`) |
| `az load` extension | latest | `az extension add --name load` |
| Azure subscription | — | With an Azure Load Testing resource provisioned |

### Install

```bash
# Clone the repo, then:
cd aca-scaler-lab

# Option A: using uv (recommended)
pip install uv
uv venv .venv --python cpython-3.12
.venv\Scripts\activate        # Windows
# source .venv/bin/activate   # Linux/macOS
uv pip install -e ".[dev]"

# Option B: plain pip
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev]"
```

---

## Quick Start (5 minutes)

### 1. Generate a config from the template

```bash
python -m cli init --output my-test.yaml
```

This copies `templates/default-config.yaml` → `my-test.yaml` and validates it against the schema.

### 2. Edit the config for your target

Open `my-test.yaml` and set your target. There are two modes:

**Mode A — External URL (skip deploy, test an existing app):**
```yaml
version: v1.0
metadata:
  name: my-perf-test
  description: Baseline test against existing ACA app

application:
  type: external_url
  external_url: https://perf-test-app.wonderfulpond-87abd832.eastus.azurecontainerapps.io/
  health_endpoint: /
  port: 443

deployment:
  azure:
    resource_group: myloadtestrg        # RG containing the ALT resource
    location: centralus

load_testing:
  scenarios:
    - name: baseline
      type: baseline
      duration_minutes: 2
      virtual_users: 10
      ramp_up_time: 10
  azure_load_testing:
    resource_name: myloadtest           # Your ALT resource name
    location: centralus

cleanup:
  auto_cleanup: false
  preserve_reports: true
```

**Mode B — Container Image (full deploy):**
```yaml
version: v1.0
metadata:
  name: full-deploy-test

application:
  type: container_image
  container_image: mcr.microsoft.com/azuredocs/containerapps-helloworld:latest
  health_endpoint: /
  port: 80

deployment:
  azure:
    resource_group: rg-aca-perf-sample
    location: eastus
  container_apps:
    environment_name: aca-perf-env
    compute_type: consumption
    scaling:
      min_replicas: 1
      max_replicas: 10
      rules:
        - name: http-auto
          type: http
          metadata:
            concurrentRequests: "10"
    resources:
      cpu: "0.5"
      memory: 1Gi

load_testing:
  scenarios:
    - name: baseline
      type: baseline
      duration_minutes: 5
      virtual_users: 50
      ramp_up_time: 30
      test_script: baseline
      success_criteria:
        - metric: response_time
          operator: less_than
          threshold: 500
          percentile: 95
        - metric: error_rate
          operator: less_than
          threshold: 1.0
  azure_load_testing:
    resource_name: alt-perf-sample
    location: eastus

cleanup:
  auto_cleanup: true
  retention_hours: 2
  preserve_reports: true
```

### 3. Run the test

```bash
# External URL mode (skip deployment):
python -m cli --config my-test.yaml run --skip-deploy --skip-cleanup

# Full deploy mode:
python -m cli --config my-test.yaml run
```

### 4. View results

```bash
# List all past executions:
python -m cli report --list

# View a specific execution:
python -m cli report --execution-id run-abc12345

# Open the HTML report directly:
start artifacts\reports\perf-report-run-abc12345.html
```

### 5. Compare runs

```bash
# Compare latest 5 runs on P95 latency:
python -m cli compare --metric p95_latency_ms

# Compare specific runs:
python -m cli compare run-abc12345 run-def67890 --metric avg_latency_ms
```

---

## CLI Reference

All commands are invoked via `python -m cli` from the project root (with `.venv` activated and working directory set to the repo).

### Global option

| Flag | Description |
|---|---|
| `--config PATH` | Path to your YAML config file |

### `init` — Generate a config file

```bash
python -m cli init [--output PATH] [--force]
```

| Flag | Default | Description |
|---|---|---|
| `--output` | `config.yaml` | Where to write the generated config |
| `--force` | off | Overwrite if file exists |

Copies `templates/default-config.yaml` and validates against the JSON schema.

### `run` — Execute the full pipeline

```bash
python -m cli --config my-test.yaml run [OPTIONS]
```

| Flag | Default | Description |
|---|---|---|
| `--config PATH` | — | Config file (can also be set globally) |
| `--scenario NAME` | first scenario | Which scenario to execute |
| `--artifacts-dir PATH` | `artifacts/` | Where to write execution JSON + HTML reports |
| `--skip-deploy` | off | Skip Bicep/ACA deployment (use for external_url) |
| `--skip-cleanup` | off | Don't delete Azure resources after run |

**What happens under the hood:**

1. **Config loading** — YAML parsed, validated against `schemas/config-schema.json`
2. **Auth** — `az account show` to get subscription/tenant context
3. **Deploy** (unless `--skip-deploy`) — Creates RG + ACA environment + app via Bicep
4. **Health check** — Polls `external_url` or deployed URL until HTTP < 400
5. **Test definition** — `az load test create` (or `update`) uploads `baseline.jmx` with env vars:
   - `webapp_host`, `webapp_protocol`, `webapp_path` (from your URL)
   - `threads`, `duration`, `ramp_up` (from scenario config)
6. **Test run** — `az load test-run create` executes the JMeter test on ALT
7. **Metrics collection** — Retries `az load test-run show` (up to 4x, 0/10/20/30s delay) to fetch `testRunStatistics`, falls back to ALT metrics API, then synthetic
8. **Report** — Renders `templates/reports/performance-report.html` with Jinja2
9. **Cleanup** — Optionally deletes resources

### `config` — View/modify compute settings

```bash
python -m cli --config my-test.yaml config [OPTIONS]
```

| Flag | Description |
|---|---|
| `--show` | Display current compute & scaling settings |
| `--compute-type` | Set `consumption` or `dedicated` |
| `--workload-profile` | Set profile (e.g., `D4`, `E8`) for dedicated |
| `--min-replicas N` | Minimum replica count |
| `--max-replicas N` | Maximum replica count |
| `--cpu VALUE` | CPU per replica (e.g., `0.5`, `2.0`) |
| `--memory VALUE` | Memory per replica (e.g., `1Gi`, `4Gi`) |
| `--http-concurrency N` | HTTP concurrent requests threshold for scaling rule |

**This is the schema↔app sync feature**: changing these values updates your YAML config (validated against the schema), and the next `run` will apply them to the ACA deployment.

```bash
# View current settings:
python -m cli --config my-test.yaml config --show

# Change scaling and re-run:
python -m cli --config my-test.yaml config --max-replicas 20 --http-concurrency 50
python -m cli --config my-test.yaml run
```

### `report` — View past results

```bash
python -m cli report [--artifacts-dir PATH] [--execution-id ID] [--list]
```

### `compare` — Compare executions

```bash
python -m cli compare [EXECUTION_IDS...] [--metric KEY] [--limit N]
```

---

## Config Schema Reference

The config file is validated against `schemas/config-schema.json` (JSON Schema Draft-07). Here's the structure:

```yaml
version: v1.0                  # Required. Schema version.

metadata:                      # Required.
  name: my-test                # Required. 3-50 chars, alphanumeric + hyphens.
  description: ...             # Optional.
  tags: { env: prod }          # Optional key-value pairs.

application:                   # Required.
  type: external_url           # "external_url" or "container_image"
  external_url: https://...    # Required if type=external_url
  container_image: mcr...      # Required if type=container_image
  health_endpoint: /health     # Default: /health
  port: 80                     # Default: 80
  environment: {}              # Optional env vars for the container
  secrets: []                  # Optional Key Vault references

deployment:                    # Optional (required for full deploy mode).
  azure:
    subscription_id: ...       # Optional (uses az CLI default)
    resource_group: rg-name    # Required.
    location: eastus           # Required.
  container_apps:              # Optional (not needed for external_url)
    environment_name: env-name
    compute_type: consumption  # "consumption" or "dedicated"
    workload_profile: D4       # Required if dedicated
    scaling:
      min_replicas: 1
      max_replicas: 10
      rules:
        - name: http-auto
          type: http           # "http", "cpu", "memory", "custom"
          metadata:
            concurrentRequests: "10"
    resources:
      cpu: "0.5"
      memory: 1Gi

load_testing:                  # Required.
  scenarios:                   # At least one scenario required.
    - name: baseline
      type: baseline           # "baseline", "spike", "sustained", "stress", "custom"
      duration_minutes: 5      # 1-120
      virtual_users: 50        # 1-45000
      ramp_up_time: 30         # seconds, default 30
      test_script: baseline    # maps to load-tests/scenarios/baseline.jmx
      parameters: {}           # extra env vars passed to JMeter
      success_criteria:
        - metric: response_time
          operator: less_than
          threshold: 500
          percentile: 95
  azure_load_testing:
    resource_name: myloadtest  # Your ALT resource name
    location: centralus

monitoring:                    # Optional.
  application_insights:
    enabled: true
  log_analytics:
    retention_days: 90

reporting:                     # Optional.
  formats: [html, json]
  include_raw_data: false

cleanup:                       # Optional.
  auto_cleanup: true
  retention_hours: 2
  preserve_reports: true
```

---

## Schema ↔ App ↔ Test Sync

The design intent is a **single source of truth** YAML file that drives everything:

```
┌─────────────────────┐
│   config.yaml       │ ← You edit this
│   (schema-validated)│
└────────┬────────────┘
         │
    ┌────▼────┐    ┌──────────────┐    ┌──────────────┐
    │ Deploy  │───►│ ACA App      │    │ ALT Test     │
    │ (Bicep) │    │ (scaling,    │    │ (threads,    │
    └─────────┘    │  CPU, memory,│    │  duration,   │
                   │  rules)      │    │  target URL) │
                   └──────────────┘    └──────┬───────┘
                                              │
                                       ┌──────▼───────┐
                                       │ ALT Test Run │
                                       │ (JMeter)     │
                                       └──────┬───────┘
                                              │
                                       ┌──────▼───────┐
                                       │ Metrics +    │
                                       │ HTML Report  │
                                       └──────────────┘
```

**Change the config → change the app AND the test automatically:**

```bash
# Bump replicas and re-test:
python -m cli --config my-test.yaml config --max-replicas 20
python -m cli --config my-test.yaml run --skip-cleanup

# Compare before/after:
python -m cli compare --metric p95_latency_ms --limit 2
```

The `config` command mutates `deployment.container_apps.scaling` in the YAML. On the next `run`, the deployer reads those values to set ACA scaling rules, and the tester reads `load_testing.scenarios` to configure the ALT test with matching load parameters.

---

## Iterative Testing Workflow

The typical workflow for tuning ACA scaling:

```bash
# 1. Start with defaults
python -m cli init --output perf-test.yaml

# 2. Edit perf-test.yaml: set your external_url or container_image, ALT resource, etc.

# 3. Run baseline
python -m cli --config perf-test.yaml run --skip-deploy --skip-cleanup

# 4. Review report
python -m cli report --list

# 5. Tweak configuration
python -m cli --config perf-test.yaml config --max-replicas 20 --http-concurrency 50

# 6. Run again
python -m cli --config perf-test.yaml run --skip-deploy --skip-cleanup

# 7. Compare results
python -m cli compare --metric p95_latency_ms

# 8. Repeat steps 5-7 until satisfied
```

---

## File Layout

```
aca-scaler-lab/
├── schemas/
│   └── config-schema.json          # JSON Schema for config validation
├── templates/
│   ├── default-config.yaml         # Template for `init` command
│   └── reports/
│       └── performance-report.html # Jinja2 HTML report template
├── load-tests/
│   └── scenarios/
│       └── baseline.jmx           # JMeter test plan (parameterized)
├── src/
│   ├── cli/                       # Click CLI commands
│   │   ├── commands/
│   │   │   ├── run.py             # Main `run` pipeline
│   │   │   ├── init.py            # Config generation
│   │   │   ├── config.py          # Config view/edit
│   │   │   ├── report.py          # Report viewer
│   │   │   └── compare.py         # Run comparison
│   │   └── __init__.py            # CLI group + context
│   ├── models/
│   │   ├── config.py              # YAML loading + schema validation
│   │   ├── entities.py            # Dataclasses (TestConfiguration, etc.)
│   │   └── exceptions.py          # Custom exceptions
│   ├── orchestrator/
│   │   ├── deployer/
│   │   │   ├── container_apps.py  # ACA deployment via az CLI
│   │   │   └── health_checker.py  # HTTP health polling
│   │   ├── tester/
│   │   │   └── load_test_client.py # ALT create/update/run
│   │   ├── analyzer/
│   │   │   ├── metrics_collector.py # Real ALT metrics with retry
│   │   │   └── report_generator.py  # HTML report rendering
│   │   └── cleanup/
│   │       └── cleanup_manager.py   # Resource cleanup
│   ├── services/
│   │   └── azure_auth.py           # az CLI auth wrapper
│   └── utils/
│       ├── az_cli.py               # Cross-platform az/az.cmd resolver
│       └── logging.py              # Logger setup
├── artifacts/                      # Output directory (git-ignored)
│   ├── executions/                 # JSON metadata per run
│   └── reports/                    # HTML reports per run
└── tests/
    └── unit/
        └── test_metrics_collector.py
```

---

## Troubleshooting

| Problem | Solution |
|---|---|
| `FileNotFoundError: az` | On Windows, the harness auto-resolves to `az.cmd`. Ensure Azure CLI is on PATH. |
| `testRunStatistics is null` | Normal — ALT takes ~30s to finalize stats. The harness retries 4 times automatically. |
| `testResult: NOT_APPLICABLE` | No pass/fail criteria configured on the ALT test definition. Add `success_criteria` to your scenario. |
| Schema validation error | Run `python -m cli --config my-test.yaml config --show` to see current state, then fix. |
| Health check timeout | Ensure your `external_url` or deployed app is reachable. Default timeout is 300s. |
| `cryptography` install fails | On ARM64 Windows, use x64 Python: `uv venv .venv --python cpython-3.12-windows-x86_64-none` |

---

## Current Limitations

- **Full deploy path** (`container_image` mode with Bicep → ACA) has not been validated end-to-end on Windows yet. The `--skip-deploy` (external URL) path is fully tested.
- **Auto-stop** on ALT is currently disabled to avoid premature test cancellation during development. Re-enable by removing `--autostop disable` in `load_test_client.py`.
- Only the `baseline.jmx` scenario template exists. Spike/stress/sustained templates need to be created in `load-tests/scenarios/`.
