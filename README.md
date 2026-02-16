# Azure Container Apps Performance Testing Harness

This repository provides an opinionated, end-to-end harness for performance testing web/API workloads on Azure Container Apps. It bundles infrastructure-as-code templates, a Python-based CLI orchestrator, Azure Load Testing integrations, and polyglot sample applications so customers can iterate on cost and performance quickly.

## Getting Started

1. Install Python 3.11+
2. Clone this repo and install dependencies:
   ```bash
   python -m venv .venv
   source .venv/bin/activate  # Windows: .venv\\Scripts\\activate
   pip install -r requirements.txt
   ```
3. Authenticate with Azure CLI:
   ```bash
   az login
   ```
4. Run the quick start harness (coming soon) to deploy a sample container and execute a baseline load test.

## Project Layout

```
src/                # CLI, orchestrator, models, services
infrastructure/     # Bicep templates for Azure resources
load-tests/         # JMeter scenarios and ALT parameter files
sample-apps/        # Reference apps in Node.js, Python, .NET, Java
tests/              # Unit, integration, and contract tests
docs/               # Guides and reference material
```

## Status

Implementation is in progress. See `specs/001-i-am-trying/tasks.md` for the detailed execution plan.
